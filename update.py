"""估值数据库更新程序。只用 Python 标准库。
用法：python update.py            联网更新
      python update.py --cache 目录  用已下载的数据
Copyright (c) 2026 zhaiyujiaby4. All rights reserved.
"""
import json, os, sys, time, gzip, csv, datetime as D, urllib.request, bisect, statistics as st
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SEC_UA = 'valuation-tracker admin@example.com'
TAX = 0.21            # 投资损益按 21% 联邦税率折成税后
WINDOW_DAYS = 5 * 365 # 市盈率参照过去 5 年
R, EXIT_PE, YEARS = 0.10, 18, 10

# 代码: (中文名, 行业, 投资损益科目)。科目为空 = 公司没有单独披露或金额很小
OTH, GLI, EQ, DEQ = 'OtherNonoperatingIncomeExpense', 'GainLossOnInvestments', 'EquitySecuritiesFvNiGainLoss', 'DebtAndEquitySecuritiesGainLoss'
UNR, UNI, EMD, BIZ = 'EquitySecuritiesFvNiUnrealizedGainLoss', 'UnrealizedGainLossOnInvestments', 'EquityMethodInvestmentRealizedGainLossOnDisposal', 'GainLossOnSaleOfBusiness'
STOCKS = {
 'AAPL':('苹果','科技',[]),'MSFT':('微软','科技',[GLI,OTH]),'NVDA':('英伟达','芯片',[GLI]),'GOOGL':('谷歌','科技',[EQ]),
 'META':('Meta','科技',[UNR]),'AMZN':('亚马逊','消费',[OTH]),'AVGO':('博通','芯片',[]),'TSLA':('特斯拉','汽车',[UNI]),
 'ORCL':('甲骨文','软件',[GLI]),'CRM':('赛富时','软件',[GLI]),'ADBE':('奥多比','软件',[]),'AMD':('AMD','芯片',[OTH]),
 'INTC':('英特尔','芯片',[EQ]),'QCOM':('高通','芯片',[GLI]),'TXN':('德州仪器','芯片',[]),'MU':('美光','芯片',[UNI]),
 'AMAT':('应用材料','芯片',[GLI]),'LRCX':('泛林','芯片',[]),'NOW':('ServiceNow','软件',[OTH]),'NFLX':('奈飞','媒体',[]),
 'CSCO':('思科','科技',[GLI]),'IBM':('IBM','科技',[]),'PLTR':('Palantir','软件',[]),'UBER':('优步','消费',[DEQ]),'INTU':('财捷','软件',[]),
 'COST':('好市多','零售',[]),'WMT':('沃尔玛','零售',[GLI]),'HD':('家得宝','零售',[]),'MCD':('麦当劳','餐饮',[]),'NKE':('耐克','消费',[]),
 'SBUX':('星巴克','餐饮',[BIZ]),'KO':('可口可乐','饮料',[EQ]),'PEP':('百事','饮料',[]),'PG':('宝洁','日用品',[]),'DIS':('迪士尼','媒体',[]),
 'LOW':('劳氏','零售',[]),'TGT':('塔吉特','零售',[]),'BKNG':('Booking','消费',[EQ]),
 'LLY':('礼来','医药',[]),'JNJ':('强生','医药',[]),'UNH':('联合健康','医药',[]),'ABBV':('艾伯维','医药',[]),'MRK':('默沙东','医药',[EQ]),
 'PFE':('辉瑞','医药',[EMD]),'TMO':('赛默飞','医药',[]),'ABT':('雅培','医药',[]),'AMGN':('安进','医药',[UNI]),
 'JPM':('摩根大通','金融',[]),'BAC':('美国银行','金融',[]),'MA':('万事达','支付',[]),'AXP':('美国运通','金融',[EMD]),'GS':('高盛','金融',[]),
 'CVX':('雪佛龙','能源',[]),'COP':('康菲石油','能源',[]),'CAT':('卡特彼勒','工业',[]),'UPS':('UPS','工业',[]),'BA':('波音','工业',[]),
 'LMT':('洛克希德马丁','工业',[]),'DE':('迪尔','工业',[]),'RTX':('雷神技术','工业',[]),'UNP':('联合太平洋','工业',[]),'T':('AT&T','电信',[]),'VZ':('威瑞森','电信',[]),
}

# 申报里没有单独科目、从公告里人工核对过的一次性项目：{代码: {季末: 税前金额（美元）}}
MANUAL = {'NFLX': {'2026-03-31': 2.8e9}}  # 与华纳兄弟探索的并购终止，收到终止费

def fetch(url, ua):
    for k in range(4):
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': ua, 'Accept-Encoding': 'gzip'}), timeout=45).read()
            return json.loads(gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b)
        except Exception as e:
            err = e; time.sleep(3 * (k + 1))
    raise RuntimeError(f'{url}: {err}')

