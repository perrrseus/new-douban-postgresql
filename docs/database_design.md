# 新豆瓣数据库设计文档

10245501455 毛浩然

# 第一章 业务实体与需求分析

## 1.1 项目与数据范围

本项目开发一个简化版电影评分与兴趣社区系统。数据库以电影为核心，管理电影信息、用户信息，以及用户围绕电影产生的评分、短评、观看状态和社区关系，主要围绕电影展开。
数据分为两类：

1.  **外部初始数据：**
    从豆瓣采集的电影基本信息、导演、标签、初始评分和示例短评。
2.  **平台业务数据：**
    本系统用户、平台评分、平台短评、观看状态、豆列、点赞和关注记录。

外部数据与平台数据保持区分：豆瓣评分不参与平台评分统计；豆瓣示例短评仅作为电影附属数据，不关联本平台用户，也不参与点赞和动态。

## 1.2 数据内容

| 数据对象     | 主要属性或内容                                                            | 说明                           |
|--------------|---------------------------------------------------------------------------|--------------------------------|
| 电影         | 名称、上映年份、简介、豆瓣 ID、豆瓣链接、豆瓣初始评分、评分人数、采集时间 | 核心对象                       |
| 导演         | 导演 ID、姓名、豆瓣人物 ID                                                | 独立实体                       |
| 标签         | 标签 ID、标签名称                                                         | 一部电影可有多个标签           |
| 用户         | 用户名、密码哈希、昵称、注册时间                                          | 平台用户                       |
| 平台评分     | 用户、电影、评分值、创建及修改时间                                        | 同一用户对同一电影只能评分一次 |
| 平台短评     | 用户、电影、内容、发表及修改时间                                          | 独立于评分，可被点赞           |
| 观看状态     | 用户、电影、当前状态、更新时间                                            | 想看、在看、看过               |
| 豆列         | 创建用户、名称、简介、创建时间                                            | 用户自定义电影集合             |
| 豆列收录     | 豆列、电影、推荐语、添加时间                                        | 表示电影在豆列中的关联信息     |
| 短评点赞     | 用户、短评、点赞时间                                                      | 同一用户对同一短评只能点赞一次 |
| 用户关注     | 关注者、被关注者、关注时间                                                | 用户对用户的递归关系           |
| 豆瓣示例短评 | 所属电影、作者显示名、内容、外部评分及时间（如有）                        | 仅作为电影附属数据             |

## 1.3 实体识别

根据上述数据范围，识别出以下实体和关联实体：

| 类别     | 实体                | 用途                         |
|----------|---------------------|------------------------------|
| 基础实体 | Movie               | 电影信息及外部初始评分       |
| 基础实体 | Director            | 导演信息                     |
| 基础实体 | Tag                 | 标签信息                     |
| 基础实体 | User                | 平台用户信息                 |
| 业务实体 | Rating              | 用户对电影的评分             |
| 业务实体 | Review              | 平台用户短评                 |
| 业务实体 | UserMovieStatus     | 用户对电影的当前观看状态     |
| 业务实体 | MovieList           | 用户创建的豆列               |
| 关联实体 | MovieDirector       | 电影与导演的关联             |
| 关联实体 | MovieTag            | 电影与标签的关联             |
| 关联实体 | ListItem            | 豆列与电影的关联及推荐信息   |
| 关联实体 | ReviewLike          | 用户与平台短评的点赞关系     |
| 关联实体 | Follow              | 用户之间的关注关系           |


豆瓣示例短评作为 Movie 的多值附属属性，不作为独立的平台业务实体；它不关联本平台用户，也不参与点赞或动态。

## 1.4 核心实体属性

以下为概念设计阶段的属性，不代表最终 PostgreSQL 字段类型。

| 实体                | 标识属性                  | 其他主要属性                                                                                         |
|---------------------|---------------------------|------------------------------------------------------------------------------------------------------|
| Movie               | movie_id                  | title、release_year、summary、douban_id、douban_url、douban_score、douban_rating_count、collected_at、douban_sample_reviews |
| Director            | director_id               | name、douban_person_id                                                                               |
| Tag                 | tag_id                    | tag_name                                                                                             |
| User                | user_id                   | username、password_hash、nickname、created_at                                                        |
| Rating              | user_id + movie_id        | rating、created_at、updated_at                                                                       |
| Review              | review_id                 | user_id、movie_id、content、created_at、updated_at                                                   |
| UserMovieStatus     | user_id + movie_id        | status、updated_at                                                                                   |
| MovieList           | list_id                   | user_id、name、description、created_at                                                               |
| MovieDirector       | movie_id + director_id    | 无额外属性                                                                                           |
| MovieTag            | movie_id + tag_id         | 无额外属性                                                                                           |
| ListItem            | list_id + movie_id        | recommendation、added_at                                                                   |
| ReviewLike          | user_id + review_id       | created_at                                                                                           |
| Follow              | follower_id + followed_id | created_at                                                                                           |

