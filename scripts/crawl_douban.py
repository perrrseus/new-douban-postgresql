"""Collect a small set of accessible public Douban movie pages."""
import argparse
import re
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from scripts.clean_data import write_json
from scripts.douban_movie import BASE, IncompleteMovie, parse_movie

AGENT = "NewDoubanCourseProject"
HOST = urlsplit(BASE).netloc
ROBOTS_URL = f"{BASE}/robots.txt"
REDIRECTS = {301, 302, 303, 307, 308}
DENIED = {401, 403, 407, 429, 451}
TRANSIENT = {502, 503, 504}
MAX_REDIRECTS = 3
SUBJECT_PATH = re.compile(r"/subject/([0-9]{1,32})/?")
CHALLENGE_TITLE = re.compile(
    r"安全验证|安全检查|访问验证|访问受限|禁止访问|人机验证|验证码|登录豆瓣|"
    r"access denied|request blocked|captcha|security (check|verification)|"
    r"verify (you are human|your browser)|just a moment", re.I,
)
DENIAL_NOTICE = re.compile(
    r"请求过于频繁|访问频率过高|请完成安全验证|请完成验证后继续|"
    r"automated (access|requests).{0,35}(blocked|denied|not allowed)|"
    r"verify you are human|complete the security check", re.I,
)


class CollectionError(RuntimeError):
    pass


class AccessDenied(CollectionError):
    pass


def display_url(url):
    parts = urlsplit(url)
    return parts._replace(netloc=parts.netloc.rsplit("@", 1)[-1], query="", fragment="").geturl()


def route_key(url):
    parts = urlsplit(url)
    match = SUBJECT_PATH.fullmatch(parts.path)
    if match:
        return ("subject", match.group(1))
    return (parts.path.rstrip("/"), None)


def check_destination(url, original):
    parts = urlsplit(url)
    if (parts.hostname in {"sec.douban.com", "accounts.douban.com"}
            or re.search(r"/(?:login|captcha|challenge|verify|security-check)(?:/|$)", parts.path, re.I)):
        raise AccessDenied(f"access verification or login at {display_url(url)}")
    if parts.scheme != "https" or parts.netloc.lower() != HOST:
        raise CollectionError(f"unexpected redirect outside Douban Movies: {display_url(url)}")
    if route_key(url) != route_key(original):
        raise CollectionError(f"redirect outside the requested public page: {display_url(url)}")


def html_page(content, content_type):
    charset = re.search(r"charset\s*=\s*[\"']?([-\w]+)", content_type, re.I)
    encoding = charset.group(1) if charset and isinstance(content, bytes) else None
    if isinstance(content, bytes) and not charset:
        try:
            content = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            pass
    return BeautifulSoup(content, "html.parser", from_encoding=encoding)


def detect_denial(page):
    headings = page.select("title, h1")
    if any(CHALLENGE_TITLE.search(node.get_text(" ", strip=True)) for node in headings):
        raise AccessDenied("page displayed an access verification or denial heading")
    if not page.select_one('h1 [property="v:itemreviewed"], .grid_view'):
        if (page.select_one('form[action*="sec.douban.com"], input[name="captcha"]')
                or DENIAL_NOTICE.search(page.get_text(" ", strip=True)[:4000])):
            raise AccessDenied("page displayed access verification or automated access denial")


