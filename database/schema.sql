-- 新豆瓣 PostgreSQL 数据库结构
-- 实现依据：docs/database_design.md
-- Scope: 电影、用户、评分、短评、观看状态、豆列及社区关系
-- 说明：请在空的目标 schema 中执行本脚本。

BEGIN;

-- =========================================================
-- 1. 基础实体表
-- =========================================================

CREATE TABLE movie (
    movie_id BIGINT GENERATED ALWAYS AS IDENTITY,
    title VARCHAR(255) NOT NULL,
    release_year SMALLINT NOT NULL,
    summary TEXT NOT NULL,
    douban_id VARCHAR(32) NOT NULL,
    douban_url TEXT,
    douban_score NUMERIC(3, 1) NOT NULL,
    douban_rating_count INTEGER,
    collected_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    douban_sample_reviews JSONB NOT NULL,

    CONSTRAINT pk_movie PRIMARY KEY (movie_id),
    CONSTRAINT uq_movie_douban_id UNIQUE (douban_id),
    CONSTRAINT ck_movie_title_nonblank CHECK (title ~ '[^[:space:]]'),
    CONSTRAINT ck_movie_release_year CHECK (release_year >= 1888),
    CONSTRAINT ck_movie_summary_nonblank CHECK (summary ~ '[^[:space:]]'),
    CONSTRAINT ck_movie_douban_id_nonblank CHECK (douban_id ~ '[^[:space:]]'),
    CONSTRAINT ck_movie_douban_score CHECK (douban_score BETWEEN 0.0 AND 10.0),
    CONSTRAINT ck_movie_douban_rating_count CHECK (
        douban_rating_count IS NULL OR douban_rating_count >= 0
    ),
    CONSTRAINT ck_movie_sample_reviews_nonempty_array CHECK (
        CASE
            WHEN jsonb_typeof(douban_sample_reviews) = 'array'
            THEN jsonb_array_length(douban_sample_reviews) > 0
            ELSE FALSE
        END
    )
);

CREATE TABLE director (
    director_id BIGINT GENERATED ALWAYS AS IDENTITY,
    name VARCHAR(100) NOT NULL,
    douban_person_id VARCHAR(32),

    CONSTRAINT pk_director PRIMARY KEY (director_id),
    CONSTRAINT uq_director_douban_person_id UNIQUE (douban_person_id),
    CONSTRAINT ck_director_name_nonblank CHECK (name ~ '[^[:space:]]')
);

CREATE TABLE tag (
    tag_id BIGINT GENERATED ALWAYS AS IDENTITY,
    tag_name VARCHAR(50) NOT NULL,

    CONSTRAINT pk_tag PRIMARY KEY (tag_id),
    CONSTRAINT uq_tag_tag_name UNIQUE (tag_name),
    CONSTRAINT ck_tag_name_nonblank CHECK (tag_name ~ '[^[:space:]]')
);

CREATE TABLE app_user (
    user_id BIGINT GENERATED ALWAYS AS IDENTITY,
    username VARCHAR(50) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    nickname VARCHAR(50) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_app_user PRIMARY KEY (user_id),
    CONSTRAINT uq_app_user_username UNIQUE (username),
    CONSTRAINT ck_app_user_username_nonblank CHECK (username ~ '[^[:space:]]'),
    CONSTRAINT ck_app_user_password_hash_nonblank CHECK (password_hash ~ '[^[:space:]]'),
    CONSTRAINT ck_app_user_nickname_nonblank CHECK (nickname ~ '[^[:space:]]')
);

-- =========================================================
-- 2. 电影基础关联表
-- 删除电影、导演或标签时，只级联删除纯关联记录。
-- =========================================================

CREATE TABLE movie_director (
    movie_id BIGINT NOT NULL,
    director_id BIGINT NOT NULL,

    CONSTRAINT pk_movie_director PRIMARY KEY (movie_id, director_id),
    CONSTRAINT fk_movie_director_movie FOREIGN KEY (movie_id)
        REFERENCES movie (movie_id) ON DELETE CASCADE,
    CONSTRAINT fk_movie_director_director FOREIGN KEY (director_id)
        REFERENCES director (director_id) ON DELETE CASCADE
);

CREATE TABLE movie_tag (
    movie_id BIGINT NOT NULL,
    tag_id BIGINT NOT NULL,

    CONSTRAINT pk_movie_tag PRIMARY KEY (movie_id, tag_id),
    CONSTRAINT fk_movie_tag_movie FOREIGN KEY (movie_id)
        REFERENCES movie (movie_id) ON DELETE CASCADE,
    CONSTRAINT fk_movie_tag_tag FOREIGN KEY (tag_id)
        REFERENCES tag (tag_id) ON DELETE CASCADE
);

-- =========================================================
-- 3. 用户业务表
-- =========================================================

CREATE TABLE rating (
    user_id BIGINT NOT NULL,
    movie_id BIGINT NOT NULL,
    rating SMALLINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_rating PRIMARY KEY (user_id, movie_id),
    CONSTRAINT fk_rating_user FOREIGN KEY (user_id)
        REFERENCES app_user (user_id) ON DELETE CASCADE,
    CONSTRAINT fk_rating_movie FOREIGN KEY (movie_id)
        REFERENCES movie (movie_id) ON DELETE RESTRICT,
    CONSTRAINT ck_rating_value CHECK (rating BETWEEN 1 AND 5)
);

CREATE TABLE review (
    review_id BIGINT GENERATED ALWAYS AS IDENTITY,
    user_id BIGINT NOT NULL,
    movie_id BIGINT NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_review PRIMARY KEY (review_id),
    CONSTRAINT fk_review_user FOREIGN KEY (user_id)
        REFERENCES app_user (user_id) ON DELETE CASCADE,
    CONSTRAINT fk_review_movie FOREIGN KEY (movie_id)
        REFERENCES movie (movie_id) ON DELETE RESTRICT,
    CONSTRAINT uq_review_user_movie UNIQUE (user_id, movie_id),
    CONSTRAINT ck_review_content_nonblank CHECK (content ~ '[^[:space:]]')
);

