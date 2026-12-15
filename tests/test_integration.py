from copy import deepcopy

import psycopg
import pytest

from scripts.clean_data import clean_records
from scripts.import_data import counts, import_movies
from tests.conftest import TEST_CATALOG, add_account

pytestmark = pytest.mark.integration


def test_schema_objects(db):
    tables = {
        "movie", "director", "tag", "app_user", "rating", "review", "user_movie_status", "movie_list",
        "movie_director", "movie_tag", "list_item", "review_like", "follow",
    }
    assert set(db.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()"
    ).fetchall()) == {(table,) for table in tables}
    assert db.execute(
        "SELECT viewname FROM pg_views WHERE schemaname = current_schema()"
    ).fetchall() == [("movie_rating_stats",)]
    indexes = db.execute(
        "SELECT indexdef FROM pg_indexes WHERE schemaname = current_schema() AND left(indexname, 4) = 'idx_'"
    ).fetchall()
    assert len(indexes) == 11
    assert any("USING gin (title gin_trgm_ops)" in row[0] for row in indexes)
    assert db.execute("""
        SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
        WHERE NOT t.tgisinternal AND c.relnamespace = current_schema()::regnamespace
    """).fetchone() == (4,)


def test_import_and_repeat(db):
    records = clean_records([*TEST_CATALOG, deepcopy(TEST_CATALOG[0])])
    initial, imported = import_movies(db, records)
    assert initial == (0, 0, 0, 0, 0, 0)
    assert imported == (2, 1, 2, 2, 3, 0)
    assert import_movies(db, records) == (imported, imported)
    departments = db.execute("""
        SELECT m.title, count(DISTINCT md.director_id), count(DISTINCT mt.tag_id)
        FROM movie m JOIN movie_director md USING (movie_id) JOIN movie_tag mt USING (movie_id)
        GROUP BY m.movie_id ORDER BY m.title
    """).fetchall()
    assert departments == [("试验电影 Alpha", 1, 2), ("试验电影 Beta", 1, 1)]
    assert db.execute("SELECT jsonb_array_length(douban_sample_reviews) FROM movie").fetchall() == [(1,), (1,)]


def test_import_invalid_record_is_atomic(db):
    records = deepcopy(TEST_CATALOG)
    records[1]["directors"] = []
    with pytest.raises(ValueError, match="nonempty arrays"):
        import_movies(db, records)
    assert db.execute("SELECT count(*) FROM movie").fetchone() == (0,)
    assert db.execute("SELECT count(*) FROM director").fetchone() == (0,)


def test_import_source_collision_rolls_back_partial_writes(db):
    existing = deepcopy(TEST_CATALOG[1])
    existing["douban_url"] = f"https://movielens.org/movies/{existing['douban_id']}"
    import_movies(db, [existing])
    before = counts(db)
    # The first movie and its relations are inserted before the second ID collides.
    with pytest.raises(ValueError, match="different source"):
        import_movies(db, TEST_CATALOG)
    assert counts(db) == before
    assert db.execute("SELECT douban_id, douban_url FROM movie").fetchall() == [
        (existing["douban_id"], existing["douban_url"])
    ]


def test_accounts_and_revocation(clients, db):
    one, two = clients
    assert one.get("/api/me").status_code == 401
    user = add_account(one, "alice")
    duplicate = one.post("/api/auth/register", json={
        "username": "alice", "password": "fixture-pass-123", "nickname": "again",
    })
    assert duplicate.status_code == 409
    assert two.post("/api/auth/login", json={"username": "alice", "password": "bad"}).status_code == 401
    assert one.get("/api/me").json()["user_id"] == user
    assert db.execute("SELECT password_hash FROM app_user").fetchone()[0].startswith("$argon2id$")
    token = one.cookies.get("douban_session")
    assert one.post("/api/auth/logout").status_code == 204
    assert one.get("/api/me").status_code == 401
    assert two.get("/api/me", headers={"Cookie": "douban_session=" + token}).status_code == 401


