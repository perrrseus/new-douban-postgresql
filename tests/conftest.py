import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from app.main import create_app
from scripts.import_data import import_movies

ROOT = Path(__file__).resolve().parents[1]
load_dotenv()
TEST_CATALOG = [
    {
        "douban_id": "999000001", "douban_url": "https://movie.douban.com/subject/999000001/",
        "title": "试验电影 Alpha", "release_year": 2001, "summary": "集成测试专用构造数据。",
        "douban_score": "7.9", "douban_rating_count": 37, "collected_at": "2026-01-01T00:00:00+00:00",
        "directors": [{"name": "测试导演", "douban_person_id": "999100001"}],
        "tags": ["剧情", "科幻", "剧情"],
        "douban_sample_reviews": [{"author": "测试作者", "content": "仅用于测试 JSONB 导入。", "rating": 4}],
    },
    {
        "douban_id": "999000002", "douban_url": "https://movie.douban.com/subject/999000002/",
        "title": "试验电影 Beta", "release_year": 2010, "summary": "集成测试专用构造数据。",
        "douban_score": "8.5", "douban_rating_count": None, "collected_at": "2026-01-01T00:00:00+00:00",
        "directors": [{"name": "测试导演", "douban_person_id": "999100001"}],
        "tags": ["科幻"],
        "douban_sample_reviews": [{"author": "测试作者", "content": "仅用于测试 JSONB 导入。"}],
    },
]


@pytest.fixture
def test_dsn(monkeypatch):
    dsn = os.environ.get("TEST_DATABASE_URL", "")
    if not dsn or not conninfo_to_dict(dsn).get("dbname", "").endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must name a separate PostgreSQL database ending in _test")
    if os.environ.get("DATABASE_URL") == dsn:
        pytest.fail("The development and test databases must be separate")
    schema = "douban_test_" + uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as control:
        control.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public")
        control.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            scoped = make_conninfo(dsn, options=f"-c search_path={schema},public")
            with psycopg.connect(scoped, autocommit=True) as setup:
                for script in ("schema.sql", "indexes.sql"):
                    setup.execute((ROOT / "database" / script).read_text(encoding="utf-8"))
            monkeypatch.setenv("DATABASE_URL", scoped)
            monkeypatch.setenv("COOKIE_SECURE", "0")
            yield scoped
        finally:
            control.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture
def db(test_dsn):
    with psycopg.connect(test_dsn, autocommit=True) as connection:
        yield connection


@pytest.fixture
def catalog(db):
    import_movies(db, TEST_CATALOG)
    return dict(db.execute("SELECT douban_id, movie_id FROM movie").fetchall())


@pytest.fixture
def clients(test_dsn):
    app = create_app()
    with TestClient(app) as one, TestClient(app) as two:
        yield one, two


def add_account(client, username):
    details = {"username": username, "password": "fixture-pass-123", "nickname": username.capitalize()}
    response = client.post("/api/auth/register", json=details)
    assert response.status_code == 201, response.text
    login = client.post("/api/auth/login", json={k: details[k] for k in ("username", "password")})
    assert login.status_code == 200, login.text
    return login.json()["user_id"]
