# 测试报告

2026 年 12 月 14 日在 Windows 上执行，使用 Python 3.13.2、PostgreSQL 14.24、pytest 9.1.1 和 Chrome 158。验证库位于项目专用 PostgreSQL 实例，测试使用 `new_douban_test` 下的临时 schema。初始的开发库与测试库分开。

## 运行方式和汇总

```text
python -m pytest -vv -m "not browser"
11 passed in 16.60s

python -m pytest -vv -m browser
1 passed, 11 deselected in 30.87s

python -m pytest -vv
12 passed in 81.43s
```

以下的 Alpha、Beta、甲、乙及其对应评分、短评均为构造的测试输入。数据库集成测试与浏览器测试实际连接 PostgreSQL。

另用同一组构造电影实际执行 `python -m scripts.clean_data` 和两次 `python -m scripts.import_data`。清洗报告原始记录两条、有效电影两部。导入后电影、导演、标签、电影导演关系、电影标签关系、平台短评计数为 `(2, 1, 2, 2, 3, 0)`，第二次导入前后计数一致。

## PostgreSQL 与 API 用例

| 用例 | 执行步骤与输入 | 预期输出 | 实际输出 | 结果 |
| --- | --- | --- | --- | --- |
| 空库初始化及对象 | 用 `psql` 对新库依次执行建表和索引；查询系统目录。pytest 另在隔离 schema 执行两脚本。 | 13 表、1 普通视图、11 辅助索引、4 个业务触发器，包含 `pg_trgm` GIN。 | psql 查询返回 `13 / 1 / 11 / 4`、`pg_trgm 1.6`。pytest 核对表名、视图、索引数量及 GIN 定义。 | 通过 |
| 清洗和重复导入 | 输入 Alpha、Beta 和重复 Alpha，共用一位导演，Alpha 有重复标签；运行清洗与事务导入两次。 | 导入两部电影、一位导演、两个标签、两条电影导演关系、三条电影标签关系、零条平台短评，重跑计数相同。 | 初始 `(0,0,0,0,0,0)`；导入后 `(2,1,2,2,3,0)`；重跑相同。每部电影含一条 JSONB 短评。 | 通过 |
| 无效导入 | 删除第二部电影的导演，然后导入。 | 报错并且零电影、零导演。 | 收到缺少非空数组的校验错误；两项计数均为 0。 | 通过 |
| 账号 | 游客读取个人信息；注册登录 Alice；注册同名账号；输入错误密码；退出并重放旧 Cookie。 | 状态码依次为 401、201/200、409、401、204、401；数据库使用安全哈希。 | 状态码与预期一致，库中密码哈希以 `$argon2id$` 开头。 | 通过 |
| 浏览、搜索和筛选 | 浏览两部影片，搜索 `alpha`、搜索 `%`，分别筛选剧情和科幻，查询 Alpha 和不存在的 ID。 | 总计 2；Alpha 一条；字面 `%` 零条；剧情一条、科幻两条；Alpha 含导演、2 标签和外部短评；未知电影 404。 | 各查询条数匹配。Alpha 返回导演 `测试导演`、2 个标签、1 条外部短评及 0 条平台短评。未知电影 404。 | 通过 |
| 评分 CRUD、排序与分布 | 游客评分；甲给 Alpha 5 星，重复提交 3 星。乙输入 0、6、2.5、布尔值并尝试操作甲的评分，之后独立给 2 星。甲给 Beta 4 星，再将 Alpha 改为 1 星。乙、甲依次删除 Alpha 评分。 | 游客 401，重复 409，非法分值 422，越权修改删除 404。均分依次为空、3.5、1.5、1、空；计数 0、2、2、1、0。Beta 先于 Alpha，修改时间刷新。 | 所有状态码相符。1–5 星分布依次为 `[0,0,0,0,0]`、`[0,1,0,0,1]`、`[1,1,0,0,0]`、`[1,0,0,0,0]`、全零。榜单、计数和更新时间均匹配。 | 通过 |
| 短评与点赞 | 甲在无评分时发表短评并尝试重复发表；乙尝试修改删除甲的短评；甲尝试自赞，乙点赞两次；甲更新内容，乙取消点赞、重赞，最后甲删除短评。 | 首发成功；重复 409、越权 404、自赞 422、重复点赞 409。更新沿用原短评 ID 和点赞；取消点赞后清零；删除短评级联清理点赞。 | 所有状态码匹配。更新前后短评 ID 相同且更新时间增加，点赞数 `1 → 0`，删短评后点赞表为 0 行。 | 通过 |
| 观看状态与个人记录 | 甲依次提交 `want_to_watch`、`watching` 和 `watched`，再提交非法状态；乙尝试删除，甲最终删除。 | 正常保存，非法状态 422，越权 404，更新时间增加，删除后个人记录为空。 | 3 个状态依次保存。非法 422，乙删除 404，甲删除 204，个人状态列表为空。 | 通过 |
| 豆列和权限 | 甲创建并修改；乙授权外读、尝试修改删除和收录；甲依序收录两部电影及推荐语，重复收录，再移除一部并删除豆列。 | 乙可读，写请求 404。重复收录 409。电影按 `added_at` 排列。删豆列级联清理剩余收录。 | 对外读取成功，修改后的名称为 `假期`，全部越权写请求 404，重复收录 409。收录顺序与插入顺序相符，删豆列后 `list_item` 为 0 行。 | 通过 |
| 关注与动态 | 甲尝试关注自己，再关注乙并重复。乙发表 4 星评分和短评，查看双方关系和动态，甲再取消关注。 | 自关注 422，重复 409。关系方向正确，甲按发布时间逆序看到短评和评分；乙动态为空；取消后甲动态为空。 | 状态码与预期一致。甲看到顺序 `review, rating`，乙动态及取消后的甲动态均为 `[]`。 | 通过 |
| 直接数据库约束及删除 | 使用 SQL 写入 6 星、空白短评、重复评分、重复短评、重复点赞、自赞、重复关注和自关注。分别尝试删除有评分、有短评的电影，随后删除短评作者和只有纯关联的另一部电影。 | 非法值报 CheckViolation，重复报 UniqueViolation，有评分或短评时删除电影报 ForeignKeyViolation。用户与纯电影关系级联清理。 | 捕获预期异常。删除用户后短评、点赞和关注为 0 行。另一部电影删除后，对应导演和标签关联为 0 行。 | 通过 |