class RequestPages:
    def __init__(self, session, delay):
        self.session = session
        self.delay = delay
        self.next_request = time.monotonic()
        self.robots = RobotFileParser(ROBOTS_URL)
        response = self.fetch(ROBOTS_URL, enforce_rules=False)
        body = response.content.decode("utf-8-sig", errors="replace")
        if not re.search(r"^\s*User-agent:", body, re.M | re.I):
            raise CollectionError("robots.txt could not be verified")
        self.robots.parse(body.splitlines())
        self.delay = max(delay, self.robots.crawl_delay(AGENT) or 0)
        rate = self.robots.request_rate(AGENT)
        if rate and rate.requests:
            self.delay = max(self.delay, rate.seconds / rate.requests)
        self.next_request = max(self.next_request, time.monotonic() + self.delay)

    def check_rules(self, url):
        if not self.robots.can_fetch(AGENT, url):
            raise AccessDenied(f"robots.txt disallows {display_url(url)}")

    def wait(self):
        time.sleep(max(0, self.next_request - time.monotonic()))
        self.next_request = time.monotonic() + self.delay

    def get(self, url, enforce_rules=True):
        if enforce_rules:
            self.check_rules(url)
        for attempt in range(2):
            self.wait()
            try:
                response = self.session.get(
                    url, headers={"User-Agent": AGENT}, timeout=(8, 15), allow_redirects=False
                )
            except requests.exceptions.SSLError:
                raise
            except (requests.Timeout, requests.ConnectionError):
                if attempt:
                    raise
                continue
            if response.status_code not in TRANSIENT or attempt:
                return response
            detect_denial(html_page(response.content, response.headers.get("Content-Type", "")))
            if response.headers.get("Retry-After"):
                return response

    def fetch(self, url, enforce_rules=True):
        current = url
        visited = {current}
        for hop in range(MAX_REDIRECTS + 1):
            response = self.get(current, enforce_rules)
            status = response.status_code
            if status in DENIED:
                raise AccessDenied(f"HTTP {status} at {display_url(current)}")
            if status == 200:
                return response
            if status not in REDIRECTS or not response.headers.get("Location"):
                raise CollectionError(f"HTTP {status} at {display_url(current)}")
            target = urljoin(response.url, response.headers["Location"])
            print(f"HTTP {status} {display_url(current)} -> {display_url(target)}", file=sys.stderr)
            check_destination(target, url)
            if hop == MAX_REDIRECTS or target in visited:
                raise CollectionError(f"redirect loop or hop limit at {display_url(target)}")
            current = target
            visited.add(target)

    def page(self, url):
        response = self.fetch(url)
        content_type = response.headers.get("Content-Type", "")
        if "text/html" not in content_type.lower():
            raise CollectionError(f"expected HTML from {display_url(url)}")
        page = html_page(response.content, content_type)
        detect_denial(page)
        return page


class BrowserPages:
    def __init__(self, browser_page, rules):
        self.browser_page = browser_page
        self.rules = rules
        self.cdp = browser_page.context.new_cdp_session(browser_page)
        self.main_frame = self.cdp.send("Page.getFrameTree")["frameTree"]["frame"]["id"]
        self.active_url = None
        self.blocked = None
        self.hops = 0
        self.cdp.on("Fetch.requestPaused", self.check_navigation)
        self.cdp.send("Fetch.enable", {"patterns": [{"resourceType": "Document"}]})

    def check_navigation(self, event):
        request_id = {"requestId": event["requestId"]}
        if self.active_url and event["frameId"] == self.main_frame:
            try:
                url = event["request"]["url"]
                check_destination(url, self.active_url)
                self.rules.check_rules(url)
                self.hops += 1
                if self.hops > MAX_REDIRECTS + 1:
                    raise CollectionError(f"browser redirect limit at {display_url(url)}")
                self.rules.wait()
            except CollectionError as exc:
                self.blocked = exc
                self.cdp.send("Fetch.failRequest", request_id | {"errorReason": "Aborted"})
                return
        self.cdp.send("Fetch.continueRequest", request_id)

    def page(self, url):
        from playwright.sync_api import Error

        self.rules.check_rules(url)
        document = self.browser_page
        self.active_url = url
        self.blocked = None
        self.hops = 0
        try:
            timeout = int((20 + (MAX_REDIRECTS + 1) * self.rules.delay) * 1000)
            response = document.goto(url, wait_until="commit", timeout=timeout)
            if response is None:
                raise CollectionError(f"no browser response at {display_url(url)}")
            check_destination(response.url, url)
            if response.status in DENIED:
                raise AccessDenied(f"HTTP {response.status} at {display_url(response.url)}")
            if response.status != 200:
                raise CollectionError(f"HTTP {response.status} at {display_url(response.url)}")
            content_type = response.headers.get("content-type", "")
            if "text/html" not in content_type.lower():
                raise CollectionError(f"expected HTML from {display_url(response.url)}")
            document.wait_for_load_state("domcontentloaded", timeout=15000)
            check_destination(document.url, url)
            self.rules.check_rules(document.url)
            page = html_page(document.content(), content_type)
        except Error as exc:
            if self.blocked:
                raise self.blocked from exc
            raise CollectionError(f"browser navigation failed at {display_url(url)}") from exc
        finally:
            self.active_url = None
        if self.blocked:
            raise self.blocked
        detect_denial(page)
        return page


