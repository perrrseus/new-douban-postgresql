"""Parse fields from a public Douban movie detail document."""
import json
import re
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

from scripts.clean_data import clean_movie

BASE = "https://movie.douban.com"


class IncompleteMovie(ValueError):
    """The public document lacks a required movie field."""


def jsonld_movies(value):
    if isinstance(value, list):
        for item in value:
            yield from jsonld_movies(item)
    if isinstance(value, dict):
        kinds = value.get("@type", [])
        if isinstance(kinds, str):
            kinds = [kinds]
        if isinstance(kinds, list) and any(
            isinstance(kind, str) and kind.rsplit("/", 1)[-1] == "Movie" for kind in kinds
        ):
            yield value
        yield from jsonld_movies(value.get("@graph"))


def metadata(page):
    for script in page.select('script[type="application/ld+json"]'):
        try:
            value = json.loads(script.string or script.get_text())
        except ValueError:
            continue
        movie = next(jsonld_movies(value), None)
        if movie:
            return movie
    return {}


def text_value(value):
    return value.strip() if isinstance(value, str) else ""


def first_text(page, *selectors):
    for selector in selectors:
        for node in page.select(selector):
            value = node.get("content") if node.name == "meta" else node.get_text(" ", strip=True)
            if text_value(value):
                return value.strip()
    return ""


def director_record(name, url):
    parts = urlsplit(urljoin(BASE, url))
    match = re.fullmatch(r"/(?:celebrity|person|personage)/([0-9]{1,32})/?", parts.path)
    person_id = (match.group(1) if match and parts.hostname in {"movie.douban.com", "www.douban.com"}
                 else None)
    return {"name": name, "douban_person_id": person_id}


def movie_directors(page, metadata_value):
    from_dom = [
        director_record(node.get_text(" ", strip=True), node.get("href", ""))
        for node in page.select('#info a[rel="v:directedBy"]')
        if node.get_text(strip=True)
    ]
    if from_dom and all(director["douban_person_id"] for director in from_dom):
        return from_dom
    if isinstance(metadata_value, (dict, str)):
        metadata_value = [metadata_value]
    from_jsonld = []
    for person in metadata_value if isinstance(metadata_value, list) else []:
        if isinstance(person, dict) and text_value(person.get("name")):
            from_jsonld.append(director_record(person["name"].strip(), text_value(person.get("url"))))
        elif text_value(person):
            from_jsonld.append(director_record(person.strip(), ""))
    if from_dom:
        identified = {director["name"]: director for director in from_jsonld if director["douban_person_id"]}
        return [director if director["douban_person_id"] else identified.get(director["name"], director)
                for director in from_dom]
    return from_jsonld


def sample_reviews(page):
    for item in page.select("#hot-comments .comment-item, #comments-section .comment-item"):
        author = first_text(item, ".comment-info a")
        content = first_text(item, ".short")
        if not author or not content:
            continue
        review = {"author": author, "content": content}
        date = item.select_one(".comment-time")
        if date:
            value = (date.get("title") or date.get_text(strip=True)).strip()
            if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?: [0-9]{2}:[0-9]{2}:[0-9]{2})?", value):
                try:
                    review["date"] = datetime.fromisoformat(value).isoformat() if " " in value else value
                except ValueError:
                    pass
        for star in item.select(".rating, [class*='allstar']"):
            rating = re.search(r"\ballstar([1-5])0\b", " ".join(star.get("class", [])))
            if rating:
                review["rating"] = int(rating.group(1))
                break
        # One public example per movie meets the project requirement.
        return [review]
    return []


def parse_movie(page, movie_id, collected_at=None):
    url = f"{BASE}/subject/{movie_id}/"
    for identity in page.select('link[rel="canonical"], meta[property="og:url"]'):
        reported = urlsplit(urljoin(url, identity.get("href") or identity.get("content") or url))
        match = re.fullmatch(r"/subject/([0-9]+)/?", reported.path)
        if match and (reported.hostname != "movie.douban.com" or match.group(1) != movie_id):
            raise IncompleteMovie("page metadata identifies a different movie")
    movie = metadata(page)
    title = first_text(page, 'h1 [property="v:itemreviewed"]') or text_value(movie.get("name"))
    if not title:
        title = re.sub(r"\s*\(豆瓣\)\s*$", "", first_text(page, 'meta[property="og:title"]'))
    year_text = (
        first_text(page, "h1 .year")
        or text_value(movie.get("datePublished"))
        or first_text(page, 'meta[property="video:release_date"]', 'meta[itemprop="datePublished"]')
    )
    year = re.search(r"(?<![0-9])[0-9]{4}(?![0-9])", year_text)
    summary = (
        first_text(page, "#link-report .all", '#link-report [property="v:summary"]')
        or text_value(movie.get("description"))
        or first_text(page, '[property="v:summary"]', 'meta[property="og:description"]')
    )
    rating = movie.get("aggregateRating")
    rating = rating if isinstance(rating, dict) else {}
    score = first_text(page, '[property="v:average"]', 'meta[itemprop="ratingValue"]') or rating.get("ratingValue")
    votes = first_text(page, '[property="v:votes"]', 'meta[itemprop="ratingCount"]') or rating.get("ratingCount")
    count = re.sub(r"\s|,|，", "", str(votes))
    tags = [node.get_text(" ", strip=True) for node in page.select('#info [property="v:genre"]')
            if node.get_text(strip=True)]
    if not tags:
        genre = movie.get("genre", [])
        genres = genre if isinstance(genre, list) else [genre]
        tags = [tag.strip() for tag in genres if text_value(tag)]
    tags = tags or [node["content"].strip() for node in page.select('meta[property="video:tag"][content]')
                    if node["content"].strip()]
    directors = movie_directors(page, movie.get("director"))
    reviews = sample_reviews(page)
    required = {"title": title, "year": year, "summary": summary, "score": score is not None and score != "",
                "directors": directors, "genres": tags, "public short review": reviews}
    missing = [field for field, value in required.items() if not value]
    if missing:
        raise IncompleteMovie("missing " + ", ".join(missing))

    row = {
        "douban_id": movie_id, "douban_url": url, "title": title,
        "release_year": int(year.group()), "summary": summary,
        "douban_score": str(score), "douban_rating_count": int(count) if count.isdecimal() else None,
        "collected_at": collected_at or datetime.now(timezone.utc).isoformat(),
        "directors": directors, "tags": tags, "douban_sample_reviews": reviews,
    }
    try:
        clean_movie(row)
    except ValueError as exc:
        raise IncompleteMovie(str(exc)) from exc
    return row