## 真实浏览器端到端用例

| 步骤与输入 | 预期输出 | 实际输出 | 结果 |
| --- | --- | --- | --- |
| 在两个 Chrome 会话注册甲、乙。甲使用 `Alpha` 和 `剧情` 筛选，进入详情，提交 4 星并修改为 5 星，设置看过、发表短评并打开个人记录。 | 找到影片，均分随操作从 4 更新到 5，个人记录中显示“看过”，短评保存。 | 页面依次显示 `平均分 4 · 1 人评分`、`平均分 5 · 1 人评分`、保存成功反馈及个人观看记录。 | 通过 |
| 甲创建「周末电影」并收录 Alpha，推荐语为「周末观看」。乙给甲短评点赞再取消、关注甲、打开豆列；甲移除电影并删除豆列。 | 点赞数 0 → 1 → 0。乙能看到关注动态及推荐语，只能读他人的豆列。甲移除和删除后列表更新。 | 页面显示 `有用 1`、`有用 0`、甲的短评动态及「周末观看」。乙页面无移除按钮。甲移除和删除后显示对应空状态。 | 通过 |
| 乙退出并重新登录。 | 页面显示登录入口，重新登录后显示乙的个人记录入口；无 JavaScript 页面错误。 | 退出、登录按钮和乙的个人记录入口均出现。捕获的页面错误数为 0。 | 通过 |

## MovieLens 数据源验收（2026 年 12 月 15 日）

MovieLens 外部标识校验、导入与页面来源显示调整后运行原有全量测试，结果为 `12 passed in 61.89s`。真实开发库已经完成 30 部电影的重复导入。浏览器与 SQL 数据集验收见 [数据集导入报告](dataset_import_report.md)。

## 原豆瓣数据源验收记录

| 项目 | 实际结果 | 状态 |
| --- | --- | --- |
| 真实豆瓣样本采集和导入 | 2026 年 12 月 15 日复核，匿名 requests 和全新 Chromium 都被重定向到 `sec.douban.com/c`。保存记录 0 条。实际请求及 SQL 查询见 [数据集核查报告](dataset_import_report.md)。 | 实采未完成，真实样本导入未执行 |
| Docker Compose | 官方 Compose v5.8.1 首次在全中文目录解析时无法生成默认项目名。增加固定项目名后 `config --quiet` 返回退出码 0，测试配置列出 `db`、`app`、`test-db`、`test`。此机没有可用的 Docker Engine。 | 配置校验通过，容器运行未执行 |
| 本机开发服务 | 使用初始化后的开发库启动 FastAPI，首页和 `/api/movies` 均返回 HTTP 200，电影接口返回 `[]`，与真实样本尚未入库相符。 | 通过 |

