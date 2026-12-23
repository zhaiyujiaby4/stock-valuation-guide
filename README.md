# 财报季估值数据库

63 家美国大公司，每周自动更新。每只股票算两列：不剔除、剔除一次性投资损益。

- `index.html`：网站，双击就能打开，右上角可以切换中文和英文
- `data/latest.csv`：最新一次计算
- `data/history.csv`：每个财报季的历史记录
- `data/latest_en.csv`、`data/history_en.csv`：同样的数据，英文表头
- `update.py`：更新程序，只需要 Python，运行 `python update.py`
- `template.html`：网页模板，改版面改这里，不要直接改 `index.html`

每周六由 GitHub 自动运行一次并发布，也可以手动运行。数据异常时程序会停下，网站保留旧版。

## 版权

© 2026 zhaiyujiaby4，保留所有权利。详见 `LICENSE`。只用于学习，不是投资建议。

## English

Valuations of 63 large US companies, updated every week, with and without one-time investment gains. [Open the English site](https://zhaiyujiaby4.github.io/stock-valuation-guide/?lang=en). For learning only, not investment advice.
