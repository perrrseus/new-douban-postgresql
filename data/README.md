# 初始电影数据

本次交付 30 部 MovieLens 电影。评分来自官方 Latest Small 的历史记录，按 IMDb ID 匹配 Wikidata 导演。简介采用核实的年份、类型和导演编写，示例短评为原创演示内容。

| 路径 | 内容 |
| --- | --- |
| `raw/movielens/` | 本地官方 ZIP、四份 CSV、原始 README、下载时间/URL/SHA-256 和构建输入。Git 忽略此目录，脚本可重新下载。 |
| `raw/metadata/` | 本地 Wikidata 查询和响应缓存，Git 忽略 |
| `cleaned/seed_movies.json` | 30 部可直接导入的电影 |
| `cleaned/source_manifest.json` | 原始标识、来源、时间、校验值、评分总和、人数和换算规则 |
| `MOVIELENS_README.txt` | 随附的官方原始条款和引用 |

重建命令为 `python -m scripts.build_movielens --count 30 --output-dir data/cleaned/rebuilt`，导入命令为 `python -m scripts.import_data data/cleaned/seed_movies.json`。每部电影的类型及最多三个清洗后用户标签形成标签集合。原始评分用于计算外部均分。示例短评进入电影 JSONB，作者标为“演示用户（原创示例）”。

数据下载于 2026 年 12 月 15 日，官方快照的评分活动截至 2018 年 9 月。外部评分采用 `ROUND_HALF_UP(2 × SUM(rating) / COUNT(DISTINCT userId), 1)`，人数为快照内的不同评分用户数。

数据来自 [MovieLens Latest Small](https://grouplens.org/datasets/movielens/latest/) 和 [Wikidata](https://query.wikidata.org/)。MovieLens 及其衍生数据分发须保留相同条款并致谢，商业及营利用途需要事先取得 GroupLens 许可。完整条款见随附官方 README。Wikidata 结构化数据采用 CC0。[官方条款](https://files.grouplens.org/datasets/movielens/ml-latest-small-README.html) [Wikidata 许可](https://www.wikidata.org/wiki/Wikidata:Licensing)

感谢明尼苏达大学 GroupLens Research 提供数据。引用为 F. Maxwell Harper and Joseph A. Konstan. 2015. *The MovieLens Datasets: History and Context*. ACM Transactions on Interactive Intelligent Systems 5(4), Article 19。[DOI 10.1145/2827872](https://doi.org/10.1145/2827872)
