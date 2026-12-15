# MovieLens 数据集构建与 PostgreSQL 导入报告

2026 年 12 月 15 日，已向现有开发数据库 new_douban 导入 30 部完整电影。来源为 MovieLens Latest Small 与按 IMDb ID 精确匹配的 Wikidata，覆盖 16 种电影类型。

## 来源与转换

- 官方 ZIP 下载时间为 2026-12-15T03:08:22.814669+00:00，SHA-256 为 696d65a3dfceac7c45750ad32df2c259311949efec81f0f144fdfb91ebc9e436。原始 ZIP、四份 CSV 和 README 位于 data/raw/movielens/。
- 最终文件为 data/cleaned/seed_movies.json 和 data/cleaned/source_manifest.json。前者 SHA-256 为 e9f8afcfab6c73cbf59a88be1404daa86ab68d0bf52bfd7e10aae5dcb1a1172e。
- 名称、年份和类型来自 movies.csv，IMDb/TMDb ID 来自 links.csv。导演通过 IMDb ID 对应 Wikidata P345，再取 P57 和导演 Q ID。导演原始响应与查询在 data/raw/metadata/。
- 原评分为 0.5–5 分，转换为 ROUND_HALF_UP(2 × SUM(rating) / COUNT(DISTINCT userId), 1 decimal)。30 部的评分与人数已独立重算并逐项匹配。评分人数范围为 179–329 人，统计属于 2018 年官方快照。
- 简介为核实的年份、类型和导演组成的原创事实介绍。每部电影有一条原创演示短评，作者明确标为演示用户。MovieLens 标签先规范空白及大小写，再与类型去重合并。
- 现有 douban_* 字段按作者授权承载 MovieLens 数据。字段、表、约束和定稿文档保持既有版本。数字 ID 已被另一来源使用时，导入器会报错并回滚。
- MovieLens 原始条款随 data/MOVIELENS_README.txt 提交，衍生数据遵循相同条款，商业或营利用途需先获得 GroupLens 许可，使用需致谢。Wikidata 结构化数据采用 CC0。

