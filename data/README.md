# 数据目录

采集器保存的原始记录放在 `data/raw/`，清洗输出放在 `data/cleaned/`。采集命令只在公开访问规则允许时访问电影页面，并在访问受限时停止。路径和运行命令见项目 README。

默认候选来源为 [豆瓣电影 Top250](https://movie.douban.com/top250)。每条可用记录保存豆瓣电影 ID、详情页 URL 和实际采集时间。原始记录目录由 Git 忽略。纳入清洗文件前，需要核实简介和公开短评等内容的分发条件。

2026 年 12 月 15 日，匿名 requests 和全新 Chromium 都被重定向到豆瓣安全验证。真实记录共 0 条，未生成原始或清洗 JSON。`tests/conftest.py` 内的两条构造输入供独立测试库使用。[采集和导入核查](../docs/dataset_import_report.md)