def load(t, cache, cik):
    if cache:
        facts = None if t == 'SPY' else json.load(open(f'{cache}/f_{t}.json'))
        return t, facts, json.load(open(f'{cache}/m_{t}.json'))
    p1 = int(time.time()) + 86400
    chart = fetch(f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1=1199145600&period2={p1}&interval=1d&events=split%2Cdiv', 'Mozilla/5.0')
    facts = None if t == 'SPY' else fetch(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik[t]:010d}.json', SEC_UA)
    return t, facts, chart

day = D.date.fromisoformat
def gap(a, b): return (day(b) - day(a)).days

def quarters(node, unit, adj=lambda filed: 1):
    """{季末: (单季值, 首次申报日)}。没有单季数就用累计数相减。每个数取首次申报的版本。"""
    F = {}
    for x in (node or {}).get('units', {}).get(unit, []):
        if x.get('start') and x.get('form', '')[:4] in ('10-Q', '10-K'):
            k = (x['start'], x['end'])
            if k not in F or x['filed'] < F[k][1]: F[k] = (x['val'], x['filed'])
    F = {k: (v / adj(f), f) for k, (v, f) in F.items()}
    out = {}
    for (s, e), v in F.items():
        if 75 <= gap(s, e) <= 125: out[e] = v
    for (s, e), v in sorted(F.items()):
        if gap(s, e) > 150 and e not in out:
            p = [w for (s2, e2), w in F.items() if s2 == s and 75 <= gap(e2, e) <= 125]
            if p: out[e] = (v[0] - p[0][0], v[1])
    # 全年减前三季，补第四季
    for (s, e), v in F.items():
        if 350 <= gap(s, e) <= 380 and e not in out:
            q = [w[0] for e2, w in out.items() if s < e2 < e]
            if len(q) == 3: out[e] = (v[0] - sum(q), v[1])
    return out

def pct(a, p):
    a = sorted(a); k = (len(a) - 1) * p; i = int(k)
    return a[i] + (a[min(i + 1, len(a) - 1)] - a[i]) * (k - i)

def need_growth(price, eps, div, pe_mid):
    """想每年赚 R，盈利每年要增长多少"""
    if eps <= 0: return None
    exitpe = min(EXIT_PE, pe_mid); lo, hi = -0.5, 1.0
    for _ in range(60):
        g = (lo + hi) / 2
        v = sum(div * (1 + g) ** i / (1 + R) ** i for i in range(1, YEARS + 1)) + eps * (1 + g) ** YEARS * exitpe / (1 + R) ** YEARS
        lo, hi = (g, hi) if v < price else (lo, g)
    return g

def judge(price, eps, pes, ttm5, div):
    """三步：体检、跟自己比、反过来问"""
    r = dict(eps=round(eps, 3), pe=round(price / eps, 1) if eps > 0 else None, lo=None, hi=None, need=None, why='')
    if eps <= 0: r['why'] = '最近一年亏损'
    elif min(ttm5) <= 0: r['why'] = '过去 5 年里亏损过'
    elif len(pes) < 700: r['why'] = '历史数据不到 3 年'
    if r['why']: r['v'] = '看不清'; return r
    a, m, b = pct(pes, .25), pct(pes, .5), pct(pes, .75)
    r.update(p25=round(a, 1), p50=round(m, 1), p75=round(b, 1), need=round(need_growth(price, eps, div, m), 4))
    if b / a > 1.6: r['why'] = '市盈率忽高忽低'
    elif eps > 3 * st.mean(ttm5): r['why'] = '盈利突然暴增'
    if r['why']: r['v'] = '看不清'; return r
    r['lo'], r['hi'] = round(eps * a, 2), round(eps * b, 2)
    cheap, dear = price < r['lo'], price > r['hi']
    r['v'] = ('便宜' if cheap and r['need'] <= .18 else '偏贵' if dear or r['need'] > .18 else '中间')
    return r

def build(t, facts, chart, spy):
    zh, ind, tags = STOCKS[t]; g = facts['facts']['us-gaap']
    c = chart['chart']['result'][0]; ev = c.get('events', {})
    off = c['meta'].get('gmtoffset', -18000)
    iso = lambda s: str(D.datetime.fromtimestamp(s + off, D.timezone.utc).date())
    px = [(iso(s), p) for s, p in zip(c['timestamp'], c['indicators']['quote'][0]['close']) if p]
    m = c['meta']; end = m.get('currentTradingPeriod', {}).get('regular', {}).get('end', 9e18)
    if m.get('regularMarketTime', 0) >= min(end, 9e17) - 60 and iso(m['regularMarketTime']) > px[-1][0]:
        px.append((iso(m['regularMarketTime']), m['regularMarketPrice']))  # 最新收盘价有时还没进日线
    adjc = dict((iso(s), p) for s, p in zip(c['timestamp'], c['indicators']['adjclose'][0]['adjclose']) if p)
    splits = [(iso(v['date']), v['numerator'] / v['denominator']) for v in ev.get('splits', {}).values()]
    divs = sorted((iso(v['date']), v['amount']) for v in ev.get('dividends', {}).values())
    def adj(filed):
        k = 1
        for s, f in splits:
            if filed < s: k *= f
        return k
    E = quarters(g.get('EarningsPerShareDiluted'), 'USD/shares', adj)
    S = quarters(g.get('WeightedAverageNumberOfDilutedSharesOutstanding'), 'shares', lambda f: 1 / adj(f))
    G = [quarters(g.get(k), 'USD') for k in tags]
    if t in MANUAL: G.append({e: (v, '') for e, v in MANUAL[t].items()})
    ends = sorted(E); rows = []
    for i, e in enumerate(ends):
        if i < 3 or gap(ends[i - 3], e) > 300: continue
        q4 = ends[i - 3:i + 1]; ttm = sum(E[x][0] for x in q4)
        sh = [S[x][0] for x in q4 if x in S and S[x][0] > 0]
        inv = sum(z[x][0] for z in G for x in q4 if x in z)
        invq = sum(z[e][0] for z in G if e in z)
        share = st.median(sh) if sh else None
        core = ttm - (inv * (1 - TAX) / share if share and inv else 0)
        rows.append(dict(end=e, filed=max(E[x][1] for x in q4), ttm=ttm, core=core, inv=inv, invq=invq))
    rows.sort(key=lambda r: (r['filed'], r['end']))
    dates = [x[0] for x in px]; peR, peC = [], []; j = -1; lastend = ''
    for dt, p in px:   # 每天只用当天之前已公布的盈利
        while j + 1 < len(rows) and rows[j + 1]['filed'] < dt: j += 1
        x = rows[j] if j >= 0 else None
        ok = x and gap(x['end'], dt) < 200
        peR.append(p / x['ttm'] if ok and x['ttm'] > 0 else None); peC.append(p / x['core'] if ok and x['core'] > 0 else None)
    def snap(k, dt):
        i = bisect.bisect_right(dates, dt) if dt else len(dates) - 1
        if i >= len(dates): return None
        x = rows[k]; dd, price = px[i]
        s = bisect.bisect_left(dates, str(day(dd) - D.timedelta(WINDOW_DAYS)))
        hist = [y for y in rows[:k + 1] if gap(y['end'], x['end']) <= WINDOW_DAYS]
        div = sum(a for z, a in divs if str(day(dd) - D.timedelta(365)) < z <= dd)
        o = dict(t=t, end=x['end'], filed=x['filed'], date=dd, price=round(price, 2), inv=round(x['inv'] / 1e9, 2), invq=round(x['invq'] / 1e9, 2))
        o['raw'] = judge(price, x['ttm'], [y for y in peR[s:i + 1] if y], [y['ttm'] for y in hist], div)
        o['core'] = judge(price, x['core'], [y for y in peC[s:i + 1] if y], [y['core'] for y in hist], div)
        ago = [y for y in rows[:k] if 330 <= gap(y['end'], x['end']) <= 400]
        o['yoy'] = round(x['core'] / ago[-1]['core'] - 1, 4) if ago and ago[-1]['core'] > 0 else None
        for tag, n in (('r6', 182), ('r12', 365)):
            f = str(day(dd) + D.timedelta(n)); a = bisect.bisect_left(dates, f)
            if a < len(dates) and dd in spy and dates[a] in spy and dd in adjc and dates[a] in adjc:
                o[tag] = round((adjc[dates[a]] / adjc[dd] - 1) * 100, 1); o[tag + 's'] = round((spy[dates[a]] / spy[dd] - 1) * 100, 1)
        return o
    hist = [s for k in range(len(rows)) if rows[k]['filed'] >= '2011-01-01' and (s := snap(k, rows[k]['filed']))]
    now = snap(len(rows) - 1, None)
    return t, dict(now=now, hist=hist)

def season(filed):
    """按公布日期归到财报季：1–3 月公布的算上一年四季度"""
    y, q = int(filed[:4]), (int(filed[5:7]) - 1) // 3
    return f'{y}Q{q}' if q else f'{y - 1}Q4'

def flat(o):
    r, c = o['raw'], o['core']; gapped = lambda k: round(o[k] - o[k + 's'], 1) if k in o else None
    return [o['t'], season(o['filed']), o['end'], o['filed'], o['date'], o['price'], o['inv'], o['invq'],
            r['eps'], r['pe'], r['lo'], r['hi'], r['need'], r['v'], c['eps'], c['pe'], c['lo'], c['hi'], c['need'], c['v'], c['why'],
            o['yoy'], gapped('r6'), gapped('r12')]

HEAD = ['代码', '财报季', '季末', '首次公布日', '定价日', '股价', '近一年一次性损益_税前十亿美元', '本季一次性损益_税前十亿美元',
        '盈利_不剔除', '市盈率_不剔除', '区间下限_不剔除', '区间上限_不剔除', '要求增长_不剔除', '结论_不剔除',
        '盈利_剔除', '市盈率_剔除', '区间下限_剔除', '区间上限_剔除', '要求增长_剔除', '结论_剔除', '看不清原因', '盈利同比_剔除', '后6个月比SPY', '后12个月比SPY']

HEAD_EN = ['ticker', 'season', 'quarter_end', 'first_filed', 'price_date', 'price', 'one_time_items_past_year_pretax_usd_bn', 'one_time_items_this_quarter_pretax_usd_bn',
           'eps_reported', 'pe_reported', 'range_low_reported', 'range_high_reported', 'growth_needed_reported', 'verdict_reported',
           'eps_excluding', 'pe_excluding', 'range_low_excluding', 'range_high_excluding', 'growth_needed_excluding', 'verdict_excluding', 'unclear_reason', 'eps_yoy_excluding', 'next_6m_vs_spy', 'next_12m_vs_spy']
EN = {'便宜': 'Cheap', '中间': 'Fair', '偏贵': 'Expensive', '看不清': 'Unclear', '最近一年亏损': 'Loss in the past year', '过去 5 年里亏损过': 'Loss in the past 5 years',
      '历史数据不到 3 年': 'Less than 3 years of history', '市盈率忽高忽低': 'P/E swung widely', '盈利突然暴增': 'Earnings suddenly jumped'}

def scorecard(hist):
    out = {}
    for v in ('便宜', '中间', '偏贵', '看不清'):
        a = [x[23] for x in hist if x[19] == v and x[23] is not None]
        out[v] = [len(a), round(st.median(a), 1), round(100 * sum(z > 0 for z in a) / len(a))]
    return out

def main():
    cache = sys.argv[sys.argv.index('--cache') + 1] if '--cache' in sys.argv else None
    cik = None if cache else {v['ticker']: v['cik_str'] for v in fetch('https://www.sec.gov/files/company_tickers.json', SEC_UA).values()}
    with ThreadPoolExecutor(4) as ex: got = {t: (f, c) for t, f, c in ex.map(lambda t: load(t, cache, cik), list(STOCKS) + ['SPY'])}
    c = got['SPY'][1]['chart']['result'][0]; off = c['meta'].get('gmtoffset', -18000)
    spy = {str(D.datetime.fromtimestamp(s + off, D.timezone.utc).date()): p for s, p in zip(c['timestamp'], c['indicators']['adjclose'][0]['adjclose']) if p}
    db = dict(build(t, *got[t], spy) for t in STOCKS)
    now = [flat(x['now']) for x in db.values()]
    hist = sorted((flat(o) for x in db.values() for o in x['hist']), key=lambda r: (r[1], r[0]))
    # 数据不对就停下，网站保留旧版
    old = os.path.join(HERE, 'data', 'history.csv')
    if os.path.exists(old):
        n = sum(1 for _ in open(old, encoding='utf-8-sig')) - 1
        if len(hist) < n - 5: raise SystemExit(f'历史记录从 {n} 条变成 {len(hist)} 条，停止更新')
    if gap(max(r[4] for r in now), str(D.date.today())) > 7: raise SystemExit('股价日期太旧，停止更新')
    os.makedirs(os.path.join(HERE, 'data'), exist_ok=True)
    for name, rows in (('latest.csv', now), ('history.csv', hist)):
        for nm, head, rs in ((name, HEAD, rows), (name.replace('.csv', '_en.csv'), HEAD_EN, [[EN.get(z, z) if isinstance(z, str) else z for z in r] for r in rows])):
            with open(os.path.join(HERE, 'data', nm), 'w', newline='', encoding='utf-8-sig') as f:
                w = csv.writer(f, lineterminator='\n'); w.writerow(head); w.writerows(rs)
    payload = dict(date=max(r[4] for r in now), names={t: STOCKS[t][:2] for t in STOCKS}, now=now, hist=[r for r in hist if r[1] >= '2016Q1'], score=scorecard(hist),
                   total=len(hist), first=hist[0][1], diff=sum(r[13] != r[19] for r in hist))
    tpl = open(os.path.join(HERE, 'template.html'), encoding='utf-8').read()
    open(os.path.join(HERE, 'index.html'), 'w', encoding='utf-8', newline='\n').write(tpl.replace('/*DATA*/null', json.dumps(payload, ensure_ascii=False, separators=(',', ':'))))
    print(payload['date'], len(now), len(hist), payload['score'], '两列结论不同', payload['diff'])

if __name__ == '__main__':
    main()
