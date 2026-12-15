"""Import validated movie samples into PostgreSQL in one transaction."""
import argparse
import json
import os
from decimal import Decimal
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

from scripts.clean_data import clean_records

MOVIE_FIELDS = (
    "title", "release_year", "summary", "douban_id", "douban_url", "douban_score",
    "douban_rating_count", "collected_at", "douban_sample_reviews",
)


def director_id(conn, movie_id, director):
    name, person_id = director["name"], director["douban_person_id"]
    if person_id is not None:
        known = conn.execute(
            "SELECT director_id FROM director WHERE douban_person_id = %s", (person_id,)
        ).fetchone()
        if known:
            return known[0]
        linked = conn.execute(
            """UPDATE director SET douban_person_id = %s
               WHERE director_id = (
                   SELECT d.director_id FROM director d JOIN movie_director md USING (director_id)
                   WHERE md.movie_id = %s AND d.name = %s AND d.douban_person_id IS NULL
                   ORDER BY d.director_id LIMIT 1
               ) RETURNING director_id""",
            (person_id, movie_id, name),
        ).fetchone()
        if linked:
            return linked[0]
    else:
        linked = conn.execute(
            """SELECT d.director_id FROM director d JOIN movie_director md USING (director_id)
               WHERE md.movie_id = %s AND d.name = %s
               ORDER BY d.douban_person_id NULLS LAST, d.director_id LIMIT 1""",
            (movie_id, name),
        ).fetchone()
        if linked:
            return linked[0]
        by_name = conn.execute(
            """SELECT director_id FROM director WHERE name = %s AND douban_person_id IS NULL
               ORDER BY director_id LIMIT 1""", (name,),
        ).fetchone()
        if by_name:
            return by_name[0]
    return conn.execute(
        """INSERT INTO director (name, douban_person_id) VALUES (%s, %s)
           ON CONFLICT (douban_person_id) DO UPDATE SET name = EXCLUDED.name
           RETURNING director_id""", (name, person_id),
    ).fetchone()[0]


def counts(conn):
    return conn.execute(
        """SELECT (SELECT count(*) FROM movie), (SELECT count(*) FROM director),
                  (SELECT count(*) FROM tag), (SELECT count(*) FROM movie_director),
                  (SELECT count(*) FROM movie_tag), (SELECT count(*) FROM review)"""
    ).fetchone()


def import_movies(conn, records):
    movies = clean_records(records)
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(2049913501)")
        before = counts(conn)
        for movie in movies:
            existing = conn.execute(
                "SELECT douban_url FROM movie WHERE douban_id = %s", (movie["douban_id"],)
            ).fetchone()
            if existing and existing[0] != movie["douban_url"]:
                raise ValueError("external movie ID is already used by a different source")
            values = movie | {
                "douban_sample_reviews": Jsonb(movie["douban_sample_reviews"]),
                "douban_score": Decimal(movie["douban_score"]),
            }
            result = conn.execute(
                """INSERT INTO movie (
                       title, release_year, summary, douban_id, douban_url, douban_score,
                       douban_rating_count, collected_at, douban_sample_reviews
                   ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (douban_id) DO UPDATE SET title = EXCLUDED.title,
                       release_year = EXCLUDED.release_year, summary = EXCLUDED.summary,
                       douban_url = EXCLUDED.douban_url, douban_score = EXCLUDED.douban_score,
                       douban_rating_count = EXCLUDED.douban_rating_count,
                       collected_at = EXCLUDED.collected_at,
                       douban_sample_reviews = EXCLUDED.douban_sample_reviews
                   WHERE movie.collected_at <= EXCLUDED.collected_at
                   RETURNING movie_id""",
                tuple(values[key] for key in MOVIE_FIELDS),
            ).fetchone()
            if result is None:
                continue
            movie_id = result[0]
            for director in movie["directors"]:
                conn.execute(
                    "INSERT INTO movie_director VALUES (%s, %s) ON CONFLICT DO NOTHING",
                    (movie_id, director_id(conn, movie_id, director)),
                )
            for tag in movie["tags"]:
                tag_id = conn.execute(
                    """INSERT INTO tag (tag_name) VALUES (%s)
                       ON CONFLICT (tag_name) DO UPDATE SET tag_name = EXCLUDED.tag_name
                       RETURNING tag_id""", (tag,),
                ).fetchone()[0]
                conn.execute("INSERT INTO movie_tag VALUES (%s, %s) ON CONFLICT DO NOTHING",
                             (movie_id, tag_id))

        total, incomplete = conn.execute(
            """SELECT count(*), count(*) FILTER (
                   WHERE NOT EXISTS (SELECT 1 FROM movie_director md WHERE md.movie_id = m.movie_id)
                      OR NOT EXISTS (SELECT 1 FROM movie_tag mt WHERE mt.movie_id = m.movie_id)
                      OR EXISTS (
                          SELECT 1 FROM jsonb_array_elements(m.douban_sample_reviews) AS sample(value)
                          WHERE jsonb_typeof(sample.value) <> 'object'
                             OR jsonb_typeof(sample.value -> 'author') IS DISTINCT FROM 'string'
                             OR jsonb_typeof(sample.value -> 'content') IS DISTINCT FROM 'string'
                             OR (sample.value ->> 'author') !~ '[^[:space:]]'
                             OR (sample.value ->> 'content') !~ '[^[:space:]]'
                      )
               )
               FROM movie m WHERE m.douban_id = ANY(%s)""",
            ([movie["douban_id"] for movie in movies],),
        ).fetchone()
        if total != len(movies) or incomplete:
            raise ValueError(f"Import check failed: expected {len(movies)}, got {total}, incomplete {incomplete}")
        return before, counts(conn)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        parser.error("DATABASE_URL is required")
    try:
        records = json.loads(args.input.read_text(encoding="utf-8"))
        with psycopg.connect(url, connect_timeout=5) as connection:
            before, after = import_movies(connection, records)
    except (OSError, ValueError, psycopg.Error) as exc:
        parser.exit(1, f"Import failed: {exc}\n")
    print("Counts: movie, director, tag, movie_director, movie_tag, review")
    print(f"Before: {before}\nAfter:  {after}")


if __name__ == "__main__":
    main()