**主要设计说明：**

1. **实体标识与主键设计：** Movie、Director、Tag 和 User 等基础实体采用系统内部标识，豆瓣 ID 作为外部来源标识。Rating 和 UserMovieStatus 使用 `(user_id, movie_id)` 复合主键，分别保证评分和当前观看状态的唯一性；Review 使用独立的 `review_id`，便于短评被点赞时进行准确引用。

2. **多对多关系设计：** MovieDirector、MovieTag、ListItem、ReviewLike 和 Follow 均通过关联双方的标识构成复合主键，既明确实体间的关联关系，也避免重复关联记录。

3. **派生数据处理：** 平台平均分、评分人数、星级分布、短评点赞数、豆列数量及用户动态均由现有业务记录查询或聚合得到，不单独存储，以减少数据冗余并保证统计一致性。

---

# 第二章 完整 ER 图

## 2.1 图示说明

ER 图采用 Crow’s Foot 表示法。`||` 表示恰好一个，`o{` 表示零个或多个，`|{` 表示一个或多个。图中展示各实体的主要属性及实体间联系，并标记主键（PK）、外键（FK）和唯一属性（UK）。豆瓣示例短评作为 Movie 的多值附属属性，采用 JSONB 数组存储，不单独建立关系表。图中数据类型仅用于概念层面的属性说明，具体 PostgreSQL 类型以第三章的表结构设计为准。

## 2.2 ER 图

```mermaid
erDiagram
    MOVIE {
        int movie_id PK
        string title
        int release_year
        text summary
        string douban_id UK
        string douban_url
        decimal douban_score
        int douban_rating_count
        datetime collected_at
        text douban_sample_reviews
    }

    DIRECTOR {
        int director_id PK
        string name
        string douban_person_id UK
    }

    TAG {
        int tag_id PK
        string tag_name UK
    }

    USER {
        int user_id PK
        string username UK
        string password_hash
        string nickname
        datetime created_at
    }

    MOVIE_DIRECTOR {
        int movie_id PK, FK
        int director_id PK, FK
    }

    MOVIE_TAG {
        int movie_id PK, FK
        int tag_id PK, FK
    }

    RATING {
        int user_id PK, FK
        int movie_id PK, FK
        int rating
        datetime created_at
        datetime updated_at
    }

    REVIEW {
        int review_id PK
        int user_id FK
        int movie_id FK
        text content
        datetime created_at
        datetime updated_at
    }

    USER_MOVIE_STATUS {
        int user_id PK, FK
        int movie_id PK, FK
        string status
        datetime updated_at
    }

    MOVIE_LIST {
        int list_id PK
        int user_id FK
        string name
        text description
        datetime created_at
    }

    LIST_ITEM {
        int list_id PK, FK
        int movie_id PK, FK
        text recommendation
        datetime added_at
    }

    REVIEW_LIKE {
        int user_id PK, FK
        int review_id PK, FK
        datetime created_at
    }

    FOLLOW {
        int follower_id PK, FK
        int followed_id PK, FK
        datetime created_at
    }


    MOVIE ||--o{ MOVIE_DIRECTOR : has
    DIRECTOR ||--o{ MOVIE_DIRECTOR : directs

    MOVIE ||--o{ MOVIE_TAG : has
    TAG ||--o{ MOVIE_TAG : labels

    USER ||--o{ RATING : gives
    MOVIE ||--o{ RATING : receives

    USER ||--o{ REVIEW : writes
    MOVIE ||--o{ REVIEW : receives

    USER ||--o{ USER_MOVIE_STATUS : marks
    MOVIE ||--o{ USER_MOVIE_STATUS : is_marked

    USER ||--o{ MOVIE_LIST : creates
    MOVIE_LIST ||--o{ LIST_ITEM : contains
    MOVIE ||--o{ LIST_ITEM : included_in

    USER ||--o{ REVIEW_LIKE : likes
    REVIEW ||--o{ REVIEW_LIKE : receives

    USER ||--o{ FOLLOW : initiates
    USER ||--o{ FOLLOW : receives

```