感谢 GroupLens Research。引用为 F. Maxwell Harper and Joseph A. Konstan. 2015. The MovieLens Datasets: History and Context. ACM TiiS 5(4), Article 19。[官方数据与许可](https://files.grouplens.org/datasets/movielens/ml-latest-small-README.html) [论文 DOI](https://doi.org/10.1145/2827872) [Wikidata 许可](https://www.wikidata.org/wiki/Wikidata:Licensing)

## 运行与幂等验证

实际执行 python -m scripts.build_movielens，随后两次执行 python -m scripts.import_data data/cleaned/seed_movies.json。导入前六项计数全为 0，首次导入后和第二次导入前后均为以下计数。

| movie | director | tag | movie_director | movie_tag | platform_review |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 30 | 27 | 82 | 33 | 161 | 0 |

## 实际 SQL

核验时间为 2026-12-15T03:17:32.733016+00:00。数据库为原有项目开发库，使用 PostgreSQL 14.24。

```sql
SELECT
 (SELECT count(*) FROM movie) AS movie, (SELECT count(*) FROM director) AS director,
 (SELECT count(*) FROM tag) AS tag, (SELECT count(*) FROM movie_director) AS movie_director,
 (SELECT count(*) FROM movie_tag) AS movie_tag, (SELECT count(*) FROM review) AS platform_review;
```

结果如上表。

```sql
SELECT count(*) AS incomplete FROM movie m
WHERE NOT EXISTS (SELECT 1 FROM movie_director md WHERE md.movie_id=m.movie_id)
   OR NOT EXISTS (SELECT 1 FROM movie_tag mt WHERE mt.movie_id=m.movie_id)
   OR jsonb_typeof(m.douban_sample_reviews)<>'array'
   OR jsonb_array_length(m.douban_sample_reviews)=0;
```

实际返回 incomplete = 0，每部电影均有导演、标签和非空 JSONB 演示短评。

```sql
SELECT douban_id, count(*) FROM movie GROUP BY douban_id HAVING count(*) > 1;
```

实际返回 0 行重复电影。

```sql
SELECT m.movie_id, m.douban_id, m.title, m.release_year, m.douban_score,
 m.douban_rating_count, m.collected_at, m.douban_url, m.douban_sample_reviews,
 ARRAY(SELECT d.name FROM movie_director md JOIN director d USING(director_id)
       WHERE md.movie_id=m.movie_id ORDER BY d.director_id) AS directors,
 ARRAY(SELECT t.tag_name FROM movie_tag mt JOIN tag t USING(tag_id)
       WHERE mt.movie_id=m.movie_id ORDER BY t.tag_id) AS tags
 FROM movie m ORDER BY m.movie_id;
```

## 逐片查询结果

| MovieLens ID | 电影 | 年份 | 外部评分 / 10 | 评分人数 | 导演 | 标签 |
| --- | --- | ---: | ---: | ---: | --- | --- |
| 356 | Forrest Gump | 1994 | 8.3 | 329 | Robert Zemeckis | Comedy、Drama、Romance、War、bittersweet、bubba gump shrimp、emotional |
| 318 | Shawshank Redemption, The | 1994 | 8.9 | 317 | Frank Darabont | Drama、Crime、morgan freeman、prison、stephen king |
| 296 | Pulp Fiction | 1994 | 8.4 | 307 | Quentin Tarantino | Comedy、Drama、Crime、Thriller、cult film、drugs、good dialogue |
| 593 | Silence of the Lambs, The | 1991 | 8.3 | 279 | Jonathan Demme | Crime、Thriller、Horror、disturbing、drama、gothic |
| 2571 | Matrix, The | 1999 | 8.4 | 278 | Lilly Wachowski、Lana Wachowski | Thriller、Action、Sci-Fi、alternate universe、martial arts、philosophy |
| 260 | Star Wars: Episode IV - A New Hope | 1977 | 8.5 | 251 | George Lucas | Action、Sci-Fi、Adventure、classic sci-fi、sci-fi、classic |
| 480 | Jurassic Park | 1993 | 7.5 | 238 | Steven Spielberg | Thriller、Action、Sci-Fi、Adventure、dinosaur |
| 110 | Braveheart | 1995 | 8.1 | 237 | Mel Gibson | Drama、War、Action、beautiful scenery、epic、historical |
| 589 | Terminator 2: Judgment Day | 1991 | 7.9 | 224 | James Cameron | Action、Sci-Fi、apocalypse、arnold schwarzenegger、nuclear war |
| 527 | Schindler's List | 1993 | 8.5 | 220 | Steven Spielberg | Drama、War、holocaust、based on a true story、biography |
| 2959 | Fight Club | 1999 | 8.5 | 218 | David Fincher | Drama、Crime、Thriller、Action、dark comedy、psychology、thought-provoking |
| 1 | Toy Story | 1995 | 7.8 | 215 | John Lasseter | Comedy、Adventure、Animation、Children、Fantasy、pixar、fun |
| 1196 | Star Wars: Episode V - The Empire Strikes Back | 1980 | 8.4 | 211 | Irvin Kershner | Action、Sci-Fi、Adventure、classic、george lucas、harrison ford |
| 50 | Usual Suspects, The | 1995 | 8.5 | 204 | Bryan Singer | Crime、Thriller、Mystery、heist、mindfuck、suspense |
| 2858 | American Beauty | 1999 | 8.1 | 204 | Sam Mendes | Drama、Romance |
| 47 | Seven (a.k.a. Se7en) | 1995 | 8.0 | 203 | David Fincher | Thriller、Mystery、mystery、serial killer、twist ending |
| 780 | Independence Day (a.k.a. ID4) | 1996 | 6.9 | 202 | Roland Emmerich | Thriller、Action、Sci-Fi、Adventure、aliens |
| 150 | Apollo 13 | 1995 | 7.7 | 201 | Ron Howard | Drama、Adventure、IMAX、moon、nasa、space |
| 1198 | Raiders of the Lost Ark (Indiana Jones and the Raiders of the Lost Ark) | 1981 | 8.4 | 200 | Steven Spielberg | Action、Adventure、archaeology、indiana jones、adventure |
| 4993 | Lord of the Rings: The Fellowship of the Ring, The | 2001 | 8.2 | 198 | Peter Jackson | Adventure、Fantasy、fantasy、high fantasy、magic |
| 1210 | Star Wars: Episode VI - Return of the Jedi | 1983 | 8.3 | 196 | Richard Marquand | Action、Sci-Fi、Adventure、darth vader、luke skywalker、space opera |
| 858 | Godfather, The | 1972 | 8.6 | 192 | Francis Ford Coppola | Drama、Crime、mafia |
| 457 | Fugitive, The | 1993 | 8.0 | 190 | Andrew Davis | Thriller、based on a tv show |
| 592 | Batman | 1989 | 6.9 | 189 | Tim Burton | Crime、Thriller、Action、superhero |
| 2028 | Saving Private Ryan | 1998 | 8.3 | 188 | Steven Spielberg | Drama、War、Action、world war ii |
| 5952 | Lord of the Rings: The Two Towers, The | 2002 | 8.0 | 188 | Peter Jackson | Adventure、Fantasy、myth、tolkein |
| 7153 | Lord of the Rings: The Return of the King, The | 2003 | 8.2 | 185 | Peter Jackson | Drama、Action、Adventure、Fantasy、adventure、fantasy、ensemble cast |
| 588 | Aladdin | 1992 | 7.6 | 183 | John Musker、Ron Clements | Comedy、Adventure、Animation、Children、Musical、disney |
| 608 | Fargo | 1996 | 8.2 | 181 | Joel Coen、Ethan Coen | Comedy、Drama、Crime、Thriller、based on a true story、dark comedy、coen brothers |
| 2762 | Sixth Sense, The | 1999 | 7.8 | 179 | M. Night Shyamalan | Drama、Horror、Mystery、ghosts、atmospheric、bruce willis |

逐片 JSONB 查询结果如下，保留电影 ID 以便与上表和来源清单核对。

```json
[
  {
    "movieLensId": "356",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Comedy、Drama 的类型特点来讨论《Forrest Gump》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "318",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Crime、Drama 的类型特点来讨论《Shawshank Redemption, The》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "296",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Comedy、Crime 的类型特点来讨论《Pulp Fiction》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "593",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Crime、Horror 的类型特点来讨论《Silence of the Lambs, The》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "2571",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Sci-Fi 的类型特点来讨论《Matrix, The》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "260",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Adventure 的类型特点来讨论《Star Wars: Episode IV - A New Hope》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "480",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Adventure 的类型特点来讨论《Jurassic Park》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "110",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Drama 的类型特点来讨论《Braveheart》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "589",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Sci-Fi 的类型特点来讨论《Terminator 2: Judgment Day》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "527",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Drama、War 的类型特点来讨论《Schindler's List》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "2959",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Crime 的类型特点来讨论《Fight Club》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "1",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Adventure、Animation 的类型特点来讨论《Toy Story》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "1196",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Adventure 的类型特点来讨论《Star Wars: Episode V - The Empire Strikes Back》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "50",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Crime、Mystery 的类型特点来讨论《Usual Suspects, The》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "2858",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Drama、Romance 的类型特点来讨论《American Beauty》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "47",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Mystery、Thriller 的类型特点来讨论《Seven (a.k.a. Se7en)》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "780",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Adventure 的类型特点来讨论《Independence Day (a.k.a. ID4)》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "150",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Adventure、Drama 的类型特点来讨论《Apollo 13》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "1198",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Adventure 的类型特点来讨论《Raiders of the Lost Ark (Indiana Jones and the Raiders of the Lost Ark)》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "4993",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Adventure、Fantasy 的类型特点来讨论《Lord of the Rings: The Fellowship of the Ring, The》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "1210",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Adventure 的类型特点来讨论《Star Wars: Episode VI - Return of the Jedi》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "858",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Crime、Drama 的类型特点来讨论《Godfather, The》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "457",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Thriller 的类型特点来讨论《Fugitive, The》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "592",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Crime 的类型特点来讨论《Batman》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "2028",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Drama 的类型特点来讨论《Saving Private Ryan》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "5952",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Adventure、Fantasy 的类型特点来讨论《Lord of the Rings: The Two Towers, The》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "7153",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Action、Adventure 的类型特点来讨论《Lord of the Rings: The Return of the King, The》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "588",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Adventure、Animation 的类型特点来讨论《Aladdin》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "608",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Comedy、Crime 的类型特点来讨论《Fargo》，也期待在平台分享观影感受。"
      }
    ]
  },
  {
    "movieLensId": "2762",
    "douban_sample_reviews": [
      {
        "author": "演示用户（原创示例）",
        "content": "演示短评：我会从 Drama、Horror 的类型特点来讨论《Sixth Sense, The》，也期待在平台分享观影感受。"
      }
    ]
  }
]
```

## 浏览器与回归验证

Chrome 在实际开发库上完成首页、列表、Forrest 关键词搜索、Animation 标签筛选和 Forrest Gump 详情验证。详情显示 Robert Zemeckis、事实简介、类型标签、8.3 / 10 与 329 人，以及署名为演示用户的原创短评。来源链接指向 https://movielens.org/movies/356。

临时验收用户成功提交 4 星平台评分及平台短评，再从页面删除两条业务记录。验证后清理该临时用户，平台 review 表为 0 行。原始 MovieLens 评分用于外部统计，原创示例短评保存在 movie 的 JSONB。

电影 API 返回 30 条，Forrest 搜索返回 1 条，Drama 标签筛选返回 13 条，页面 JavaScript 错误数为 0。浏览器验收时间为 2026-12-15T03:15:23.454229+00:00。

原有全量测试实际结果为 12 passed in 61.89s。额外独立重算全部 30 部评分和人数、验证跨来源 ID 冲突回滚，均通过。首次真实浏览器脚本因标签文字精确定位超时，修正为原有命名选择框后通过。

## 当前限制

数据为 MovieLens 2018 年历史快照，电影名保留官方英文写法。简介为事实介绍，示例短评为原创演示内容。原始下载数据仅保存在本地忽略目录，仓库内的构建脚本、来源清单和原许可支持复现。