2026 年 12 月 15 日，因导入校验有所调整，复跑了现有的重复导入、无效导入和电影搜索详情用例。最终结果为 `3 passed, 8 deselected in 5.68s`。上文的 12 项全量测试为 12 月 14 日记录。

## 阶段一最终技术审查与验收（2026 年 12 月 15 日）

本节均来自本次重新执行，基准为 main 的 e39e81dcdfcb0fd128db47cee1d87964f74f5e29。执行前工作区干净，未发现用户未提交修改。审查范围包括 tests、app、frontend/app.js、schema.sql、indexes.sql、清洗及导入脚本。

### 环境和隔离

Windows 11 10.0.26300，Python 3.13.2，PostgreSQL 14.24，pytest 9.1.1，Playwright 1.66.0，Chrome 158.0.8127.108，FastAPI 0.168.0，psycopg 3.3.10，uvicorn 0.56.0，httpx 0.29.0。

README 的测试步骤要求独立 _test 数据库，运行浏览器测试需单独安装 Playwright/Chromium 或指定现有 Chrome。本会话初始 DATABASE_URL、TEST_DATABASE_URL 均未设置，本次按项目专用实例 127.0.0.1:54027 显式配置开发库 new_douban 与测试库 new_douban_test，二者身份通过实际 SELECT 核实。测试期间 conftest 为每个用例创建随机 schema，把应用连接限定在该测试 schema，结束时清理该 schema。开发库验收连接通过启动参数 default_transaction_read_only=on 强制只读。

本次命令环境还设置 PYTHONPATH 指向项目 .local/deps，DOUBAN_BROWSER_EXECUTABLE 指向本机 Chrome。每个 pytest 命令同时通过 Tee-Object 保存终端输出，JUnit 和日志保存在 Git 忽略的 .local/ 下。

### 实际命令与结果

| 实际命令 | 本次结果 |
| --- | --- |
| python -m pytest -vv -m "not browser" --junitxml=.local/final-integration.xml | 15 passed, 1 deselected in 53.09s |
| python -m pytest -vv -m browser --junitxml=.local/final-browser.xml | 1 passed, 15 deselected in 30.56s |
| python -m pytest -vv --junitxml=.local/final-suite.xml | 16 passed in 81.06s (0:01:21) |

非浏览器的 15 项包含 13 项真实 PostgreSQL 集成用例和 2 项纯清洗用例。完整套件为这 15 项加 1 项真实 Chrome 浏览器用例，全部通过，未跳过选中的用例。每次运行使用相同的最终测试代码。本次仅修改测试和本报告。

### 必要的覆盖补充

| 位置 | 输入与步骤 | 预期与实际结果 |
| --- | --- | --- |
| 个人记录 API | Alice、Bob 分别在不同电影创建评分、短评、状态和豆列，然后读取 /api/me/records；重读 Alice，退出再读 | 四个键完整，各含一条属于本人的记录；电影 ID、标题、评分值、短评内容、状态和豆列 ID/名称匹配。游客与退出后返回 401。通过 |
| 个人记录浏览器 | 甲已评分 5 星、发表短评、标记看过并创建周末电影豆列后打开个人页 | 四个区域分别显示正确电影链接及 5 星、短评、看过和豆列链接。通过 |
| MovieLens 清洗 | 合法 MovieLens ID/URL、Q187364 导演及原豆瓣 URL/数字导演 ID；重复输入 | 两种来源兼容，评分、人数、短评内容保留，标签与电影去重。通过 |
| 清洗拒绝 | URL/ID 不符、伪造主机、越界或 NaN 均分、负数/非整数人数、空或错误形态短评、非法短评评分 | 全部抛出 ValueError。通过 |
| 写入后事务回滚 | 预存第二部电影的 MovieLens 来源，再导入两条豆瓣测试电影，第一部及关联写入后第二部触发跨来源 ID 冲突 | 报错后六项计数和既有电影来源完全恢复，第一部没有残留。通过 |
| 数据约束补强 | 直接 SQL 写入 NULL 评分、无效电影 FK；尝试删除存在状态或豆列收录的电影 | 分别抛出 NotNullViolation、ForeignKeyViolation，补齐两种 RESTRICT 行为。通过 |

原有的非法导入用例在 clean_records 阶段就失败，因此保留其输入校验意义，并新增实际进入事务、发生部分写入后回滚的用例。原有业务测试及断言继续保留。未发现需修改后端、前端或数据库定义的功能错误。临时索引检查脚本曾把不同表上的相同列定义当作重复，已改为按所属表连同定义比较，未修改项目索引。

