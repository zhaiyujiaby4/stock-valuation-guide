"""取各只 ETF 向美国证监会申报的最新持仓（N-PORT，每季公开一次，约晚两个月），写进 etf.json。只用 Python 标准库。
用法：python etf_find.py
要加一只基金，在 ETF 里加一行：代码: (登记号或系列号, 中文名, 英文名, 归类)。系列号查 https://www.sec.gov/files/company_tickers_mf.json
Copyright (c) 2026 zhaiyujiaby4. All rights reserved.
"""
import json, os, re, time, html, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
from update import SEC_UA as UA      # 联系邮箱从加密变量或本机文件读，不写进仓库
# 归类：a 大盘  s 标普 11 个板块  i 更细的行业
ETF = {'SPY': ('0000884394', '标普 500', 'S&P 500', 'a'), 'QQQ': ('S000101292', '纳斯达克 100', 'Nasdaq-100', 'a'),
       'XLK': ('S000006415', '信息技术', 'Technology', 's'), 'XLC': ('S000062095', '通信服务', 'Communication services', 's'), 'XLY': ('S000006408', '非必需消费', 'Consumer discretionary', 's'),
       'XLP': ('S000006409', '必需消费', 'Consumer staples', 's'), 'XLV': ('S000006412', '医疗保健', 'Health care', 's'), 'XLF': ('S000006411', '金融', 'Financials', 's'),
       'XLI': ('S000006413', '工业', 'Industrials', 's'), 'XLE': ('S000006410', '能源', 'Energy', 's'), 'XLB': ('S000006414', '原材料', 'Materials', 's'),
       'XLU': ('S000006416', '公用事业', 'Utilities', 's'), 'XLRE': ('S000051152', '房地产', 'Real estate', 's'),
       'SMH': ('S000034411', '半导体', 'Semiconductors', 'i'), 'IGV': ('S000004355', '软件', 'Software', 'i'), 'ITA': ('S000009423', '航空军工', 'Aerospace and defense', 'i'),
       'IBB': ('S000004350', '生物科技', 'Biotech', 'i'), 'KRE': ('S000012325', '地区银行', 'Regional banks', 'i'), 'XRT': ('S000012322', '零售', 'Retail', 'i'),
       'IYT': ('S000004331', '运输', 'Transportation', 'i'), 'XHB': ('S000010019', '房屋建筑', 'Homebuilders', 'i')}

def fetch(u):
    for k in range(5):
        try: time.sleep(.2); return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60).read().decode('utf8', 'replace')
        except Exception as e: err = e; time.sleep(3 * (k + 1))
    raise err

def main():
    p = os.path.join(HERE, 'etf.json'); old = json.load(open(p, encoding='utf8')) if os.path.exists(p) else {}; out = {}
    for t, (sid, zh, en, kind) in ETF.items():
        try:
            a = fetch(f'https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={sid}&type=NPORT-P&count=10&output=atom')
            url = re.sub(r'/[^/]*-index\.htm', '/primary_doc.xml', re.findall(r'<filing-href>(.*?)</', a)[0]); filed = re.findall(r'<filing-date>(.*?)</', a)[0]
            if old.get(t, {}).get('url') == url: out[t] = {**old[t], 'zh': zh, 'en': en, 'kind': kind}; continue
            x = fetch(url); one = lambda k, s: html.unescape((re.findall(rf'<(?:\w+:)?{k}>([^<]*)<', s) or [''])[0]); h = {}
            for s in re.findall(r'<(?:\w+:)?invstOrSec>(.*?)</(?:\w+:)?invstOrSec>', x, re.S):
                if one('assetCat', s) != 'EC' or one('payoffProfile', s) != 'Long': continue      # 只要股票，不要现金、期货
                c = one('cusip', s); n, v = float(one('balance', s)), float(one('valUSD', s)); b = h.setdefault(c + one('name', s)[:4], [one('name', s) if one('title', s) in ('', 'N/A') else one('title', s), 0, 0]); b[1] += n; b[2] += v
            total = float(one('netAssets', x)); a = sorted(([k[0], round(k[1]), round(k[2])] for k in h.values() if k[2] > 0), key=lambda z: -z[2])
            if sum(z[2] for z in a) < .9 * total: raise ValueError('股票合计不到净资产的九成')
            out[t] = dict(zh=zh, en=en, kind=kind, date=one('repPdDate', x), filed=filed, url=url, name=one('seriesName', x), h=a)
            print(t, out[t]['name'], out[t]['date'], len(a), round(sum(z[2] for z in a) / total, 3))
        except Exception as e:
            print('没取到', t, repr(e)[:120])
            if t in old: out[t] = old[t]
    with open(p, 'w', encoding='utf8', newline='\n') as f: f.write('{\n' + ',\n'.join(json.dumps(t) + ':' + json.dumps(v, ensure_ascii=False, separators=(',', ':')) for t, v in out.items()) + '\n}\n')

if __name__ == '__main__': main()