CREATE TABLE user_movie_status (
    user_id BIGINT NOT NULL,
    movie_id BIGINT NOT NULL,
    status VARCHAR(20) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_user_movie_status PRIMARY KEY (user_id, movie_id),
    CONSTRAINT fk_user_movie_status_user FOREIGN KEY (user_id)
        REFERENCES app_user (user_id) ON DELETE CASCADE,
    CONSTRAINT fk_user_movie_status_movie FOREIGN KEY (movie_id)
        REFERENCES movie (movie_id) ON DELETE RESTRICT,
    CONSTRAINT ck_user_movie_status_value CHECK (
        status IN ('want_to_watch', 'watching', 'watched')
    )
);

CREATE TABLE movie_list (
    list_id BIGINT GENERATED ALWAYS AS IDENTITY,
    user_id BIGINT NOT NULL,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_movie_list PRIMARY KEY (list_id),
    CONSTRAINT fk_movie_list_user FOREIGN KEY (user_id)
        REFERENCES app_user (user_id) ON DELETE CASCADE,
    CONSTRAINT ck_movie_list_name_nonblank CHECK (name ~ '[^[:space:]]')
);

-- 豆列不保存 position；默认按 added_at 排序。
CREATE TABLE list_item (
    list_id BIGINT NOT NULL,
    movie_id BIGINT NOT NULL,
    recommendation TEXT,
    added_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_list_item PRIMARY KEY (list_id, movie_id),
    CONSTRAINT fk_list_item_list FOREIGN KEY (list_id)
        REFERENCES movie_list (list_id) ON DELETE CASCADE,
    CONSTRAINT fk_list_item_movie FOREIGN KEY (movie_id)
        REFERENCES movie (movie_id) ON DELETE RESTRICT,
    CONSTRAINT ck_list_item_recommendation_nonblank CHECK (
        recommendation IS NULL OR recommendation ~ '[^[:space:]]'
    )
);

-- =========================================================
-- 4. 社区互动关联表
-- =========================================================

CREATE TABLE review_like (
    user_id BIGINT NOT NULL,
    review_id BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_review_like PRIMARY KEY (user_id, review_id),
    CONSTRAINT fk_review_like_user FOREIGN KEY (user_id)
        REFERENCES app_user (user_id) ON DELETE CASCADE,
    CONSTRAINT fk_review_like_review FOREIGN KEY (review_id)
        REFERENCES review (review_id) ON DELETE CASCADE
);

CREATE TABLE follow (
    follower_id BIGINT NOT NULL,
    followed_id BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_follow PRIMARY KEY (follower_id, followed_id),
    CONSTRAINT fk_follow_follower FOREIGN KEY (follower_id)
        REFERENCES app_user (user_id) ON DELETE CASCADE,
    CONSTRAINT fk_follow_followed FOREIGN KEY (followed_id)
        REFERENCES app_user (user_id) ON DELETE CASCADE,
    CONSTRAINT ck_follow_no_self CHECK (follower_id <> followed_id)
);

-- =========================================================
-- 5. 更新时间维护
-- rating、review、user_movie_status 更新时自动刷新 updated_at。
-- =========================================================

CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_rating_set_updated_at
BEFORE UPDATE ON rating
FOR EACH ROW
EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_review_set_updated_at
BEFORE UPDATE ON review
FOR EACH ROW
EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_user_movie_status_set_updated_at
BEFORE UPDATE ON user_movie_status
FOR EACH ROW
EXECUTE FUNCTION set_updated_at();

-- =========================================================
-- 6. 禁止用户给自己的短评点赞
-- 该规则涉及 review 与 review_like 两张表，使用触发器实现。
-- =========================================================

CREATE OR REPLACE FUNCTION prevent_self_review_like()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    review_author_id BIGINT;
BEGIN
    SELECT user_id
      INTO review_author_id
      FROM review
     WHERE review_id = NEW.review_id;

    IF review_author_id = NEW.user_id THEN
        RAISE EXCEPTION 'A user cannot like their own review.'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_review_like_no_self';
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_review_like_prevent_self_like
BEFORE INSERT OR UPDATE OF user_id, review_id ON review_like
FOR EACH ROW
EXECUTE FUNCTION prevent_self_review_like();

-- =========================================================
-- 7. 评分统计视图
-- 不在 movie 中冗余保存平台平均分、评分人数和星级分布。
-- 无评分电影仍会出现在视图中：average_rating 为 NULL，人数为 0。
-- =========================================================

CREATE OR REPLACE VIEW movie_rating_stats AS
SELECT
    m.movie_id,
    ROUND(AVG(r.rating)::NUMERIC, 2) AS average_rating,
    COUNT(r.rating)::BIGINT AS rating_count,
    (COUNT(r.rating) FILTER (WHERE r.rating = 1))::BIGINT AS one_star_count,
    (COUNT(r.rating) FILTER (WHERE r.rating = 2))::BIGINT AS two_star_count,
    (COUNT(r.rating) FILTER (WHERE r.rating = 3))::BIGINT AS three_star_count,
    (COUNT(r.rating) FILTER (WHERE r.rating = 4))::BIGINT AS four_star_count,
    (COUNT(r.rating) FILTER (WHERE r.rating = 5))::BIGINT AS five_star_count
FROM movie AS m
LEFT JOIN rating AS r
       ON r.movie_id = m.movie_id
GROUP BY m.movie_id;

COMMIT;
