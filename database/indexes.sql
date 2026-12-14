BEGIN;

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX idx_movie_title_trgm ON movie USING gin (title gin_trgm_ops);
CREATE INDEX idx_movie_release_year ON movie (release_year);
CREATE INDEX idx_movie_tag_tag_movie ON movie_tag (tag_id, movie_id);
CREATE INDEX idx_movie_director_director_movie ON movie_director (director_id, movie_id);
CREATE INDEX idx_rating_movie ON rating (movie_id);
CREATE INDEX idx_review_movie_created ON review (movie_id, created_at);
CREATE INDEX idx_user_movie_status_movie ON user_movie_status (movie_id);
CREATE INDEX idx_movie_list_user_created ON movie_list (user_id, created_at);
CREATE INDEX idx_list_item_movie_list ON list_item (movie_id, list_id);
CREATE INDEX idx_review_like_review ON review_like (review_id);
CREATE INDEX idx_follow_followed_created ON follow (followed_id, created_at);

COMMIT;