### 技术审查与系统功能

| 检查对象 | 本次证据及结论 |
| --- | --- |
| 数据库对象 | 开发库和测试初始化均验证 13 表、1 普通统计视图、11 辅助索引、4 业务触发器。开发库共有 29 个索引，按所属表检查无完全重复定义；包含 13 个主键、5 个唯一、17 个外键和18个检查约束。 |
| 约束及删除策略 | 直接 SQL 捕获主键/唯一、非空、检查和外键错误。验证评分/短评/状态/收录四种电影 RESTRICT，以及用户数据、短评点赞、纯电影关联和豆列收录的 CASCADE。 |
| 评分与短评 | 断言评分新增/修改/删除后的均分、人数和五档分布，验证榜单次序。无评分也可发短评；短评修改保留 ID 与点赞。 |
| 账号与权限 | 注册、重复用户名、错误密码、登录、退出及旧令牌撤销。检查密码 Argon2id 哈希、本人记录隔离及越权评分/短评/状态/豆列修改失败。 |
| 电影、观看状态、豆列 | 游客列表、名称/标签查询、详情；状态更新和删除；豆列创建、修改、收录、去重、排序、移除、删除及其他用户公开读取。断言响应内容并在必要处查询数据库。 |
| 点赞、关注与动态 | 检查点赞数变化、自赞/重复拒绝，关注方向、粉丝、动态内容与顺序、取消后结果。 |
| 参数化与页面渲染 | app 和 import_data 的用户值使用 psycopg 参数绑定。个人页四条 SQL 均绑定当前用户。前端使用 DOM 文本节点显示后端值，浏览器执行实际请求与操作并核对内容。 |
| 持久化边界 | 业务数据保存于 PostgreSQL。登录会话按既有实现保存在单进程内存中，重启需重新登录。 |

### 开发数据库只读验收

以下实际查询只针对原有开发库 new_douban。自动化测试使用 Alpha/Beta 构造数据，本节核对的是开发库 30 部 MovieLens 电影。

#### 连接身份及只读模式

```sql
SELECT current_database() AS database, current_setting('server_version') AS postgres, current_setting('default_transaction_read_only') AS readonly;
```

实际结果

```json
[
  {
    "database": "new_douban",
    "postgres": "14.24",
    "readonly": "on"
  }
]
```

#### 数据数量

```sql
SELECT (SELECT count(*) FROM movie) AS movie, (SELECT count(*) FROM director) AS director,
 (SELECT count(*) FROM tag) AS tag, (SELECT count(*) FROM movie_director) AS movie_director,
 (SELECT count(*) FROM movie_tag) AS movie_tag, (SELECT count(*) FROM rating) AS rating,
 (SELECT count(*) FROM review) AS review, (SELECT count(*) FROM app_user) AS app_user;
```

实际结果

```json
[
  {
    "movie": 30,
    "director": 27,
    "tag": 82,
    "movie_director": 33,
    "movie_tag": 161,
    "rating": 0,
    "review": 0,
    "app_user": 0
  }
]
```

#### 数据库对象

```sql
SELECT (SELECT count(*) FROM pg_tables WHERE schemaname='public') AS tables,
 (SELECT count(*) FROM pg_views WHERE schemaname='public') AS views,
 (SELECT count(*) FROM pg_indexes WHERE schemaname='public' AND left(indexname,4)='idx_') AS auxiliary_indexes,
 (SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid WHERE NOT t.tgisinternal
 AND c.relnamespace='public'::regnamespace) AS triggers;
```

实际结果

```json
[
  {
    "tables": 13,
    "views": 1,
    "auxiliary_indexes": 11,
    "triggers": 4
  }
]
```

#### 完整性

```sql
SELECT count(*) FILTER (WHERE NOT EXISTS(SELECT 1 FROM movie_director md WHERE md.movie_id=m.movie_id)) AS missing_directors,
 count(*) FILTER (WHERE NOT EXISTS(SELECT 1 FROM movie_tag mt WHERE mt.movie_id=m.movie_id)) AS missing_tags,
 count(*) FILTER (WHERE jsonb_typeof(douban_sample_reviews)<>'array' OR jsonb_array_length(douban_sample_reviews)=0
 OR EXISTS(SELECT 1 FROM jsonb_array_elements(douban_sample_reviews) s
 WHERE jsonb_typeof(s)<>'object' OR jsonb_typeof(s->'author') IS DISTINCT FROM 'string'
 OR jsonb_typeof(s->'content') IS DISTINCT FROM 'string'
 OR (s->>'author') !~ '[^[:space:]]' OR (s->>'content') !~ '[^[:space:]]')) AS invalid_reviews,
 count(*) FILTER(WHERE title !~ '[^[:space:]]' OR release_year<1888 OR summary !~ '[^[:space:]]') AS invalid_basics,
 count(*) FILTER(WHERE douban_score NOT BETWEEN 0 AND 10 OR douban_rating_count IS NULL OR douban_rating_count<1) AS invalid_scores,
 count(*) FILTER(WHERE douban_url IS DISTINCT FROM 'https://movielens.org/movies/'||douban_id) AS url_mismatches
 FROM movie m;
```

