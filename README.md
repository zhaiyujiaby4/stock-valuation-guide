# 财报季估值数据库

约 1000 家美股公司，每周自动更新。按行业选市盈率、市净率、市现率或市销率，再跟每只股票自己的过去比。

[打开网站](https://zhaiyujiaby4.github.io/stock-valuation-guide/)

- `index.html`：网页，右上角切换中文和英文。整个文件夹下载后，双击也能打开
- `forecast.html`、`forecast.js`：10 家重点公司的未来一年盈利预测，人工做的，不会自动更新。公司出新财报后网页会自动标成“待更新”
- `companies.csv`：公司名单。想加公司，就加一行代码、中文名、英文名和行业，运行一次更新程序
- `update.py`：更新程序，只需要 Python，运行 `python update.py`
- `data/latest.csv`：最新一次计算。`data/history.csv`：每个财报季的历史记录
- `data/latest_en.csv`、`data/history_en.csv`：同样的数据，英文表头
- `data/now.js`、`data/t/`、`data/s/`、`data/extra/`：网页和更新程序用的数据，不用手动改

每周六由 GitHub 自动运行一次并发布，也可以手动运行。数据异常时程序会停下，网站保留旧版。

## 版权

© 2026 zhaiyujiaby4，保留所有权利。详见 `LICENSE`。只用于学习，不是投资建议。

## English

Valuations of about 1,000 US-listed companies, updated every week. Each industry uses the measure that suits it: P/E, P/B, price to cash flow or price to sales. [Open the English site](https://zhaiyujiaby4.github.io/stock-valuation-guide/?lang=en). For learning only, not investment advice.
