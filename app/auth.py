import os
import secrets
import time
from threading import Lock
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints

from app.db import DB, found

router = APIRouter()
COOKIE = "douban_session"
SESSION_SECONDS = 12 * 60 * 60
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe())
Text50 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class Sessions:
    def __init__(self):
        self.tokens = {}
        self.lock = Lock()

    def issue(self, user_id, previous):
        with self.lock:
            now = time.monotonic()
            self.tokens = {token: entry for token, entry in self.tokens.items() if entry[1] > now}
            self.tokens.pop(previous, None)
            token = secrets.token_urlsafe(32)
            self.tokens[token] = (user_id, now + SESSION_SECONDS)
            return token

    def get(self, token):
        with self.lock:
            entry = self.tokens.get(token)
            if entry and entry[1] > time.monotonic():
                return entry[0]
            self.tokens.pop(token, None)
        return None

    def revoke(self, token):
        with self.lock:
            self.tokens.pop(token, None)


class Credentials(BaseModel):
    username: Text50
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class Registration(Credentials):
    nickname: Text50
    password: Annotated[str, StringConstraints(min_length=8, max_length=128)]


SessionCookie = Annotated[str | None, Cookie(alias=COOKIE)]


def viewer(request: Request, token: SessionCookie = None):
    return request.app.state.sessions.get(token)


Viewer = Annotated[int | None, Depends(viewer)]


def authenticated(db: DB, user: Viewer):
    if user is None or db.execute("SELECT 1 FROM app_user WHERE user_id = %s", (user,)).fetchone() is None:
        raise HTTPException(401, "请先登录")
    return user


User = Annotated[int, Depends(authenticated)]


@router.post("/auth/register", status_code=201)
def register(body: Registration, db: DB):
    return db.execute(
        """INSERT INTO app_user (username, nickname, password_hash) VALUES (%s, %s, %s)
           RETURNING user_id, username, nickname, created_at""",
        (body.username, body.nickname, hasher.hash(body.password)),
    ).fetchone()


@router.post("/auth/login")
def login(body: Credentials, response: Response, request: Request, db: DB,
          token: SessionCookie = None):
    user = db.execute(
        "SELECT user_id, username, nickname, created_at, password_hash FROM app_user WHERE username = %s",
        (body.username,),
    ).fetchone()
    encoded = user.pop("password_hash") if user else dummy_hash
    try:
        hasher.verify(encoded, body.password)
    except VerificationError as exc:
        raise HTTPException(401, "用户名或密码错误") from exc
    if user is None:
        raise HTTPException(401, "用户名或密码错误")
    if hasher.check_needs_rehash(encoded):
        db.execute("UPDATE app_user SET password_hash = %s WHERE user_id = %s AND password_hash = %s",
                   (hasher.hash(body.password), user["user_id"], encoded))
    response.set_cookie(
        COOKIE, request.app.state.sessions.issue(user["user_id"], token),
        max_age=SESSION_SECONDS, httponly=True, samesite="strict",
        secure=os.environ.get("COOKIE_SECURE") == "1",
    )
    return user


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, token: SessionCookie = None):
    request.app.state.sessions.revoke(token)
    response.delete_cookie(COOKIE, samesite="strict", httponly=True,
                           secure=os.environ.get("COOKIE_SECURE") == "1")


@router.get("/me")
def profile(db: DB, user: User):
    return found(db.execute(
        "SELECT user_id, username, nickname, created_at FROM app_user WHERE user_id = %s", (user,)
    ).fetchone())


@router.get("/me/records")
def records(db: DB, user: User):
    queries = {
        "ratings": """SELECT r.*, m.title FROM rating r JOIN movie m USING (movie_id)
                      WHERE r.user_id = %s ORDER BY r.updated_at DESC, r.movie_id""",
        "reviews": """SELECT r.*, m.title FROM review r JOIN movie m USING (movie_id)
                      WHERE r.user_id = %s ORDER BY r.updated_at DESC, r.review_id""",
        "statuses": """SELECT s.*, m.title FROM user_movie_status s JOIN movie m USING (movie_id)
                       WHERE s.user_id = %s ORDER BY s.updated_at DESC, s.movie_id""",
        "lists": """SELECT * FROM movie_list WHERE user_id = %s ORDER BY created_at DESC, list_id""",
    }
    return {kind: db.execute(query, (user,)).fetchall() for kind, query in queries.items()}