实际结果

```json
[
  {
    "missing_directors": 0,
    "missing_tags": 0,
    "invalid_reviews": 0,
    "invalid_basics": 0,
    "invalid_scores": 0,
    "url_mismatches": 0
  }
]
```

#### 重复电影

```sql
SELECT douban_id,count(*) FROM movie GROUP BY douban_id HAVING count(*)>1;
```

实际结果

```json
[]
```

#### 孤立关联

```sql
SELECT
 (SELECT count(*) FROM movie_director md LEFT JOIN movie m USING(movie_id) LEFT JOIN director d USING(director_id)
 WHERE m.movie_id IS NULL OR d.director_id IS NULL) AS movie_director_orphans,
 (SELECT count(*) FROM movie_tag mt LEFT JOIN movie m USING(movie_id) LEFT JOIN tag t USING(tag_id)
 WHERE m.movie_id IS NULL OR t.tag_id IS NULL) AS movie_tag_orphans;
```

实际结果

```json
[
  {
    "movie_director_orphans": 0,
    "movie_tag_orphans": 0
  }
]
```

#### 独立聚合与视图比较

```sql
WITH expected AS (SELECT m.movie_id,round(avg(r.rating)::numeric,2) AS average_rating,
 count(r.rating) AS rating_count,count(*) FILTER(WHERE r.rating=1) AS one_star_count,
 count(*) FILTER(WHERE r.rating=2) AS two_star_count,count(*) FILTER(WHERE r.rating=3) AS three_star_count,
 count(*) FILTER(WHERE r.rating=4) AS four_star_count,count(*) FILTER(WHERE r.rating=5) AS five_star_count
 FROM movie m LEFT JOIN rating r USING(movie_id) GROUP BY m.movie_id)
 SELECT * FROM ((SELECT * FROM expected EXCEPT SELECT * FROM movie_rating_stats)
 UNION ALL (SELECT * FROM movie_rating_stats EXCEPT SELECT * FROM expected)) differences;
```

实际结果

```json
[]
```

逐片比较了 movie_rating_stats 和 rating 的独立实时聚合，差异为 0 行。当前平台 rating、review 和 app_user 为 0 行，30 部电影的视图均分均为 NULL、平台人数及各星级人数均为 0，外部评分人数仍为 179–329，说明外部初始评分与平台统计分离。

原始 data/raw/movielens/ratings.csv 和 source_manifest.json 均可用。本次重新按 movieId 聚合 Decimal 评分总和及不同用户数，再计算 ROUND_HALF_UP(2 × SUM / COUNT, 1)，与 30 部开发库电影及来源清单逐一比较，30/30 一致。

另外以 SELECT 对 13 张开发表的全部行内容计算稳定指纹，验收前后逐表一致。本阶段未在开发库初始化、清空、重建或删除记录。

### 真实电影浏览器只读验收

连接现有开发服务，仅发送 GET/HEAD。页面显示真实电影列表，电影 API 返回 30 条。Forrest 搜索找到 Forrest Gump，Animation 筛选展示 Toy Story 并排除 Forrest Gump。Toy Story 详情显示 1995 年、John Lasseter、简介和标签、MovieLens 来源链接、7.8 / 10、215 人和原创演示短评。JavaScript 错误数 0，写请求数 0。

注册、登录、平台评分短评等写入操作由隔离测试库中的浏览器用例验收。真实开发数据本阶段仅做只读检查。

### 未验证内容及限制

- 本次未启动 Docker 容器，当前机器使用现有本机 PostgreSQL，Compose 容器运行仍未验收。
- 本次覆盖单进程课程演示功能，未做多进程会话共享或并发压力测试。
- MovieLens 为 2018 年历史快照，JSONB 短评为明确标识的原创演示内容。本次没有重新访问外部数据服务。
- 本阶段仅更新测试报告，最终项目完成报告、设计文档、DDL 和数据集文件经逐字节核对保持原版本。
