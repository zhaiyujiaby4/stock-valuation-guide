# 财报季估值数据库

约 1000 家美股公司，每周自动更新。按行业选市盈率、市净率、市现率或市销率，再跟每只股票自己的过去比。

[打开网站](https://zhaiyujiaby4.github.io/stock-valuation-guide/)

- `index.html`：网页，右上角切换中文和英文。整个文件夹下载后，双击也能打开
- `forecast.js`（数字）、`forecast/`（每家的假设和依据，显示在公司页里）、`forecast.html`（39 家对比表）：39 家重点公司的未来一年盈利预测，人工做的，不会自动更新。公司出新财报后网页会自动标成“待更新”
- `guide.js`：公司自己公布的盈利指引，已换成本站口径，带公告链接。每个财报季要重新整理一次；公司出新财报后，更新程序会自动改用模型
  文件里还有这次指引和上次的比较（调高、调低、不变、收窄、首次给出）
- `onetime.js`：公司在业绩公告里写明的大额一次性项目，逐条对过原文，带公告链接。更新程序会从对应季度的盈利里去掉，过了那几季自动失效。每个财报季要重新整理一次
- `model.json`：估算未来一年盈利的模型，用 2012 年以来的公开财报算出，更新程序直接读取。2023 年以后的旧记录里，误差中位数约 18%
- `companies.csv`：公司名单。想加公司，就加一行代码、中文名、英文名和行业，运行一次更新程序
- `adjusted.js`：26 家公司自己公布的“调整后”每股盈利，最近四季相加，人工从季报公告里取。公司出新财报后网页会自动不显示旧数
- `data/extra/year/`：39 家平时只发普通公告的外国公司，最近四季合计由人工从公告里取，带公告链接。每个财报季要手动更新一次，不更新就停在旧的截止日
- `update.py`：更新程序，只需要 Python，运行 `python update.py`。里面的 `TAXONE` 是人工核对过的 5 家公司一次性税收影响（高通、IBM、库博、Vicor、捷邦安全），过了那几季会自动失效
- `data/latest.csv`：最新一次计算。`data/history.csv`：每个财报季的历史记录
- `data/latest_en.csv`、`data/history_en.csv`：同样的数据，英文表头
- `data/check.csv`：每周更新时自动找出“最新一季盈利突然变了样”的公司（跟去年同季、前三季平均都差很多），多半是一次性收入或损失还没剔除，等人去核对公告。GitHub 每次运行的摘要页也会列出来。核对完，把项目写进 `onetime.js`，或者把财报截止日填进 `checked.json`，下次就不再列。这个规则能抓到大约四分之三的大额项目，不是全部
- `data/now.js`、`data/t/`、`data/s/`、`data/extra/`：网页和更新程序用的数据，不用手动改

网页上同时给两种结论：按未来一年和按过去一年，并排列出，不分主次。未来一年的数字按这个顺序取：`forecast.js` 的逐家预测、`guide.js` 的公司指引、`model.json` 的模型估算；过去一年亏损的公司没有。CSV 里全部是按过去一年算的。

股价不到合理区间下限的 65% 时，区间往股价靠一半，页面同时写出原来的区间。公司页里可以填入自己看到的未来一年每股盈利，当场算出市盈率和结论，数字只留在浏览器里，不保存也不上传。

平时看市盈率的公司，如果盈利刚暴增，就用增长倒推区间：每年增长 10% 到 18% 才撑得住的价格。用市现率或市销率当备用尺子的公司，还要按现在的盈利和现金流再查一遍，两样都要每年增长 18% 以上才撑得住的，“中间”改成“偏贵”，“便宜”改成“中间”。

每周六由 GitHub 自动运行一次并发布，也可以手动运行。数据异常时程序会停下，网站保留旧版。

## 版权

© 2026 zhaiyujiaby4，保留所有权利。详见 `LICENSE`。只用于学习，不是投资建议。

## English

Valuations of about 1,000 US-listed companies, updated every week. Each industry uses the measure that suits it: P/E, P/B, price to cash flow or price to sales. [Open the English site](https://zhaiyujiaby4.github.io/stock-valuation-guide/?lang=en). For learning only, not investment advice.