## 2.3 关系与基数说明

| 关系                      | 基数 | 说明                                           |
|---------------------------|------|------------------------------------------------|
| Movie—Director            | M:N  | 一部电影可有多位导演，一位导演可执导多部电影   |
| Movie—Tag                 | M:N  | 一部电影可有多个标签，一个标签可对应多部电影   |
| User—Rating               | 1:N  | 一个用户可产生多条评分                         |
| Movie—Rating              | 1:N  | 一部电影可获得多条评分                         |
| User—Review               | 1:N  | 一个用户可发表多条短评                         |
| Movie—Review              | 1:N  | 一部电影可有多条平台短评                       |
| User—Movie（状态）        | M:N  | 用户可标记多部电影，每部电影也可被多个用户标记 |
| User—MovieList            | 1:N  | 一个用户可创建多个豆列，每个豆列只有一个创建者 |
| MovieList—Movie           | M:N  | 豆列可收录多部电影，电影也可进入多个豆列       |
| User—Review（点赞）       | M:N  | 用户可点赞多条短评，一条短评可获得多个用户点赞 |
| User—User（关注）         | M:N  | 用户之间的递归多对多关系                       |

## 2.4 关键约束与参与说明

1. **关联完整性：** 每条评分、短评、观看状态、豆列、豆列收录、点赞及关注记录都必须关联相应的主体实体，通过主键和外键保证数据之间的引用完整性。

2. **唯一性与业务约束：** 同一用户对同一电影只能有一条评分、一条短评和一条当前观看状态；同一豆列不能重复收录电影，同一用户不能重复点赞或关注同一对象。关注者不能是自己，用户也不能给自己的短评点赞。

3. **参与约束：** 用户可以没有评分、短评、观看状态、豆列、点赞或关注记录，电影也可以暂时没有平台评分、短评或豆列收录。因此，这些关系均允许主体实体不参与相关业务活动。

4. **初始数据要求：** 每部电影至少关联一位导演和一个标签，正式导入时需要进行完整性检查。豆瓣示例短评采用 JSONB 数组作为 Movie 的附属属性保存，不关联平台用户及社区互动记录。

上述规则主要通过主键、外键、唯一约束和检查约束实现；涉及跨表判断的业务规则，则通过触发器或数据导入校验保证。

---

# 第三章 详细表结构说明

本章将概念 ER 图转换为 PostgreSQL 关系表。数据库共设计 13 张表，另建立评分统计视图及必要的触发器。

## 3.1 设计约定

1. **主键与外键：** 具有独立标识的实体采用 `BIGINT GENERATED ALWAYS AS IDENTITY` 生成主键，关联表采用复合主键。所有外键统一使用 `BIGINT`，与被引用主键的数据类型保持一致。

2. **数据类型：** 时间字段统一采用 `TIMESTAMPTZ`；名称等有限长度的文本采用 `VARCHAR(n)`，简介、短评等长文本采用 `TEXT`。平台评分采用 `SMALLINT`，豆瓣初始评分采用 `NUMERIC(3,1)`，豆瓣示例短评采用 `JSONB` 数组，作为电影的附属数据保存。

3. **约束与索引：** 通过主键、外键、非空约束、唯一约束及检查约束保证数据完整性与合法性。PostgreSQL 自动为主键和唯一约束建立索引，针对具体查询场景的辅助索引将在第四章说明。

**约束缩写：** PK（主键）、FK（外键）、UQ（唯一约束）、NN（非空约束）、CK（检查约束）、IDENTITY（自动生成标识）。

## 3.2 基础实体表

