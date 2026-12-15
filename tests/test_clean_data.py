from copy import deepcopy

import pytest

from scripts.clean_data import clean_records
from tests.conftest import TEST_CATALOG


def test_movielens_and_original_source_compatibility():
    movie = deepcopy(TEST_CATALOG[0])
    movie["douban_url"] = f"https://movielens.org/movies/{movie['douban_id']}"
    movie["directors"][0]["douban_person_id"] = "Q187364"
    cleaned = clean_records([movie, deepcopy(movie)])
    assert len(cleaned) == 1
    assert cleaned[0]["douban_id"] == movie["douban_id"]
    assert cleaned[0]["douban_url"] == movie["douban_url"]
    assert cleaned[0]["directors"][0]["douban_person_id"] == "Q187364"
    assert cleaned[0]["douban_score"] == "7.9"
    assert cleaned[0]["douban_rating_count"] == 37
    assert cleaned[0]["douban_sample_reviews"] == movie["douban_sample_reviews"]
    assert cleaned[0]["tags"] == ["剧情", "科幻"]
    original = clean_records(TEST_CATALOG)
    assert original[0]["douban_url"] == TEST_CATALOG[0]["douban_url"]
    assert original[0]["directors"][0]["douban_person_id"] == "999100001"


def test_invalid_source_rating_count_and_sample_reviews():
    invalid_fields = [
        ("douban_url", "https://movielens.org/movies/123"),
        ("douban_url", "https://movielens.org.evil.example/movies/999000001"),
        ("douban_url", "https://movie.douban.com/subject/123/"),
        ("douban_score", "-0.1"), ("douban_score", "10.1"), ("douban_score", "NaN"),
        ("douban_rating_count", -1), ("douban_rating_count", 1.5),
        ("douban_sample_reviews", []), ("douban_sample_reviews", {}),
        ("douban_sample_reviews", [{"author": "demo", "content": "   "}]),
        ("douban_sample_reviews", [{"author": "demo", "content": "text", "rating": 6}]),
    ]
    for field, value in invalid_fields:
        movie = deepcopy(TEST_CATALOG[0])
        movie[field] = value
        with pytest.raises(ValueError, match="record 1"):
            clean_records([movie])