def test_search_and_details(clients, catalog):
    one, _ = clients
    tags = {tag["tag_name"]: tag["tag_id"] for tag in one.get("/api/tags").json()}
    assert len(one.get("/api/movies").json()) == 2
    assert [m["title"] for m in one.get("/api/movies", params={"q": "alpha"}).json()] == ["试验电影 Alpha"]
    assert len(one.get("/api/movies", params={"tag_id": tags["科幻"]}).json()) == 2
    assert len(one.get("/api/movies", params={"tag_id": tags["剧情"]}).json()) == 1
    assert one.get("/api/movies", params={"q": "%"}).json() == []
    details = one.get(f"/api/movies/{catalog['999000001']}").json()
    assert [d["name"] for d in details["directors"]] == ["测试导演"]
    assert len(details["tags"]) == 2
    assert details["reviews"] == [] and len(details["douban_sample_reviews"]) == 1
    assert one.get("/api/movies/500").status_code == 404


def test_rating_lifecycle_ranking_and_statistics(clients, catalog):
    one, two = clients
    movie = catalog["999000001"]
    other_movie = catalog["999000002"]
    path = f"/api/movies/{movie}"
    assert one.post(path + "/rating", json={"rating": 5}).status_code == 401
    add_account(one, "alice")
    add_account(two, "bob")

    def stats(avg, count, *stars):
        data = one.get(path).json()
        assert (data["average_rating"], data["rating_count"]) == (avg, count)
        assert [data[f"{star}_star_count"] for star in ("one", "two", "three", "four", "five")] == list(stars)

    stats(None, 0, 0, 0, 0, 0, 0)
    assert one.post(path + "/rating", json={"rating": 5}).status_code == 201
    assert one.post(path + "/rating", json={"rating": 3}).status_code == 409
    for invalid in (0, 6, 2.5, True):
        assert two.post(path + "/rating", json={"rating": invalid}).status_code == 422
    assert two.put(path + "/rating", json={"rating": 2}).status_code == 404
    assert two.delete(path + "/rating").status_code == 404
    assert two.post(path + "/rating", json={"rating": 2}).status_code == 201
    assert one.post(f"/api/movies/{other_movie}/rating", json={"rating": 4}).status_code == 201
    stats(3.5, 2, 0, 1, 0, 0, 1)
    assert [m["movie_id"] for m in one.get("/api/ranking").json()] == [other_movie, movie]
    updated = one.put(path + "/rating", json={"rating": 1}).json()
    assert updated["updated_at"] > updated["created_at"]
    stats(1.5, 2, 1, 1, 0, 0, 0)
    assert two.delete(path + "/rating").status_code == 204
    stats(1, 1, 1, 0, 0, 0, 0)
    assert one.delete(path + "/rating").status_code == 204
    stats(None, 0, 0, 0, 0, 0, 0)


def test_review_and_likes(clients, catalog, db):
    one, two = clients
    add_account(one, "alice")
    add_account(two, "bob")
    movie = catalog["999000001"]
    path = f"/api/movies/{movie}"
    review = one.post(path + "/review", json={"content": "第一版"}).json()
    review_id = review["review_id"]
    assert one.get(path).json()["my_rating"] is None
    assert one.post(path + "/review", json={"content": "重复"}).status_code == 409
    assert two.put(path + "/review", json={"content": "越权"}).status_code == 404
    assert two.delete(path + "/review").status_code == 404
    like = f"/api/reviews/{review_id}/like"
    assert one.post(like).status_code == 422
    assert two.post(like).status_code == 201
    assert two.post(like).status_code == 409
    updated = one.put(path + "/review", json={"content": "第二版"}).json()
    assert updated["review_id"] == review_id and updated["updated_at"] > updated["created_at"]
    assert two.get(path).json()["reviews"][0]["like_count"] == 1
    assert two.delete(like).status_code == 204
    assert two.get(path).json()["reviews"][0]["like_count"] == 0
    assert two.post(like).status_code == 201
    assert one.delete(path + "/review").status_code == 204
    assert db.execute("SELECT count(*) FROM review_like").fetchone() == (0,)