def candidates(pages):
    page = pages.page(f"{BASE}/top250")
    movies = []
    for anchor in page.select(".grid_view .hd a[href]"):
        link = urlsplit(urljoin(BASE, anchor["href"]))
        match = SUBJECT_PATH.fullmatch(link.path)
        if link.netloc == HOST and match:
            movies.append(match.group(1))
    if not movies:
        raise CollectionError("no movie links found in the public Top250 list")
    return movies


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=10, choices=range(1, 21))
    parser.add_argument("--delay", type=float, default=5.0)
    parser.add_argument("--subject", action="append", default=[], help="Public movie subject ID")
    parser.add_argument("--transport", choices=("requests", "browser"), default="requests")
    parser.add_argument("--browser-executable", type=Path, help="Use a locally installed Chromium browser")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 5 <= args.delay <= 3600 or any(
        not re.fullmatch(r"[0-9]{1,32}", item) for item in args.subject
    ):
        parser.error("delay must be 5–3600 seconds; subject IDs must be numeric")
    if args.browser_executable and args.transport != "browser":
        parser.error("--browser-executable requires --transport browser")
    if args.output.exists():
        parser.error("output already exists; choose a new raw data file")

    records = []
    target = args.limit
    error = None
    try:
        with ExitStack() as resources:
            session = resources.enter_context(requests.Session())
            rules = RequestPages(session, args.delay)
            pages = rules
            if args.transport == "browser":
                try:
                    from playwright.sync_api import Error, sync_playwright
                except ImportError as exc:
                    raise CollectionError("install Playwright to use --transport browser") from exc
                playwright = resources.enter_context(sync_playwright())
                try:
                    browser = playwright.chromium.launch(
                        executable_path=str(args.browser_executable) if args.browser_executable else None
                    )
                    resources.callback(browser.close)
                    context = browser.new_context(accept_downloads=False)
                    resources.callback(context.close)
                    pages = BrowserPages(context.new_page(), rules)
                except Error as exc:
                    raise CollectionError("could not start standard Chromium for collection") from exc
            subjects = list(dict.fromkeys(args.subject or candidates(pages)))
            if args.subject:
                target = min(args.limit, len(subjects))
            for movie_id in subjects:
                page = pages.page(f"{BASE}/subject/{movie_id}/")
                try:
                    records.append(parse_movie(page, movie_id))
                except IncompleteMovie as exc:
                    print(f"Skipped {movie_id}: {exc}", file=sys.stderr)
                    continue
                print(f"Collected {movie_id} ({len(records)}/{target})")
                if len(records) >= target:
                    break
    except AccessDenied as exc:
        error = f"Access blocked; collection stopped: {exc}"
    except requests.RequestException:
        error = "Network request failed; collection stopped"
    except CollectionError as exc:
        error = f"Collection stopped: {exc}"

    if records:
        write_json(args.output, records)
        print(f"Saved {len(records)} raw records to {args.output}")
    if error or len(records) < target:
        parser.exit(1, f"{error or f'Only {len(records)} of {target} movies were complete.'}\n")


if __name__ == "__main__":
    main()