### 3.2.1 movie（电影表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| movie_id | BIGINT IDENTITY | PK | 是 | 自动生成 | 系统内部电影标识 |
| title | VARCHAR(255) | — | 是 | 非空白检查 | 电影名称 |
| release_year | SMALLINT | — | 是 | 不早于 1888 年 | 上映年份 |
| summary | TEXT | — | 是 | 非空白检查 | 电影简介 |
| douban_id | VARCHAR(32) | — | 是 | UNIQUE、非空白检查 | 豆瓣电影 ID |
| douban_url | TEXT | — | 否 | — | 豆瓣作品链接 |
| douban_score | NUMERIC(3,1) | — | 是 | 0—10 范围检查 | 豆瓣初始平均评分 |
| douban_rating_count | INTEGER | — | 否 | 大于等于 0 | 豆瓣评分人数 |
| collected_at | TIMESTAMPTZ | — | 是 | 默认当前时间 | 数据采集时间 |
| douban_sample_reviews | JSONB | — | 是 | 必须为非空数组 | 豆瓣示例短评 |

豆瓣初始评分与本平台评分分开保存。`douban_sample_reviews` 保存 JSONB 数组，每个元素表示一条外部示例短评；数组结构及元素内容由数据清洗、导入程序校验。该字段不参与平台短评、点赞和动态业务。

### 3.2.2 director（导演表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| director_id | BIGINT IDENTITY | PK | 是 | 自动生成 | 导演内部标识 |
| name | VARCHAR(100) | — | 是 | 非空白检查 | 导演姓名 |
| douban_person_id | VARCHAR(32) | — | 否 | UNIQUE | 豆瓣人物 ID |

导演姓名不设置唯一约束，以允许同名导演；外部人物 ID 若存在则保持唯一。

### 3.2.3 tag（标签表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| tag_id | BIGINT IDENTITY | PK | 是 | 自动生成 | 标签内部标识 |
| tag_name | VARCHAR(50) | — | 是 | UNIQUE、非空白检查 | 标签名称 |

### 3.2.4 app_user（用户表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| user_id | BIGINT IDENTITY | PK | 是 | 自动生成 | 用户内部标识 |
| username | VARCHAR(50) | — | 是 | UNIQUE、非空白检查 | 登录用户名 |
| password_hash | VARCHAR(255) | — | 是 | 非空白检查 | 密码哈希值 |
| nickname | VARCHAR(50) | — | 是 | 非空白检查 | 用户昵称 |
| created_at | TIMESTAMPTZ | — | 是 | 默认当前时间 | 注册时间 |

用户名唯一性按 PostgreSQL 默认规则比较，即区分大小写；密码字段仅保存哈希结果，不保存明文密码。

## 3.3 用户业务表

### 3.3.1 rating（评分表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| user_id | BIGINT | PK、FK | 是 | 引用 app_user | 评分用户 |
| movie_id | BIGINT | PK、FK | 是 | 引用 movie | 被评分电影 |
| rating | SMALLINT | — | 是 | 1—5 范围检查 | 整数评分 |
| created_at | TIMESTAMPTZ | — | 是 | 默认当前时间 | 首次评分时间 |
| updated_at | TIMESTAMPTZ | — | 是 | 默认当前时间、触发器维护 | 最近修改时间 |

主键为 `(user_id, movie_id)`，保证同一用户对同一电影只能存在一条评分。用户与电影的外键删除策略分别为 CASCADE 和 RESTRICT。

### 3.3.2 review（平台短评表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| review_id | BIGINT IDENTITY | PK | 是 | 自动生成 | 短评内部标识 |
| user_id | BIGINT | FK | 是 | 引用 app_user | 发表用户 |
| movie_id | BIGINT | FK | 是 | 引用 movie | 对应电影 |
| content | TEXT | — | 是 | 非空白检查 | 短评内容 |
| created_at | TIMESTAMPTZ | — | 是 | 默认当前时间 | 发表时间 |
| updated_at | TIMESTAMPTZ | — | 是 | 默认当前时间、触发器维护 | 最近修改时间 |

`review_id` 独立标识短评，供点赞表引用；同时设置 `UNIQUE(user_id, movie_id)`，限制同一用户对同一电影最多发表一条短评。短评与评分是独立业务记录，不要求发表短评前必须先评分。

### 3.3.3 user_movie_status（观看状态表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| user_id | BIGINT | PK、FK | 是 | 引用 app_user | 用户标识 |
| movie_id | BIGINT | PK、FK | 是 | 引用 movie | 电影标识 |
| status | VARCHAR(20) | — | 是 | 仅允许 want_to_watch、watching、watched | 当前观看状态 |
| updated_at | TIMESTAMPTZ | — | 是 | 默认当前时间、触发器维护 | 最近修改时间 |

主键 `(user_id, movie_id)` 保证每位用户对每部电影只保留一个当前状态，不记录完整状态变更历史。

