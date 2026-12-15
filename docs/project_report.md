GitHub 仓库地址 [perrrseus/new-douban-postgresql](https://github.com/perrrseus/new-douban-postgresql)

# 「新豆瓣」项目完成报告

## 项目目标

实现一个可在本地运行的电影评分与兴趣社区，通过 PostgreSQL 验证关系建模、约束、数据导入和统计。游客可以浏览、检索电影，登录后可以评分、写短评、标记状态、管理豆列、点赞和关注。

## 系统设计与核心 API

原生网页从同源的 FastAPI 接口读取和提交数据，psycopg 3 使用参数化 SQL 操作 PostgreSQL。浏览器持有 HttpOnly 会话 Cookie，退出会撤销会话。账户密码存为 Argon2id 哈希。因设计固定为 13 张表，会话保存在单进程内存中，服务重启后需重新登录。用户记录和社区数据持久化在 PostgreSQL。

| 路径 | 主要行为 |
| --- | --- |
| `POST /api/auth/register`、`/api/auth/login`、`/api/auth/logout` | 注册、发放会话和撤销会话 |
| `GET /api/me`、`/api/me/records` | 查看个人信息、观看状态、评分、短评和豆列 |
| `GET /api/movies`、`/api/tags`、`/api/movies/{movie_id}` | 按名称和标签检索；读取导演、标签、统计、外部示例短评及平台短评 |
| `GET /api/ranking` | 按平台平均分、评分人数和电影 ID 排列已评分电影 |
| `POST/PUT/DELETE /api/movies/{movie_id}/rating`、`/review` | 分别创建、修改和删除自己的评分或短评 |
| `PUT/DELETE /api/movies/{movie_id}/status` | 设置或清除当前观看状态 |
| `/api/lists`、`/api/lists/{list_id}`、`/api/lists/{list_id}/movies/{movie_id}` | 公开读取、创建者修改，按加入时间浏览收录条目 |
| `POST/DELETE /api/reviews/{review_id}/like` | 点赞与取消点赞 |
| `/api/users`、`/api/users/{user_id}/follow`、`/following`、`/followers`、`/api/feed` | 查找用户、关注和取消关注、浏览关系及最近动态 |

采集器先读公开访问规则，随后按频率限制读取允许访问的页面，并把来源和采集时间写入原始文件。清洗器验证字段和去重。导入器在事务中按豆瓣电影 ID 处理电影、导入导演和标签，并检查目标电影完整性。

## PostgreSQL 设计要点

- 原始定稿逐字节保存在 [数据库设计文档](database_design.md)，以四类基础实体及用户业务和关联数据组织 13 张表。
- 评分和当前状态分别以用户、电影为复合主键。短评使用独立 ID 与用户、电影唯一约束，短评修改可以保留既有点赞。
- 电影评分、短评、观看状态和豆列收录限制直接删电影，其余关联按定稿级联。自关注用检查约束处理，自赞由跨表触发器拦截。
- 豆瓣初始评分、人数及 JSONB 示例短评存于电影。普通视图读取平台评分，实时计算均分、人数和星级分布。11 个辅助索引覆盖按标签、导演、评分、短评等访问方向，其中电影名称使用 `pg_trgm` GIN。

## AI 使用

作者完成并确认数据库定稿，也确认了本地无版本号文件是最终 V2.0。Codex 完成课程要求审计、从现有 DDL 实现定稿、开发数据处理与业务程序、编写网页、运行测试并整理文档。过程中发现原 v1 的普通空格修剪检查会接受纯制表符和换行，工程版 DDL 修正了这一差异。实际提示词、环境问题、工程修改及人工确认记录见 [AI 使用日志](ai_usage_log.md)。

## 测试与交付状态

在隔离的 PostgreSQL 14.24 中，空库初始化得到 13 张表、1 个视图、11 个辅助索引和 4 个业务触发器。11 个集成用例、1 个真实 Chrome 端到端用例通过。测试覆盖导入与重复导入、权限、实时评分统计、短评更新后保留点赞，以及 CASCADE 和 RESTRICT。逐项输入、预期和实际输出见 [测试报告](test_report.md)。

2026 年 12 月 15 日，作者授权改用 MovieLens Latest Small 和 Wikidata，沿用既有字段保存外部电影数据。30 部电影已导入现有开发库，包含 27 位导演、82 个标签、33 条电影导演关联和 161 条电影标签关联。重复导入的各项计数一致，每部电影均有导演、标签和 JSONB 演示短评。原有 12 项自动化测试全部通过。[数据集与实测报告](dataset_import_report.md)

电影标识、名称、年份和类型来自 MovieLens，导演由 links.csv 的 IMDb ID 精确对应 Wikidata P345、P57。外部评分是官方快照真实评分均值乘以 2，采用 ROUND_HALF_UP 保留一位小数。评分人数为快照内评分用户数。简介为核实事实组成的原创介绍，JSONB 短评为明确署名的原创演示内容。官方原始使用条款随数据提交，课程衍生样例保留非商业限制和引用致谢。

本轮仅调整页面来源名称、来源链接及评分说明，以准确展示 MovieLens 数据。平台 API、13 张表和定稿设计沿用已有实现。此前豆瓣访问验证记录保留在 Git 历史。

导入和浏览器流程此前使用了测试库内构造的两部电影。Docker Compose 配置通过官方 CLI 校验，实际容器启动暂未验证。本地 PostgreSQL 和运行中的 FastAPI 已用于测试。

沙箱内首次启动本机 PostgreSQL 和访问包索引失败。获允后在项目专用数据目录启动 PostgreSQL，将依赖保存在项目本地目录，完成实际测试。作者随后手动创建了 GitHub 仓库并提供仓库地址，已记录在报告首行和 README 中。课程 PDF 要求最终报告提交至水杉，当前交付范围为工作区中的报告文件。
