from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, StringConstraints

from app.auth import User, Viewer
from app.db import DB, found

router = APIRouter()
ReviewText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Rating(BaseModel):
    rating: Annotated[int, Field(strict=True, ge=1, le=5)]


class Review(BaseModel):
    content: ReviewText


class WatchStatus(BaseModel):
    status: Literal["want_to_watch", "watching", "watched"]


@router.get("/tags")
def tags(db: DB):
    return db.execute("SELECT tag_id, tag_name FROM tag ORDER BY tag_name, tag_id").fetchall()


def substring_pattern(query):
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@router.get("/movies")
def movies(db: DB, q: Annotated[str, Query(max_length=255)] = "", tag_id: int | None = None,
           limit: Annotated[int, Query(ge=1, le=100)] = 50,
           offset: Annotated[int, Query(ge=0)] = 0):
    return db.execute(
        """SELECT m.movie_id, m.title, m.release_year, m.douban_score,
                  s.average_rating, s.rating_count
           FROM movie m JOIN movie_rating_stats s USING (movie_id)
           WHERE m.title ILIKE %s
             AND (%s::bigint IS NULL OR EXISTS (
                 SELECT 1 FROM movie_tag t WHERE t.movie_id = m.movie_id AND t.tag_id = %s
             ))
           ORDER BY m.movie_id LIMIT %s OFFSET %s""",
        (substring_pattern(q.strip()), tag_id, tag_id, limit, offset),
    ).fetchall()


@router.get("/ranking")
def ranking(db: DB):
    return db.execute(
        """SELECT m.title, m.release_year, s.* FROM movie_rating_stats s JOIN movie m USING (movie_id)
           WHERE s.rating_count > 0 ORDER BY s.average_rating DESC, s.rating_count DESC, s.movie_id"""
    ).fetchall()


@router.get("/movies/{movie_id}")
def movie(db: DB, movie_id: int, viewer: Viewer):
    result = found(db.execute(
        """SELECT m.*, s.average_rating, s.rating_count, s.one_star_count, s.two_star_count,
                  s.three_star_count, s.four_star_count, s.five_star_count,
                  (SELECT rating FROM rating WHERE movie_id = m.movie_id AND user_id = %s) AS my_rating,
                  (SELECT status FROM user_movie_status WHERE movie_id = m.movie_id AND user_id = %s)
                      AS my_status
           FROM movie m JOIN movie_rating_stats s USING (movie_id) WHERE m.movie_id = %s""",
        (viewer, viewer, movie_id),
    ).fetchone(), "电影不存在")
    result["directors"] = db.execute(
        """SELECT d.* FROM director d JOIN movie_director md USING (director_id)
           WHERE md.movie_id = %s ORDER BY d.name, d.director_id""", (movie_id,),
    ).fetchall()
    result["tags"] = db.execute(
        """SELECT t.* FROM tag t JOIN movie_tag mt USING (tag_id)
           WHERE mt.movie_id = %s ORDER BY t.tag_name, t.tag_id""", (movie_id,),
    ).fetchall()
    result["reviews"] = db.execute(
        """SELECT r.*, u.nickname,
                  (SELECT count(*) FROM review_like l WHERE l.review_id = r.review_id) AS like_count,
                  EXISTS (SELECT 1 FROM review_like l WHERE l.review_id = r.review_id AND l.user_id = %s)
                      AS liked_by_me
           FROM review r JOIN app_user u USING (user_id) WHERE r.movie_id = %s
           ORDER BY r.created_at DESC, r.review_id DESC""", (viewer, movie_id),
    ).fetchall()
    return result


@router.post("/movies/{movie_id}/rating", status_code=201)
def create_rating(movie_id: int, body: Rating, db: DB, user: User):
    return db.execute(
        "INSERT INTO rating (user_id, movie_id, rating) VALUES (%s, %s, %s) RETURNING *",
        (user, movie_id, body.rating),
    ).fetchone()


@router.put("/movies/{movie_id}/rating")
def update_rating(movie_id: int, body: Rating, db: DB, user: User):
    return found(db.execute(
        "UPDATE rating SET rating = %s WHERE user_id = %s AND movie_id = %s RETURNING *",
        (body.rating, user, movie_id),
    ).fetchone())


@router.delete("/movies/{movie_id}/rating", status_code=204)
def delete_rating(movie_id: int, db: DB, user: User):
    found(db.execute("DELETE FROM rating WHERE user_id = %s AND movie_id = %s RETURNING 1",
                     (user, movie_id)).fetchone())


@router.post("/movies/{movie_id}/review", status_code=201)
def create_review(movie_id: int, body: Review, db: DB, user: User):
    return db.execute(
        "INSERT INTO review (user_id, movie_id, content) VALUES (%s, %s, %s) RETURNING *",
        (user, movie_id, body.content),
    ).fetchone()


@router.put("/movies/{movie_id}/review")
def update_review(movie_id: int, body: Review, db: DB, user: User):
    return found(db.execute(
        "UPDATE review SET content = %s WHERE user_id = %s AND movie_id = %s RETURNING *",
        (body.content, user, movie_id),
    ).fetchone())


@router.delete("/movies/{movie_id}/review", status_code=204)
def delete_review(movie_id: int, db: DB, user: User):
    found(db.execute("DELETE FROM review WHERE user_id = %s AND movie_id = %s RETURNING 1",
                     (user, movie_id)).fetchone())


@router.put("/movies/{movie_id}/status")
def set_status(movie_id: int, body: WatchStatus, db: DB, user: User):
    return db.execute(
        """INSERT INTO user_movie_status (user_id, movie_id, status) VALUES (%s, %s, %s)
           ON CONFLICT (user_id, movie_id) DO UPDATE SET status = EXCLUDED.status RETURNING *""",
        (user, movie_id, body.status),
    ).fetchone()


@router.delete("/movies/{movie_id}/status", status_code=204)
def delete_status(movie_id: int, db: DB, user: User):
    found(db.execute("DELETE FROM user_movie_status WHERE user_id = %s AND movie_id = %s RETURNING 1",
                     (user, movie_id)).fetchone())