### 3.3.4 movie_list（豆列表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| list_id | BIGINT IDENTITY | PK | 是 | 自动生成 | 豆列标识 |
| user_id | BIGINT | FK | 是 | 引用 app_user | 创建者 |
| name | VARCHAR(100) | — | 是 | 非空白检查 | 豆列名称 |
| description | TEXT | — | 否 | — | 豆列简介 |
| created_at | TIMESTAMPTZ | — | 是 | 默认当前时间 | 创建时间 |

同一用户的豆列名称暂不要求唯一。

## 3.4 关联表

### 3.4.1 movie_director（电影—导演关联表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| movie_id | BIGINT | PK、FK | 是 | 引用 movie，删除电影时级联删除 | 电影标识 |
| director_id | BIGINT | PK、FK | 是 | 引用 director，删除导演时级联删除 | 导演标识 |

复合主键 `(movie_id, director_id)` 防止同一电影重复关联同一导演。

### 3.4.2 movie_tag（电影—标签关联表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| movie_id | BIGINT | PK、FK | 是 | 引用 movie，删除电影时级联删除 | 电影标识 |
| tag_id | BIGINT | PK、FK | 是 | 引用 tag，删除标签时级联删除 | 标签标识 |

复合主键 `(movie_id, tag_id)` 防止同一电影重复关联同一标签。

### 3.4.3 list_item（豆列收录表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| list_id | BIGINT | PK、FK | 是 | 引用 movie_list，删除豆列时级联删除 | 豆列标识 |
| movie_id | BIGINT | PK、FK | 是 | 引用 movie，删除电影时限制 | 电影标识 |
| recommendation | TEXT | — | 否 | 若填写则不得为空白 | 推荐语 |
| added_at | TIMESTAMPTZ | — | 是 | 默认当前时间 | 加入豆列时间 |

复合主键 `(list_id, movie_id)` 防止同一豆列重复收录同一部电影。当前不保存 `position`，展示时按 `added_at` 排序；时间相同时可用 `movie_id` 作为稳定的次级排序字段。

### 3.4.4 review_like（短评点赞表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| user_id | BIGINT | PK、FK | 是 | 引用 app_user | 点赞用户 |
| review_id | BIGINT | PK、FK | 是 | 引用 review | 被点赞短评 |
| created_at | TIMESTAMPTZ | — | 是 | 默认当前时间 | 点赞时间 |

复合主键 `(user_id, review_id)` 保证同一用户对同一条短评只能点赞一次。禁止给自己的短评点赞通过触发器实现，因为该规则需要比较 review 与 review_like 两张表中的数据。

### 3.4.5 follow（用户关注表）

| 字段名 | PostgreSQL 类型 | 主/外键 | 必填 | 约束 | 字段含义 |
|---|---|---|---|---|---|
| follower_id | BIGINT | PK、FK | 是 | 引用 app_user | 发起关注的用户 |
| followed_id | BIGINT | PK、FK | 是 | 引用 app_user | 被关注的用户 |
| created_at | TIMESTAMPTZ | — | 是 | 默认当前时间 | 关注时间 |

复合主键 `(follower_id, followed_id)` 防止重复关注；CHECK 约束 `follower_id <> followed_id` 禁止关注自己。两个外键均在用户删除时级联清理关注关系。

## 3.5 外键删除策略

本设计采用混合删除策略，区分纯关联数据与具有用户业务价值的数据。

| 被删除的主体 | 关联记录 | 删除策略 | 设计理由 |
|---|---|---|---|
| movie | movie_director、movie_tag | CASCADE | 纯关联记录不应独立存在 |
| director、tag | 对应关联记录 | CASCADE | 删除基础实体时清理关联 |
| movie | rating、review、user_movie_status、list_item | RESTRICT | 防止误删用户产生的业务数据 |
| app_user | 个人评分、短评、状态、豆列、点赞、关注 | CASCADE | 删除用户时清理其个人数据及关系 |
| movie_list | list_item | CASCADE | 豆列删除后收录记录失去意义 |
| review | review_like | CASCADE | 短评删除后点赞记录失去意义 |

电影删除策略尤其需要注意：若电影已经存在评分、平台短评、观看状态或豆列收录记录，数据库会拒绝直接删除；若只有导演、标签等纯关联记录，则可以随电影删除自动清理。

## 3.6 触发器与派生视图

