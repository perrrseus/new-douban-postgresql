# 新豆瓣：PostgreSQL 电影评分与兴趣社区

基于 PostgreSQL 实现的电影评分与兴趣社区系统。游客可以浏览电影、搜索、按标签筛选及查看榜单；注册用户可以评分、发表短评、记录观看状态、管理豆列，以及进行点赞、关注等社区互动。

GitHub 仓库：[perrrseus/new-douban-postgresql](https://github.com/perrrseus/new-douban-postgresql)

## 1. 技术栈

PostgreSQL、Python 3.13、FastAPI、psycopg 3、HTML、CSS、JavaScript、pytest、Playwright 和 Docker Compose。

系统以 PostgreSQL 为核心，负责保存电影、用户及社区业务数据；FastAPI 提供数据访问接口，前端使用原生 HTML、CSS 和 JavaScript 实现交互。用户密码采用 Argon2id 哈希保存，登录状态通过 Session Cookie 管理。

## 2. 项目结构

| 目录或文件 | 主要内容 |
|---|---|
| `database/` | 数据库建表及索引 SQL |
| `app/` | FastAPI 后端、认证及数据库访问 |
| `frontend/` | 前端页面与交互代码 |
| `scripts/` | 数据采集、清洗、构建及导入脚本 |
| `data/raw/` | 本地原始数据缓存及来源记录，Git 忽略，可由构建脚本重新获取 |
| `data/cleaned/` | 清洗后的电影数据 |
| `tests/` | 数据库集成及浏览器测试 |
| `docs/` | 数据库设计、数据集、测试及项目报告 |

## 3. 数据集说明

本项目使用 MovieLens Latest Small 和 Wikidata 构建初始电影数据集，共导入 30 部电影。

数据处理过程如下：

1. 从 MovieLens 获取电影名称、年份、类型、评分记录及 IMDb ID。
2. 根据 IMDb ID 与 Wikidata 中的电影标识匹配，补充导演信息。
3. 对电影、导演、标签、评分及短评数据进行清洗、规范化和去重，并检查必要字段及数据格式。
4. 将原始平均评分乘以 2 转换为 10 分制，采用 ROUND_HALF_UP 保留一位小数，人数按不同评分用户统计。
5. 将处理后的数据整理为 JSON 文件，供 PostgreSQL 导入。

最终数据文件为 `data/cleaned/seed_movies.json`，逐片来源及转换记录保存在 `data/cleaned/source_manifest.json`。

当前数据库中包含 30 部电影、27 位导演、82 个标签、33 条电影—导演关联和 161 条电影—标签关联。

说明：数据库保留了原设计中的 `douban_*` 字段名称，但本次实际填充的数据来源为 MovieLens 和 Wikidata，并非豆瓣原始数据。简介为根据年份、类型和导演整理的事实性介绍，示例短评为明确标记的项目原创演示内容。

数据许可及引用见 `data/MOVIELENS_README.txt` 和 [MovieLens 官方说明](https://files.grouplens.org/datasets/movielens/ml-latest-small-README.html)。Wikidata 结构化数据采用 CC0 许可。

## 4. 数据库创建与系统启动

项目提供 Docker Compose 和本机 PostgreSQL 两种运行方式，选择其中一种即可。

两种方式均使用本机 8000 端口，每次运行其中一种。下文建库及执行 SQL 的命令用于全新的空数据库；已有数据库可直接配置连接并启动服务。

### 4.1 Docker Compose 方式（推荐）

环境要求：Docker Engine 或 Docker Desktop，以及 Docker Compose。

在项目根目录打开 PowerShell，首次运行时创建本地配置文件：

```powershell
if (-not (Test-Path .env)) {
    $password = ([guid]::NewGuid().ToString("N")) + ([guid]::NewGuid().ToString("N"))
    $content = (Get-Content .env.example -Raw).Replace("replace_with_random_hex", $password)
    Set-Content -Path .env -Value $content -Encoding ascii
}
```

启动数据库和后端：

若已有 `.env`，上面的命令会保留它。使用 Compose 前，请确认其中有已设置的 `POSTGRES_PASSWORD`，并将示例值 `replace_with_random_hex` 替换为自行生成并保存的十六进制密码。仅含本机 `DATABASE_URL` 的配置还需补充该变量。Compose 为 app 和 test 服务设置容器内的连接地址。

```powershell
docker compose config --quiet
docker compose up --build -d
```

首次创建数据库时，PostgreSQL 会自动创建 `new_douban`，并依次执行 `database/schema.sql` 和 `database/indexes.sql`，完成表结构、约束、索引及视图初始化。

数据库准备完成后，导入清洗后的电影数据：

```powershell
docker compose exec app python -m scripts.import_data data/cleaned/seed_movies.json
```

导入成功后即可访问：

- 系统首页：http://127.0.0.1:8000
- API 文档：http://127.0.0.1:8000/docs

停止服务：

```powershell
docker compose down
```

该命令会停止容器并保留数据库数据卷。不要随意使用 `docker compose down -v`，因为它会删除数据库数据卷。

注意：建表脚本只会在 PostgreSQL 数据卷首次初始化时自动执行；已有数据卷不会重复初始化。

### 4.2 本机 PostgreSQL 方式

环境要求：PostgreSQL 14 或更新版本（需要 `pg_trgm` 扩展）以及 Python 3.13。执行初始化 SQL 的数据库角色需要创建扩展、表、函数和索引的权限。

当前工作区已经有可复用的开发实例，数据目录为 `.local/pgdata`，监听 `127.0.0.1:54027`，角色为 `douban_local`，数据库为 `new_douban`。本机 trust 认证的连接配置如下，写入本地 `.env` 后，直接执行本节末尾的 uvicorn 启动命令即可使用已有电影数据。

```text
DATABASE_URL=postgresql://douban_local@127.0.0.1:54027/new_douban
COOKIE_SECURE=0
```

若该专用实例已经停止，可用已安装的 PostgreSQL 14 工具启动同一数据目录。以下命令在项目根目录执行，程序路径对应当前机器。

```powershell
& 'D:\PostgreSQL\14\bin\pg_ctl.exe' -D (Join-Path $PWD '.local/pgdata') -l (Join-Path $PWD '.local/postgres.log') -o '-h 127.0.0.1 -p 54027' -w start
```

其他同学从零部署时，按下面步骤准备新环境，并使用自己已有的 PostgreSQL 登录角色和端口。

首先创建 Python 虚拟环境并安装项目依赖：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

确保 PostgreSQL 服务已经启动。将 PostgreSQL 的 `bin` 目录加入 PATH，然后创建数据库：

```powershell
$pgUser = "YOUR_PG_USER"
$pgHost = "127.0.0.1"
$pgPort = 5432
createdb -h $pgHost -p $pgPort -U $pgUser new_douban
```

在空数据库中依次执行建表和索引脚本：

```powershell
psql -X -v ON_ERROR_STOP=1 -h $pgHost -p $pgPort -U $pgUser -d new_douban -f database/schema.sql -f database/indexes.sql
```

随后复制 `.env.example` 为 `.env`，配置本机数据库连接：

```text
DATABASE_URL=postgresql://YOUR_PG_USER:YOUR_URL_ENCODED_PASSWORD@127.0.0.1:5432/new_douban
COOKIE_SECURE=0
```

将用户名、密码、主机和端口替换为与上面建库命令相同的实际配置。已有 `.env` 时编辑相应连接项即可。如果使用无密码的本地 trust 认证，可以省略 URI 中的密码；密码包含特殊字符时需要进行 URL 编码。

程序通过 python-dotenv 读取项目 `.env`。若启动终端已经设置了 `DATABASE_URL`，需将该环境变量同步为正确连接，因为已有进程环境变量优先于 `.env`。

完成配置后，导入电影数据：

```powershell
.\.venv\Scripts\python.exe -m scripts.import_data data/cleaned/seed_movies.json
```

最后启动后端：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

浏览器访问 http://127.0.0.1:8000 即可使用系统。

## 5. 数据集重新构建

仓库已经提供清洗完成的 `data/cleaned/seed_movies.json`，正常部署时无需重新下载数据。

如需从官方数据源重新构建，可以执行：

```powershell
.\.venv\Scripts\python.exe -m scripts.build_movielens --count 30 --output-dir data/cleaned/rebuilt
```

该脚本会获取 MovieLens 原始数据，根据 IMDb ID 查询 Wikidata 导演信息，完成数据筛选、转换和清洗，并生成：

1. `seed_movies.json`：可直接导入数据库的清洗数据。
2. `source_manifest.json`：记录逐片来源、匹配规则和评分转换信息。

构建完成后执行：

```powershell
.\.venv\Scripts\python.exe -m scripts.import_data data/cleaned/rebuilt/seed_movies.json
```

构建脚本不会覆盖已有输出文件，如需重新构建，请使用新的输出目录。

## 6. 可选：豆瓣公开数据采集

项目保留了豆瓣公开数据采集器，支持 requests 和 Playwright Chromium 两种方式。该采集流程不属于当前 MovieLens 初始数据集的生成步骤。

在允许公开访问的情况下，可以依次执行：

```powershell
.\.venv\Scripts\python.exe -m scripts.crawl_douban --limit 10 --delay 5 --output data/raw/douban.json

.\.venv\Scripts\python.exe -m scripts.clean_data data/raw/douban.json data/cleaned/douban.json

.\.venv\Scripts\python.exe -m scripts.import_data data/cleaned/douban.json
```

使用浏览器采集时，需要安装 Playwright 和 Chromium：

```powershell
.\.venv\Scripts\python.exe -m pip install playwright==1.66.0
.\.venv\Scripts\python.exe -m playwright install chromium
```

采集器会检查 `robots.txt`，请求间隔至少为 5 秒。遇到安全验证、登录要求或访问拒绝时应停止采集，不尝试绕过网站限制。

## 7. 测试

测试使用独立 PostgreSQL 测试数据库，不应连接正式开发数据库。

### 7.1 Docker Compose 测试

```powershell
docker compose --profile test run --build --rm test
```

该方式使用独立的测试数据库服务。

按现有 Dockerfile，此命令执行非浏览器测试。浏览器测试使用下文的本机 Playwright 环境。

### 7.2 本机 PostgreSQL 测试

首先创建独立测试数据库：

下面沿用本机建库步骤中的 `$pgUser`、`$pgHost` 和 `$pgPort`，请确认它们对应实际实例。当前工作区已有 `new_douban_test` 时可直接配置连接。

```powershell
createdb -h $pgHost -p $pgPort -U $pgUser new_douban_test
```

安装测试依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
```

设置测试数据库连接：

```powershell
$env:TEST_DATABASE_URL = "postgresql://YOUR_PG_USER:YOUR_URL_ENCODED_PASSWORD@${pgHost}:${pgPort}/new_douban_test"
```

运行非浏览器测试：

将连接 URI 中的角色与密码占位值替换为实际配置。测试库名必须以 `_test` 结尾，且连接目标必须与 `DATABASE_URL` 的开发库不同。

```powershell
.\.venv\Scripts\python.exe -m pytest -vv -m "not browser"
```

需要运行完整测试时，安装 Playwright 和 Chromium：

```powershell
.\.venv\Scripts\python.exe -m pip install playwright==1.66.0
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest -vv -m browser
.\.venv\Scripts\python.exe -m pytest -vv
```

如果本机已安装 Chrome，也可以通过 `DOUBAN_BROWSER_EXECUTABLE` 指定浏览器可执行文件。

项目的详细测试步骤、预期结果及实际结果见 [测试报告](docs/test_report.md)。

## 8. 相关文档

1. [数据库设计文档](docs/database_design.md)：业务需求、ER 图、表结构、约束及索引设计。
2. [数据集导入报告](docs/dataset_import_report.md)：数据来源、清洗转换、SQL 核验及导入结果。
3. [测试报告](docs/test_report.md)：测试用例、执行步骤及实际结果。
4. `data/MOVIELENS_README.txt`：MovieLens 原始数据集许可与引用信息。
