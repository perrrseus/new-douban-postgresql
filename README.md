# 新豆瓣 · PostgreSQL 电影社区

一个面向课程演示的电影评分与兴趣社区。游客可以浏览电影、搜索、按标签筛选、查看榜单和豆列。注册用户可以评分、写短评、标记观看状态、管理豆列、点赞及关注其他用户。

[GitHub 仓库 `perrrseus/new-douban-postgresql`](https://github.com/perrrseus/new-douban-postgresql)

## 技术栈

PostgreSQL、FastAPI、psycopg 3、原生 HTML/CSS/JavaScript、requests、BeautifulSoup、pytest、Playwright 和 Docker Compose。所有持久化业务记录由 PostgreSQL 保存。登录会话采用单进程内存令牌，退出即撤销令牌，服务重启后需要重新登录。密码使用 Argon2id 哈希。

| 路径 | 内容 |
| --- | --- |
| `database/` | 手写建表脚本与索引脚本 |
| `app/` | FastAPI 路由、认证与参数化 SQL |
| `frontend/` | 同源网页 |
| `scripts/` | 豆瓣采集、清洗与事务导入 |
| `data/` | 原始记录和清洗输出的存放位置 |
| `tests/` | PostgreSQL 集成测试与 Chromium 流程测试 |
| `docs/` | 实现审计、定稿设计、测试、AI 日志和完成报告 |

## 使用 Docker Compose 启动

需要 Docker Engine 或 Docker Desktop 和 Docker Compose。进入项目根目录后，在 Windows PowerShell 中运行以下命令生成本地配置。只在第一次启动、目录尚无 `.env` 时运行前三行。

```powershell
$passwordForDouban = (python -c "import secrets; print(secrets.token_hex(24))")
$composeEnv = (Get-Content -LiteralPath .env.example -Raw).Replace('replace_with_random_hex', $passwordForDouban)
New-Item -ItemType File -Path .env -Value $composeEnv -ErrorAction Stop | Out-Null
docker compose up --build -d
```

也可以直接复制 `.env.example` 为 `.env`，并把 `POSTGRES_PASSWORD` 改成自行生成的一串十六进制字符。十六进制字符可直接用于 Compose 中的连接 URI。Compose 的 `db` 服务在新的数据卷上按 `schema.sql`、`indexes.sql` 的顺序初始化。再次启动时使用同一个数据卷。用 `docker compose down` 停止服务并保留数据。[PostgreSQL 官方镜像初始化说明](https://hub.docker.com/_/postgres#initialization-scripts)

- 网页为 [http://127.0.0.1:8000](http://127.0.0.1:8000)。
- API 交互文档为 [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)。
- `COOKIE_SECURE=0` 对应本机 HTTP。使用 HTTPS 时配置为 `1`，并保留正确的外部请求协议和 Host。

## 使用本机 PostgreSQL 启动

需要 PostgreSQL 14 或更新版本（含 `pg_trgm`）和 Python 3.13。将 PostgreSQL 的 `bin` 加入 PATH 或在下面命令中使用可执行文件的绝对路径。将示例中的 `postgres` 替换为有建库权限的 PostgreSQL 用户，命令运行在项目根目录。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
createdb -U postgres new_douban
psql -X -v ON_ERROR_STOP=1 -U postgres -d new_douban -f database/schema.sql -f database/indexes.sql
$env:DATABASE_URL = 'postgresql://postgres:URL_ENCODED_PASSWORD@127.0.0.1:5432/new_douban'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

将连接 URI 中的占位密码替换成实际密码，含特殊字符时按 URL 编码。也可在本地 `.env` 中配置 `DATABASE_URL`。建表脚本仅用于空数据库。用另一个终端执行下列数据导入步骤，网页访问地址与 Compose 相同。

## 采集、清洗和导入

初始数据现采用 MovieLens Latest Small 与 Wikidata，已导入 30 部电影。导演按 MovieLens 的 IMDb ID 对应 Wikidata P345、P57。简介采用年份、类型和导演编写，短评作者标为“演示用户（原创示例）”。[导入与浏览器验证](docs/dataset_import_report.md)

新部署可直接导入仓库内的清洗样例。如需重建，运行构建脚本至新的输出目录，再导入。

```powershell
python -m scripts.import_data data/cleaned/seed_movies.json
# 从官方原始数据重建至新目录
python -m scripts.build_movielens --count 30 --output-dir data/cleaned/rebuilt
python -m scripts.import_data data/cleaned/rebuilt/seed_movies.json
```

Compose 导入命令为 `docker compose exec app python -m scripts.import_data data/cleaned/seed_movies.json`。构建脚本保存官方 ZIP、CSV、许可和逐片来源清单。既有 `douban_*` 字段按本次授权保存 MovieLens ID、URL、评分及人数。外部均分为 MovieLens 平均分乘以 2，采用 ROUND_HALF_UP 保留一位小数，人数为不同评分用户数。平台评分通过独立视图计算。

样例和衍生数据遵循 MovieLens 原条款，商业或营利用途须先取得 GroupLens 许可，分发时须保留条款并致谢。完整条款与引用见 [官方原始 README](data/MOVIELENS_README.txt)。Wikidata 结构化数据采用 CC0。[MovieLens 官方说明](https://files.grouplens.org/datasets/movielens/ml-latest-small-README.html) [Wikidata 许可](https://www.wikidata.org/wiki/Wikidata:Licensing)

下面的豆瓣采集器保留供检查既有实现。当前交付样例使用上面的 MovieLens 流程。

公开访问允许时，在项目目录按顺序执行下列命令。本机运行请确保当前终端设置了开发库的 `DATABASE_URL`，并使用虚拟环境中的 Python。每次采集使用新的文件名，保留此前的原始记录。采集器也接受多次传入 `--subject 电影ID`，用显式条目列表代替公开榜单。

```powershell
python -m scripts.crawl_douban --limit 10 --delay 5 --output data/raw/douban.json
python -m scripts.clean_data data/raw/douban.json data/cleaned/douban.json
python -m scripts.import_data data/cleaned/douban.json
```

也可在本机安装标准 Playwright Chromium，通过 `--transport browser` 读取允许公开展示的详情。每次启动全新上下文。

```powershell
python -m pip install playwright==1.66.0
python -m playwright install chromium
python -m scripts.crawl_douban --transport browser --limit 10 --delay 5 --output data/raw/douban-browser.json
```

若使用 Compose，requests 采集、清洗及导入命令中的 `python` 可以换成 `docker compose exec app python`。两种方式都先检查 `robots.txt`，访问间隔至少 5 秒，仅接受同一目标页面的正常跳转。遇到安全验证、登录要求或拒绝访问时停止，该次已取得的完整记录仍会保存。清洗器验证字段后按豆瓣电影 ID 去重。导入器事务内核对关联和 JSONB 短评，输出导入前后计数。外部短评进入 `movie.douban_sample_reviews`，平台评分和短评通过页面新增。

## 测试

Compose 的数据库和 API 测试使用单独的 PostgreSQL 服务。

```powershell
docker compose --profile test run --build --rm test
```

本机测试需要一个独立的 PostgreSQL 数据库，库名以 `_test` 结尾。每个用例在随机命名的测试 schema 中建表，结束时只清理该 schema。

```powershell
createdb -U postgres new_douban_test
$env:TEST_DATABASE_URL = 'postgresql://postgres:URL_ENCODED_PASSWORD@127.0.0.1:5432/new_douban_test'
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m pytest -vv -m "not browser"
```

想同时运行浏览器端到端测试，安装 Playwright 和 Chromium 后，执行完整测试。已安装 Chrome 的机器可设置 `DOUBAN_BROWSER_EXECUTABLE` 指向 Chrome 可执行文件，此时无需额外安装 Chromium。浏览器测试自行启动和关闭本地 FastAPI 进程内服务。

```powershell
.\.venv\Scripts\python.exe -m pip install playwright==1.66.0
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest -vv
```

实际测试输入、预期和输出见 [测试报告](docs/test_report.md)。