### 3.6.1 更新时间触发器

`rating`、`review` 和 `user_movie_status` 均包含 `updated_at`。通过统一的 `set_updated_at()` 触发器函数，在记录更新时自动设置为当前时间，避免依赖每个业务接口手动维护。

### 3.6.2 禁止短评作者给自己点赞

`review_like` 的复合主键只能防止重复点赞，不能直接表达“点赞者不能是短评作者”。因此增加 `prevent_self_review_like()` 触发器，在插入或修改点赞记录时查询短评作者并进行比较。

### 3.6.3 作品评分统计视图

建立 `movie_rating_stats` 视图，实时聚合 `rating` 表，提供：

| 统计字段 | 含义 |
|---|---|
| average_rating | 平台平均分，保留两位小数 |
| rating_count | 平台评分总人数（每用户每电影仅一条） |
| one_star_count | 1 星人数 |
| two_star_count | 2 星人数 |
| three_star_count | 3 星人数 |
| four_star_count | 4 星人数 |
| five_star_count | 5 星人数 |

视图使用 `movie LEFT JOIN rating`，因此尚无评分的电影仍会出现在结果中，其平均分为 NULL、评分人数和各星级人数为 0。采用实时聚合而不是在 `movie` 中冗余保存统计字段，可以避免评分新增、修改和删除时同步维护多个统计值。该方案实现简单且能保证统计结果与评分明细一致，适合本项目的数据规模。

### 3.6.4 初始数据的跨表完整性检查

每部初始电影都应至少关联一位导演和一个标签。普通外键只能保证关联记录引用的电影、导演和标签真实存在，不能单独保证每部电影至少拥有一条关联记录。因此，这两项最低参与要求在示例数据导入后进行完整性校验；不为此引入额外触发器，以保持表结构简洁。同时，`douban_sample_reviews` 的数据库约束负责保证其为非空 JSONB 数组；数组中每条短评对象的字段结构由数据清洗和导入程序检查。

### 3.7 本章设计取舍汇总

1. **评分与短评独立建模：** 两者作为独立的用户行为分别存储，允许独立管理；同时通过 `UNIQUE(user_id, movie_id)` 限制每位用户对同一电影最多发表一条短评。

2. **外部数据与平台数据分离：** 豆瓣初始评分作为电影属性保存，示例短评采用 JSONB 数组存储，不参与平台社区业务，避免增加不必要的关联表。

3. **采用混合外键删除策略：** 纯关联记录采用 `CASCADE` 自动清理，评分、短评等用户业务数据采用 `RESTRICT`，防止误删造成数据丢失。

4. **评分统计采用实时聚合：** 通过视图计算平台平均分、评分人数及星级分布，不额外冗余存储统计数据，保证统计结果与评分记录一致。

---

# 第四章 设计思路与索引说明

## 4.1 为什么采用这样的表结构

数据库按照实体属性、业务行为和实体间联系进行拆分。电影、导演、标签和用户分别建立基础表；评分、短评、观看状态和豆列作为独立业务表；多对多关系通过关联表实现。

这样设计主要有三个原因：

1. **减少数据冗余：** 将电影、导演和标签等独立实体分开存储，避免在电影记录中重复保存导演和标签信息。
2. **明确业务边界：** 评分与短评分别建表，允许两种行为独立发生和修改；用户观看状态、豆列等也具有各自独立的业务属性。
3. **满足关系规范化要求：** 多对多关系通过关联表拆分，避免在单个字段中存储多个实体标识，保证数据结构清晰和易于维护。

## 4.2 表与表之间的关系如何设计

数据库主要包含一对多和多对多两类关系。

1. **一对多关系：** User 与 Rating、Review、MovieList 等表均为一对多关系，一个用户可以产生多条业务记录，每条记录只属于一个用户。Movie 与 Rating、Review 之间也为一对多关系，一部电影可以拥有多条评分和短评。

2. **多对多关系：** 电影与导演通过 MovieDirector 建立关联，电影与标签通过 MovieTag 建立关联，豆列与电影通过 ListItem 建立关联。此外，用户与电影通过 UserMovieStatus 建立观看状态关系，用户与短评通过 ReviewLike 建立点赞关系，用户之间通过 Follow 建立关注关系。

多对多关系均通过关联表实现，并使用关联双方的标识构成复合主键，既保证关联记录唯一，也避免重复建立关系。

