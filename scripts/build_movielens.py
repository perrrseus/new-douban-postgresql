"""Build a reproducible course seed from MovieLens and IMDb-matched Wikidata."""
import argparse
import csv
import hashlib
import io
import json
import re
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import requests

from scripts.clean_data import clean_records, write_json

ARCHIVE_URL = "https://files.grouplens.org/datasets/movielens/ml-latest-small.zip"
SPARQL_URL = "https://query.wikidata.org/sparql"
ROOT = Path(__file__).resolve().parents[1]


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def get_bytes(session, url, **kwargs):
    response = session.get(url, timeout=90, **kwargs)
    response.raise_for_status()
    return response.content


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=30, choices=range(20, 41))
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/cleaned")
    args = parser.parse_args()
    if any((args.output_dir / name).exists() for name in ("seed_movies.json", "source_manifest.json")):
        parser.error("output exists; use a new --output-dir to preserve previous datasets")
    raw = ROOT / "data/raw/movielens"
    metadata = ROOT / "data/raw/metadata"
    raw.mkdir(parents=True, exist_ok=True)
    metadata.mkdir(parents=True, exist_ok=True)
    with requests.Session() as session:
        session.headers["User-Agent"] = "NewDoubanCourseProject/1.0"
        archive = raw / "ml-latest-small.zip"
        if not archive.exists():
            body = get_bytes(session, ARCHIVE_URL)
            archive.write_bytes(body)
            write_json(raw / "download.json", {
                "url": ARCHIVE_URL, "downloaded_at": timestamp(), "sha256": digest(body),
            })
        archive_bytes = archive.read_bytes()
        download = json.loads((raw / "download.json").read_text(encoding="utf-8"))
        if digest(archive_bytes) != download["sha256"]:
            raise ValueError("MovieLens archive hash differs from the download record")
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as compressed:
            for name in ("movies.csv", "ratings.csv", "tags.csv", "links.csv", "README.txt"):
                content = compressed.read("ml-latest-small/" + name)
                target = raw / name
                if target.exists() and target.read_bytes() != content:
                    raise ValueError(f"raw {name} differs from the archived original")
                if not target.exists():
                    target.write_bytes(content)

        movies = {row["movieId"]: row for row in rows(raw / "movies.csv")}
        links = {row["movieId"]: row for row in rows(raw / "links.csv")}
        rating_sums = defaultdict(Decimal)
        rating_users = defaultdict(set)
        rating_times = defaultdict(list)
        for row in rows(raw / "ratings.csv"):
            mid, uid = row["movieId"], row["userId"]
            rating = Decimal(row["rating"])
            if not Decimal("0.5") <= rating <= 5 or rating * 2 != int(rating * 2):
                raise ValueError("unexpected MovieLens rating")
            if uid in rating_users[mid]:
                raise ValueError("duplicate MovieLens user/movie rating")
            rating_users[mid].add(uid)
            rating_sums[mid] += rating
            rating_times[mid].append(int(row["timestamp"]))
        tag_counts = defaultdict(Counter)
        for row in rows(raw / "tags.csv"):
            tag = " ".join(row["tag"].split()).casefold()
            if tag and len(tag) <= 50:
                tag_counts[row["movieId"]][tag] += 1
        ordered = sorted(rating_users, key=lambda mid: (-len(rating_users[mid]), int(mid)))[:65]
        values = " ".join(json.dumps("tt" + links[mid]["imdbId"]) for mid in ordered)
        query = (
            "SELECT ?imdb ?film ?filmLabel ?director ?directorLabel WHERE {\n"
            " VALUES ?imdb { " + values + " }\n"
            " ?film wdt:P345 ?imdb; wdt:P57 ?director.\n"
            ' SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }\n}'
        )
        query_path = metadata / "wikidata-query.rq"
        response_path = metadata / "wikidata-directors.json"
        # Reuse the captured response only with the exact query that produced it.
        if not response_path.exists() or not query_path.exists() or query_path.read_text(encoding="utf-8") != query:
            result = get_bytes(session, SPARQL_URL, params={"query": query, "format": "json"})
            response_path.write_bytes(result)
            query_path.write_text(query, encoding="utf-8")
        bindings = json.loads(response_path.read_text(encoding="utf-8"))["results"]["bindings"]
        by_imdb = defaultdict(list)
        for binding in bindings:
            by_imdb[binding["imdb"]["value"]].append(binding)
        collected = timestamp()
        seeds, sources, skipped = [], [], []
        for mid in ordered:
            original = movies[mid]
            match = re.search(r"\s*\(([0-9]{4})\)\s*$", original["title"])
            imdb_id = "tt" + links[mid]["imdbId"]
            matches = by_imdb[imdb_id]
            films = {row["film"]["value"] for row in matches}
            if not match or len(films) != 1:
                skipped.append({"movieId": mid, "reason": "missing year or ambiguous/missing IMDb match"})
                continue
            director_map = {}
            for binding in matches:
                qid = binding["director"]["value"].rsplit("/", 1)[-1]
                name = binding["directorLabel"]["value"]
                if re.fullmatch(r"Q[1-9][0-9]*", qid) and name != qid:
                    director_map[qid] = name
            if not director_map:
                skipped.append({"movieId": mid, "reason": "no named director"})
                continue
            title, year = original["title"][:match.start()].strip(), int(match.group(1))
            genres = [genre for genre in original["genres"].split("|") if genre != "(no genres listed)"]
            if not genres:
                continue
            count = len(rating_users[mid])
            mean = rating_sums[mid] / count
            score = (mean * 2).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            tags = list(dict.fromkeys(genres + [
                tag for tag, frequency in sorted(tag_counts[mid].items(), key=lambda item: (-item[1], item[0]))[:3]
            ]))
            director_names = "、".join(director_map.values())
            summary = f"《{title}》于 {year} 年上映，由{director_names}执导。MovieLens 将其归类为 {'、'.join(genres)}。"
            sample = {
                "author": "演示用户（原创示例）",
                "content": f"演示短评：我会从 {'、'.join(genres[:2])} 的类型特点来讨论《{title}》，也期待在平台分享观影感受。",
            }
            seeds.append({
                "douban_id": mid, "douban_url": f"https://movielens.org/movies/{mid}",
                "title": title, "release_year": year, "summary": summary,
                "douban_score": str(score), "douban_rating_count": count, "collected_at": collected,
                "directors": [{"name": name, "douban_person_id": qid} for qid, name in sorted(director_map.items())],
                "tags": tags, "douban_sample_reviews": [sample],
            })
            sources.append({
                "movieId": mid, "imdbId": imdb_id, "tmdbId": links[mid]["tmdbId"],
                "movie_source": "movies.csv", "movie_url": f"https://movielens.org/movies/{mid}",
                "original_title": original["title"], "wikidata_movie": next(iter(films)),
                "matching_rule": "Exact IMDb ID from links.csv, Wikidata P345; director P57",
                "directors": [{"wikidata_id": qid, "name": name, "source": f"https://www.wikidata.org/wiki/{qid}"}
                              for qid, name in sorted(director_map.items())],
                "rating_source": "ratings.csv", "rating_sum_5_scale": str(rating_sums[mid]),
                "rating_users": count, "mean_5_scale": str(mean), "score_10_scale": str(score),
                "rating_timestamp_min": min(rating_times[mid]), "rating_timestamp_max": max(rating_times[mid]),
                "genres": genres, "user_tags": dict(tag_counts[mid]),
                "summary_rule": "Original factual introduction using verified year, genres and directors",
                "sample_reviews": "Original generated demonstration text; author explicitly marked as demo",
            })
            if len(seeds) == args.count:
                break
        if len(seeds) < args.count:
            raise ValueError(f"only {len(seeds)} reliable metadata matches, expected {args.count}")
        cleaned = clean_records(seeds)
        write_json(raw / f"seed_input_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')}.json", seeds)
        manifest = {
            "built_at": collected, "movielens_download": download,
            "dataset_terms": "MovieLens original README.txt retained in data/MOVIELENS_README.txt",
            "citation": "F. Maxwell Harper and Joseph A. Konstan. 2015. The MovieLens Datasets: History and Context. DOI 10.1145/2827872",
            "wikidata_license": "CC0", "metadata_endpoint": SPARQL_URL,
            "metadata_query": query, "metadata_sha256": digest(response_path.read_bytes()),
            "metadata_local_capture_time": datetime.fromtimestamp(response_path.stat().st_mtime, timezone.utc).isoformat(),
            "file_sha256": {name: digest((raw / name).read_bytes())
                            for name in ("movies.csv", "ratings.csv", "tags.csv", "links.csv")},
            "score_rule": "ROUND_HALF_UP(2 * SUM(rating) / COUNT(DISTINCT userId), 1 decimal)",
            "selection_rule": "Highest rating-user counts first, numeric movieId tie-break, exact IMDb match with named director",
            "skipped": skipped, "movies": sources,
        }
        (ROOT / "data/MOVIELENS_README.txt").write_bytes((raw / "README.txt").read_bytes())
        write_json(args.output_dir / "seed_movies.json", cleaned)
        write_json(args.output_dir / "source_manifest.json", manifest)
        print(f"Built {len(cleaned)} movies, {len(set(tag for film in cleaned for tag in film['tags']))} tags")


if __name__ == "__main__":
    main()
