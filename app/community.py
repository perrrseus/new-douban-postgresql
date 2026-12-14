from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, StringConstraints

from app.auth import User, Viewer
from app.db import DB, found

router = APIRouter()
Nonblank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class MovieList(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    description: str | None = None


class ListItem(BaseModel):
    recommendation: Nonblank | None = None


@router.get("/lists")
def lists(db: DB, user_id: int | None = None):
    return db.execute(
        """SELECT l.*, u.nickname FROM movie_list l JOIN app_user u USING (user_id)
           WHERE %s::bigint IS NULL OR l.user_id = %s
           ORDER BY l.created_at DESC, l.list_id DESC""", (user_id, user_id),
    ).fetchall()


@router.get("/lists/{list_id}")
def list_details(list_id: int, db: DB):
    record = found(db.execute(
        """SELECT l.*, u.nickname FROM movie_list l JOIN app_user u USING (user_id)
           WHERE l.list_id = %s""", (list_id,),
    ).fetchone(), "豆列不存在")
    record["movies"] = db.execute(
        """SELECT i.movie_id, m.title, i.recommendation, i.added_at
           FROM list_item i JOIN movie m USING (movie_id)
           WHERE i.list_id = %s ORDER BY i.added_at, i.movie_id""", (list_id,),
    ).fetchall()
    return record


@router.post("/lists", status_code=201)
def create_list(body: MovieList, db: DB, user: User):
    return db.execute(
        "INSERT INTO movie_list (user_id, name, description) VALUES (%s, %s, %s) RETURNING *",
        (user, body.name, body.description),
    ).fetchone()


@router.put("/lists/{list_id}")
def update_list(list_id: int, body: MovieList, db: DB, user: User):
    return found(db.execute(
        """UPDATE movie_list SET name = %s, description = %s WHERE list_id = %s AND user_id = %s
           RETURNING *""", (body.name, body.description, list_id, user),
    ).fetchone(), "自己的豆列不存在")


@router.delete("/lists/{list_id}", status_code=204)
def delete_list(list_id: int, db: DB, user: User):
    found(db.execute("DELETE FROM movie_list WHERE list_id = %s AND user_id = %s RETURNING 1",
                     (list_id, user)).fetchone(), "自己的豆列不存在")


@router.post("/lists/{list_id}/movies/{movie_id}", status_code=201)
def add_movie(list_id: int, movie_id: int, body: ListItem, db: DB, user: User):
    return found(db.execute(
        """INSERT INTO list_item (list_id, movie_id, recommendation)
           SELECT list_id, %s::bigint, %s::text FROM movie_list WHERE list_id = %s AND user_id = %s
           RETURNING *""", (movie_id, body.recommendation, list_id, user),
    ).fetchone(), "自己的豆列不存在")


@router.delete("/lists/{list_id}/movies/{movie_id}", status_code=204)
def remove_movie(list_id: int, movie_id: int, db: DB, user: User):
    found(db.execute(
        """DELETE FROM list_item i USING movie_list l
           WHERE i.list_id = l.list_id AND i.list_id = %s AND i.movie_id = %s AND l.user_id = %s
           RETURNING 1""", (list_id, movie_id, user),
    ).fetchone())


@router.post("/reviews/{review_id}/like", status_code=201)
def like(review_id: int, db: DB, user: User):
    return db.execute(
        "INSERT INTO review_like (user_id, review_id) VALUES (%s, %s) RETURNING *", (user, review_id),
    ).fetchone()


@router.delete("/reviews/{review_id}/like", status_code=204)
def unlike(review_id: int, db: DB, user: User):
    found(db.execute("DELETE FROM review_like WHERE user_id = %s AND review_id = %s RETURNING 1",
                     (user, review_id)).fetchone())


@router.get("/users")
def users(db: DB, viewer: Viewer, q: Annotated[str, Query(max_length=50)] = ""):
    return db.execute(
        """SELECT u.user_id, u.username, u.nickname,
                  EXISTS (SELECT 1 FROM follow f WHERE f.follower_id = %s AND f.followed_id = u.user_id)
                      AS followed_by_me
           FROM app_user u
           WHERE strpos(lower(u.username), lower(%s)) > 0 OR strpos(lower(u.nickname), lower(%s)) > 0
           ORDER BY u.user_id""", (viewer, q.strip(), q.strip()),
    ).fetchall()


@router.post("/users/{user_id}/follow", status_code=201)
def follow(user_id: int, db: DB, user: User):
    return db.execute(
        "INSERT INTO follow (follower_id, followed_id) VALUES (%s, %s) RETURNING *", (user, user_id),
    ).fetchone()


@router.delete("/users/{user_id}/follow", status_code=204)
def unfollow(user_id: int, db: DB, user: User):
    found(db.execute("DELETE FROM follow WHERE follower_id = %s AND followed_id = %s RETURNING 1",
                     (user, user_id)).fetchone())


@router.get("/users/{user_id}/following")
def following(user_id: int, db: DB):
    return db.execute(
        """SELECT u.user_id, u.username, u.nickname, f.created_at
           FROM follow f JOIN app_user u ON u.user_id = f.followed_id
           WHERE f.follower_id = %s ORDER BY f.created_at DESC, u.user_id""", (user_id,),
    ).fetchall()


@router.get("/users/{user_id}/followers")
def followers(user_id: int, db: DB):
    return db.execute(
        """SELECT u.user_id, u.username, u.nickname, f.created_at
           FROM follow f JOIN app_user u ON u.user_id = f.follower_id
           WHERE f.followed_id = %s ORDER BY f.created_at DESC, u.user_id""", (user_id,),
    ).fetchall()


@router.get("/feed")
def feed(db: DB, user: User, limit: Annotated[int, Query(ge=1, le=100)] = 30):
    return db.execute(
        """WITH events AS (
               SELECT 'rating' AS kind, r.user_id, r.movie_id, r.created_at AS activity_at,
                      r.rating, NULL::text AS content
               FROM follow f JOIN rating r ON r.user_id = f.followed_id WHERE f.follower_id = %s
               UNION ALL
               SELECT 'review', r.user_id, r.movie_id, r.created_at, NULL::smallint, r.content
               FROM follow f JOIN review r ON r.user_id = f.followed_id WHERE f.follower_id = %s
           )
           SELECT e.*, u.nickname, m.title FROM events e
           JOIN app_user u USING (user_id) JOIN movie m USING (movie_id)
           ORDER BY e.activity_at DESC, e.kind, e.user_id, e.movie_id LIMIT %s""",
        (user, user, limit),
    ).fetchall()