## 4.3 使用了哪些约束和索引

### 4.3.1 数据完整性约束

数据库通过以下约束保证数据的正确性：

1. **主键约束（PRIMARY KEY）：** 保证每条记录具有唯一标识。评分、观看状态及关联表采用复合主键，防止重复记录。
2. **外键约束（FOREIGN KEY）：** 保证关联记录引用的用户、电影、短评等主体真实存在，维护表间引用完整性。
3. **唯一约束（UNIQUE）：** 限制用户名、豆瓣电影 ID、标签名称等不重复，并保证同一用户对同一电影只能评分和发表短评各一次。
4. **非空约束（NOT NULL）：** 保证电影名称、用户标识、评分值等必要字段不缺失。
5. **检查约束（CHECK）：** 限制评分为 1—5 的整数、观看状态为规定值，并禁止用户关注自己。
6. **触发器（TRIGGER）：** 自动维护部分记录的更新时间，并通过跨表检查禁止用户给自己的短评点赞。

### 4.3.2 索引设计

PostgreSQL 会自动为主键和唯一约束建立索引。外键本身不会自动在引用表一侧建立索引，因此还需要根据实际查询需求补充辅助索引。

| 索引对象 | 索引类型 | 主要用途 |
|---|---|---|
| movie.title | GIN（pg_trgm） | 支持电影名称模糊搜索 |
| movie.release_year | B-tree | 按上映年份筛选电影 |
| movie_tag(tag_id, movie_id) | B-tree | 根据标签反向查找电影 |
| movie_director(director_id, movie_id) | B-tree | 根据导演查找执导作品 |
| rating(movie_id) | B-tree | 按电影查询评分及计算统计结果 |
| review(movie_id, created_at) | B-tree | 查询电影短评并按时间排序 |
| user_movie_status(movie_id) | B-tree | 根据电影查询用户观看状态 |
| movie_list(user_id, created_at) | B-tree | 查询用户创建的豆列 |
| list_item(movie_id, list_id) | B-tree | 查询收录某部电影的豆列 |
| review_like(review_id) | B-tree | 查询短评点赞记录及点赞数量 |
| follow(followed_id, created_at) | B-tree | 查询用户粉丝及关注关系 |

其中，电影名称使用 GIN 三元组索引，需要启用 PostgreSQL 的 `pg_trgm` 扩展，以支持包含关键词的模糊匹配。其余索引主要采用 B-tree，适合等值查询、范围查询和排序。索引设计主要依据常见查询方向，避免对所有字段盲目建立索引，以减少额外的存储和数据更新开销。

## 4.4 作品平均分与评分人数如何统计

本系统采用实时聚合方式统计平台评分，不在 Movie 表中冗余保存平均分和评分人数，而是通过 `movie_rating_stats` 视图关联 Movie 和 Rating 表计算。

主要统计指标包括：

1. **平均分：** 使用 `AVG(rating)` 计算，并保留两位小数。
2. **评分人数：** 使用 `COUNT(rating)` 统计评分记录数量。由于 `(user_id, movie_id)` 是复合主键，因此每条记录代表一位用户的有效评分。
3. **星级分布：** 使用条件聚合分别统计 1—5 星的评分人数。

核心查询如下：

```sql
SELECT
    m.movie_id,
    ROUND(AVG(r.rating)::NUMERIC, 2) AS average_rating,
    COUNT(r.rating) AS rating_count
FROM movie AS m
LEFT JOIN rating AS r
    ON m.movie_id = r.movie_id
GROUP BY m.movie_id;
````

采用视图而非冗余字段的原因是：用户新增、修改或删除评分后，视图在下一次查询时会自动反映最新数据，无须额外维护统计字段，能够保证统计结果与评分记录一致。对于尚无评分的电影，视图仍保留电影记录，其平均分为 NULL，评分人数为 0。

## 4.5 为什么采用混合外键删除策略

数据库根据关联数据的业务性质采用不同的删除策略：

1. **CASCADE：** 电影与导演、标签之间的纯关联记录，以及豆列与收录记录、短评与点赞记录，在主体删除时自动清理，避免产生无效关联。
2. **RESTRICT：** 电影存在用户评分、短评、观看状态或豆列收录时，禁止直接删除电影，防止误删用户产生的业务数据。

这种设计在保证关联数据完整性的同时，也兼顾了用户数据的保护。