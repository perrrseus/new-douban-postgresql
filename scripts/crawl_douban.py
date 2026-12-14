"""Fetch a small sample from permitted public Douban Movie pages."""
import argparse
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from scripts.clean_data import write_json

BASE = "https://movie.douban.com"
AGENT = "NewDoubanCourseProject"


class CollectionError(RuntimeError):
    pass


class PublicPages:
    def __init__(self, session, delay):
        self.session = session
        self.delay = delay
        robots_url = f"{BASE}/robots.txt"
        self.robots = RobotFileParser(robots_url)
        response = self.fetch(robots_url)
        if not re.search(r"^\s*User-agent:", response.text, re.M | re.I):
            raise CollectionError("robots.txt could not be verified")
        self.robots.parse(response.text.splitlines())
        self.delay = max(delay, self.robots.crawl_delay(AGENT) or 0)
        rate = self.robots.request_rate(AGENT)
        if rate:
            self.delay = max(self.delay, rate.seconds / rate.requests)

    def fetch(self, url):
        response = self.session.get(
            url, headers={"User-Agent": AGENT}, timeout=15, allow_redirects=False
        )
        if response.status_code != 200:
            raise CollectionError(f"{url}: HTTP {response.status_code}; collection stopped")
        return response

    def page(self, url):
        if not self.robots.can_fetch(AGENT, url):
            raise CollectionError(f"{url}: forbidden by robots.txt; collection stopped")
        time.sleep(self.delay)
        return BeautifulSoup(self.fetch(url).content, "html.parser")


def require_text(page, selector):
    node = page.select_one(selector)
    if node is None or not node.get_text(strip=True):
        raise CollectionError(f"Missing {selector}; page unavailable or structure changed")
    return node.get_text(" ", strip=True)


def parse_movie(page, movie_id):
    directors = []
    for director in page.select('#info a[rel="v:directedBy"]'):
        match = re.search(r"/(?:celebrity|person)/([0-9]+)/?", director.get("href", ""))
        directors.append({"name": director.get_text(strip=True),
                          "douban_person_id": match.group(1) if match else None})
    reviews = []
    for item in page.select("#hot-comments .comment-item"):
        author = item.select_one(".comment-info a")
        content = item.select_one(".short")
        if not author or not content or not content.get_text(strip=True):
            continue
        review = {"author": author.get_text(strip=True), "content": content.get_text(" ", strip=True)}
        date = item.select_one(".comment-time")
        if date and date.get_text(strip=True):
            review["date"] = (date.get("title") or date.get_text(strip=True)).strip()
        star = item.select_one(".rating")
        if star:
            match = re.search(r"\ballstar([1-5])0\b", " ".join(star.get("class", [])))
            if match:
                review["rating"] = int(match.group(1))
        reviews.append(review)
        if len(reviews) == 3:
            break
    year = re.search(r"\b[0-9]{4}\b", require_text(page, "h1 .year"))
    tags = [tag.get_text(strip=True) for tag in page.select('#info [property="v:genre"]')]
    if not all((year, tags, directors, reviews)):
        raise CollectionError(f"{movie_id}: year, genres, directors or public sample comments missing")
    votes = page.select_one('[property="v:votes"]')
    count = re.sub(r"\s|,", "", votes.get_text()) if votes else ""
    return {
        "douban_id": movie_id, "douban_url": f"{BASE}/subject/{movie_id}/",
        "title": require_text(page, 'h1 [property="v:itemreviewed"]'),
        "release_year": int(year.group()),
        "summary": require_text(page, '[property="v:summary"]'),
        "douban_score": require_text(page, '[property="v:average"]'),
        "douban_rating_count": int(count) if count.isdecimal() else None,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "directors": directors, "tags": tags, "douban_sample_reviews": reviews,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=10, choices=range(1, 21))
    parser.add_argument("--delay", type=float, default=5.0)
    parser.add_argument("--subject", action="append", default=[], help="Public movie subject ID")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 3 <= args.delay <= 3600 or any(
        not re.fullmatch(r"[0-9]{1,32}", item) for item in args.subject
    ):
        parser.error("delay must be 3–3600 seconds; subject IDs must be numeric")
    if args.output.exists():
        parser.error("output already exists; choose a new raw data file")
    records = []
    error = None
    try:
        with requests.Session() as session:
            pages = PublicPages(session, args.delay)
            subjects = args.subject
            if not subjects:
                top = pages.page(f"{BASE}/top250")
                subjects = [match.group(1) for anchor in top.select(".grid_view .hd a")
                            if (match := re.fullmatch(
                                rf"{re.escape(BASE)}/subject/([0-9]+)/?", anchor.get("href", "")
                            ))]
            if not subjects:
                raise CollectionError("No public movie links found")
            for movie_id in list(dict.fromkeys(subjects))[:args.limit]:
                records.append(parse_movie(pages.page(f"{BASE}/subject/{movie_id}/"), movie_id))
    except (CollectionError, requests.RequestException) as exc:
        error = exc
    if records:
        write_json(args.output, records)
        print(f"Saved {len(records)} raw records to {args.output}")
    if error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
