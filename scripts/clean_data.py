"""Validate and normalize captured movie records."""
import argparse
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path


def clean_text(value, limit=None):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError("expected nonblank text")
    value = value.strip()
    if limit is not None and len(value) > limit:
        raise ValueError(f"text exceeds {limit} characters")
    return value


def external_id(value, *, person=False):
    value = clean_text(value, 32)
    pattern = r"(?:[0-9]+|Q[1-9][0-9]*)" if person else r"[0-9]+"
    if not re.fullmatch(pattern, value):
        raise ValueError("invalid external ID")
    return value


def integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"expected integer in [{minimum}, {maximum}]")
    return value


def clean_movie(row):
    if not isinstance(row, dict):
        raise ValueError("movie must be an object")
    douban_id = external_id(row["douban_id"])
    url = clean_text(row["douban_url"])
    if url not in {
        f"https://movie.douban.com/subject/{douban_id}/",
        f"https://movielens.org/movies/{douban_id}",
    }:
        raise ValueError("source URL does not match external movie ID")
    collected = datetime.fromisoformat(clean_text(row["collected_at"]))
    if collected.utcoffset() is None:
        raise ValueError("collection timestamp requires an offset")
    try:
        score = Decimal(str(row["douban_score"]))
        if not score.is_finite() or not 0 <= score <= 10 or score != round(score, 1):
            raise ValueError("invalid Douban score")
    except InvalidOperation as exc:
        raise ValueError("invalid Douban score") from exc

    directors, tags, reviews = row["directors"], row["tags"], row["douban_sample_reviews"]
    if not all(isinstance(v, list) and v for v in (directors, tags, reviews)):
        raise ValueError("directors, tags and reviews must be nonempty arrays")
    unique_directors = {}
    for director in directors:
        if not isinstance(director, dict):
            raise ValueError("director must be an object")
        name = clean_text(director["name"], 100)
        person_id = director.get("douban_person_id")
        person_id = external_id(person_id, person=True) if person_id is not None else None
        key = ("id", person_id) if person_id else ("name", name)
        unique_directors.setdefault(key, {"name": name, "douban_person_id": person_id})
    known_names = {d["name"] for d in unique_directors.values() if d["douban_person_id"]}
    clean_directors = [d for d in unique_directors.values()
                       if d["douban_person_id"] or d["name"] not in known_names]
    clean_reviews = {}
    for review in reviews:
        if not isinstance(review, dict):
            raise ValueError("short review must be an object")
        author = clean_text(review["author"])
        content = clean_text(review["content"])
        normalized = {"author": author, "content": content}
        if review.get("rating") is not None:
            normalized["rating"] = integer(review["rating"], 1, 5)
        if review.get("date") is not None:
            value = clean_text(review["date"])
            normalized["date"] = (date.fromisoformat(value).isoformat() if len(value) == 10
                                  else datetime.fromisoformat(value).isoformat())
        clean_reviews.setdefault((author, content), normalized)
    count = row.get("douban_rating_count")
    return {
        "douban_id": douban_id, "douban_url": url,
        "title": clean_text(row["title"], 255),
        "release_year": integer(row["release_year"], 1888, 32767),
        "summary": clean_text(row["summary"]),
        "douban_score": str(round(score, 1)),
        "douban_rating_count": integer(count, 0, 2147483647) if count is not None else None,
        "collected_at": collected.isoformat(),
        "directors": clean_directors,
        "tags": list(dict.fromkeys(clean_text(tag, 50) for tag in tags)),
        "douban_sample_reviews": list(clean_reviews.values()),
    }


def clean_records(records):
    if not isinstance(records, list) or not records:
        raise ValueError("expected a nonempty JSON array of movies")
    unique = {}
    for index, record in enumerate(records, 1):
        try:
            movie = clean_movie(record)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"record {index}: {exc}") from exc
        previous = unique.get(movie["douban_id"])
        if previous is None or datetime.fromisoformat(movie["collected_at"]) > datetime.fromisoformat(
            previous["collected_at"]
        ):
            unique[movie["douban_id"]] = movie
    return list(unique.values())


def write_json(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    # Preserve existing captures if a command is repeated with the same path.
    with path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(records, output, ensure_ascii=False, indent=2)
        output.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        records = json.loads(args.input.read_text(encoding="utf-8"))
        movies = clean_records(records)
        write_json(args.output, movies)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Raw records: {len(records)}; validated unique movies: {len(movies)}")


if __name__ == "__main__":
    main()
