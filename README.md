# 财报季估值数据库

63 家美国大公司，每周自动更新。每只股票算两列：不剔除、剔除一次性投资损益。

- `index.html`：网站，双击就能打开
- `data/latest.csv`：最新一次计算
- `data/history.csv`：每个财报季的历史记录
- `update.py`：更新程序，只需要 Python，运行 `python update.py`
- `template.html`：网页模板，改版面改这里，不要直接改 `index.html`

每周六由 GitHub 自动运行一次并发布，也可以手动运行。数据异常时程序会停下，网站保留旧版。

## 版权

© 2026 zhaiyujiaby4，保留所有权利。详见 `LICENSE`。只用于学习，不是投资建议。
