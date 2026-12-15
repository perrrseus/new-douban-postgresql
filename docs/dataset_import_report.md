# 豆瓣数据集采集与 PostgreSQL 核查

**2026 年 12 月 15 日，真实采集 0 部，真实导入 0 部。** 两条匿名访问路径均遇到豆瓣安全验证。未生成 `data/raw/` 或 `data/cleaned/` 下的 JSON 文件。

## 单条请求诊断

从 [豆瓣电影 robots.txt](https://movie.douban.com/robots.txt) 收到 HTTP 200 和 `text/plain`。读取到的规则未禁止探测的详情路径。两次独立探测均在读取公开规则后等待至少 5 秒。实际探测的是 [豆瓣条目 1292052](https://movie.douban.com/subject/1292052/)。预定的批量候选来源是 [豆瓣电影 Top250](https://movie.douban.com/top250)，本轮在诊断条目遇到验证后停止。

| 路径 | 原始请求 URL | 状态 | Location | 最终响应 URL | Content-Type 与正文诊断 |
| --- | --- | --- | --- | --- | --- |
| 持久化 requests.Session | `https://movie.douban.com/subject/1292052/` | 302 | `https://sec.douban.com/c`，查询字符串省略 | `https://movie.douban.com/subject/1292052/`，未跟随跳转 | `text/html`，138 字节，标题为 `302 Found`，含 nginx 标识，无电影标题节点 |
| 全新、未登录的标准 Playwright Chromium 上下文 | `https://movie.douban.com/subject/1292052/` | 302，浏览器导航收到验证端 200 | `https://sec.douban.com/c`，查询字符串省略 | `https://sec.douban.com/c` | 原始响应为 `text/html`。Playwright 在验证端响应事件中未报告 Content-Type，识别到目标后关闭上下文，未采集正文 |

两条路径都属于访问验证跳转。探测后没有继续换电影 ID、换访问来源或执行验证。新版采集器限制正常跳转为同一电影和同一站点。出现验证、登录跳转或明确拒绝时停止，若此前已有完整记录则保留。本地 HTTP 测试证明 Chromium 的安全页面请求会在发出前被阻止。

## PostgreSQL 实测

读取专用开发库 `new_douban`，PostgreSQL 14.24，当前 schema 有 13 张表。本轮没有真实原始输入，未执行真实导入。以下为实际数据库查询。

```sql
SELECT (SELECT count(*) FROM movie) AS movie,
       (SELECT count(*) FROM director) AS director,
       (SELECT count(*) FROM tag) AS tag,
       (SELECT count(*) FROM movie_director) AS movie_director,
       (SELECT count(*) FROM movie_tag) AS movie_tag,
       (SELECT count(*) FROM review) AS platform_review;
```

| movie | director | tag | movie_director | movie_tag | platform_review |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0 | 0 | 0 | 0 | 0 |

```sql
SELECT m.douban_id, m.douban_url, m.title, m.douban_score,
       m.douban_rating_count, m.collected_at, m.douban_sample_reviews,
       ARRAY(SELECT d.name FROM movie_director md JOIN director d USING (director_id)
             WHERE md.movie_id = m.movie_id ORDER BY d.director_id) AS directors,
       ARRAY(SELECT t.tag_name FROM movie_tag mt JOIN tag t USING (tag_id)
             WHERE mt.movie_id = m.movie_id ORDER BY t.tag_id) AS tags
FROM movie m ORDER BY m.douban_id;
```

逐片查询返回 0 行，因而没有可报告的真实评分、JSONB 短评或导演标签关联。平台短评表也为 0 行。

## 系统验证

启动连接上述开发库的 FastAPI，`/`、`/api/movies` 和 `/api/tags` 均返回 HTTP 200。电影和标签接口返回 `[]`，本机 Chromium 成功渲染电影列表及“没有符合条件的电影”。真实电影名称搜索、标签筛选、详情、初始评分与示例短评展示没有实测样本。

用本机测试页验证了普通同页跳转、验证跳转、跨站跳转、429、临时 503 重试、验证页停止、公开元数据解析及缺字段跳过。这些测试页中的值用于测试程序。原有 PostgreSQL 集成测试中，重复导入、无效导入原子性和电影检索详情三项通过。测试库与开发库分开。