def test_status_and_personal_history(clients, catalog):
    one, two = clients
    add_account(one, "alice")
    add_account(two, "bob")
    movie = catalog["999000001"]
    path = f"/api/movies/{movie}/status"
    assert one.put(path, json={"status": "want_to_watch"}).status_code == 200
    first = one.get("/api/me/records").json()["statuses"][0]
    assert first["status"] == "want_to_watch"
    assert two.delete(path).status_code == 404
    for status in ("watching", "watched"):
        assert one.put(path, json={"status": status}).json()["status"] == status
    assert one.put(path, json={"status": "invalid"}).status_code == 422
    last = one.get("/api/me/records").json()["statuses"][0]
    assert last["status"] == "watched" and last["updated_at"] > first["updated_at"]
    assert one.delete(path).status_code == 204
    assert one.get("/api/me/records").json()["statuses"] == []


def test_personal_records_complete_and_isolated(clients, catalog):
    one, two = clients
    assert two.get("/api/me/records").status_code == 401
    alice = add_account(one, "alice")
    bob = add_account(two, "bob")
    for client, user, external_id, score in (
        (one, alice, "999000001", 5), (two, bob, "999000002", 2),
    ):
        movie = catalog[external_id]
        path = f"/api/movies/{movie}"
        assert client.post(path + "/rating", json={"rating": score}).status_code == 201
        assert client.post(path + "/review", json={"content": f"user {user} review"}).status_code == 201
        assert client.put(path + "/status", json={"status": "watching"}).status_code == 200
        created = client.post("/api/lists", json={"name": f"user {user} list", "description": "personal"})
        assert created.status_code == 201
        data = client.get("/api/me/records").json()
        assert set(data) == {"ratings", "reviews", "statuses", "lists"}
        for kind in data:
            assert len(data[kind]) == 1
            assert data[kind][0]["user_id"] == user
        for kind in ("ratings", "reviews", "statuses"):
            assert data[kind][0]["movie_id"] == movie
            assert data[kind][0]["title"] == ("试验电影 Alpha" if external_id == "999000001" else "试验电影 Beta")
        assert data["ratings"][0]["rating"] == score
        assert data["reviews"][0]["content"] == f"user {user} review"
        assert data["statuses"][0]["status"] == "watching"
        assert data["lists"][0]["list_id"] == created.json()["list_id"]
        assert data["lists"][0]["name"] == f"user {user} list"
    # Re-read Alice after Bob has created all four record types.
    alice_records = one.get("/api/me/records").json()
    assert all(len(items) == 1 and items[0]["user_id"] == alice for items in alice_records.values())
    assert one.post("/api/auth/logout").status_code == 204
    assert one.get("/api/me/records").status_code == 401


def test_movie_lists_and_permission(clients, catalog, db):
    one, two = clients
    add_account(one, "alice")
    add_account(two, "bob")
    first, second = catalog.values()
    created = one.post("/api/lists", json={"name": "周末", "description": "初稿"})
    assert created.status_code == 201
    path = f"/api/lists/{created.json()['list_id']}"
    assert two.get(path).json()["name"] == "周末"
    assert two.put(path, json={"name": "越权"}).status_code == 404
    assert two.delete(path).status_code == 404
    assert one.put(path, json={"name": "假期"}).json()["name"] == "假期"
    assert two.post(path + f"/movies/{first}", json={}).status_code == 404
    assert one.post(path + f"/movies/{second}", json={"recommendation": "先看"}).status_code == 201
    assert one.post(path + f"/movies/{first}", json={"recommendation": "再看"}).status_code == 201
    assert one.post(path + f"/movies/{first}", json={}).status_code == 409
    assert [m["movie_id"] for m in two.get(path).json()["movies"]] == [second, first]
    assert two.delete(path + f"/movies/{first}").status_code == 404
    assert one.delete(path + f"/movies/{first}").status_code == 204
    assert one.delete(path).status_code == 204
    assert db.execute("SELECT count(*) FROM list_item").fetchone() == (0,)


def test_followers_following_and_activity(clients, catalog):
    one, two = clients
    alice = add_account(one, "alice")
    bob = add_account(two, "bob")
    assert one.post(f"/api/users/{alice}/follow").status_code == 422
    assert one.post(f"/api/users/{bob}/follow").status_code == 201
    assert one.post(f"/api/users/{bob}/follow").status_code == 409
    assert one.get(f"/api/users/{alice}/following").json()[0]["user_id"] == bob
    assert two.get(f"/api/users/{bob}/followers").json()[0]["user_id"] == alice
    path = f"/api/movies/{catalog['999000001']}"
    assert two.post(path + "/rating", json={"rating": 4}).status_code == 201
    assert two.post(path + "/review", json={"content": "好看"}).status_code == 201
    assert [event["kind"] for event in one.get("/api/feed").json()] == ["review", "rating"]
    assert two.get("/api/feed").json() == []
    assert one.delete(f"/api/users/{bob}/follow").status_code == 204
    assert one.get("/api/feed").json() == []


def test_direct_sql_constraints_and_foreign_key_actions(clients, catalog, db):
    one, two = clients
    alice = add_account(one, "alice")
    bob = add_account(two, "bob")
    first, second = catalog.values()
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("INSERT INTO rating (user_id, movie_id, rating) VALUES (%s, %s, 6)", (alice, first))
    with pytest.raises(psycopg.errors.NotNullViolation):
        db.execute("INSERT INTO rating (user_id, movie_id, rating) VALUES (%s, %s, NULL)", (alice, first))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        db.execute("INSERT INTO rating (user_id, movie_id, rating) VALUES (%s, %s, 4)", (alice, -1))
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("INSERT INTO review (user_id, movie_id, content) VALUES (%s, %s, %s)", (alice, first, "\t\n"))
    db.execute("INSERT INTO rating (user_id, movie_id, rating) VALUES (%s, %s, 5)", (alice, first))
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute("INSERT INTO rating (user_id, movie_id, rating) VALUES (%s, %s, 4)", (alice, first))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        db.execute("DELETE FROM movie WHERE movie_id = %s", (first,))
    db.execute("DELETE FROM rating")
    review_id = db.execute(
        "INSERT INTO review (user_id, movie_id, content) VALUES (%s, %s, '实测') RETURNING review_id",
        (alice, first),
    ).fetchone()[0]
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute("INSERT INTO review (user_id, movie_id, content) VALUES (%s, %s, '重复')", (alice, first))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        db.execute("DELETE FROM movie WHERE movie_id = %s", (first,))
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("INSERT INTO review_like (user_id, review_id) VALUES (%s, %s)", (alice, review_id))
    db.execute("INSERT INTO review_like (user_id, review_id) VALUES (%s, %s)", (bob, review_id))
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute("INSERT INTO review_like (user_id, review_id) VALUES (%s, %s)", (bob, review_id))
    db.execute("INSERT INTO follow (follower_id, followed_id) VALUES (%s, %s)", (bob, alice))
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute("INSERT INTO follow (follower_id, followed_id) VALUES (%s, %s)", (bob, alice))
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("INSERT INTO follow (follower_id, followed_id) VALUES (%s, %s)", (alice, alice))
    db.execute("DELETE FROM app_user WHERE user_id = %s", (alice,))
    for query in ("SELECT * FROM review", "SELECT * FROM review_like", "SELECT * FROM follow"):
        assert db.execute(query).fetchall() == []
    db.execute("DELETE FROM movie WHERE movie_id = %s", (second,))
    assert db.execute("SELECT * FROM movie_tag WHERE movie_id = %s", (second,)).fetchall() == []
    assert db.execute("SELECT * FROM movie_director WHERE movie_id = %s", (second,)).fetchall() == []
    db.execute("INSERT INTO user_movie_status (user_id, movie_id, status) VALUES (%s, %s, 'watched')",
               (bob, first))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        db.execute("DELETE FROM movie WHERE movie_id = %s", (first,))
    db.execute("DELETE FROM user_movie_status WHERE user_id = %s AND movie_id = %s", (bob, first))
    list_id = db.execute("INSERT INTO movie_list (user_id, name) VALUES (%s, 'restrict test') RETURNING list_id",
                         (bob,)).fetchone()[0]
    db.execute("INSERT INTO list_item (list_id, movie_id) VALUES (%s, %s)", (list_id, first))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        db.execute("DELETE FROM movie WHERE movie_id = %s", (first,))
