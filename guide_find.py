"""财报季自动找新指引。每周跟在 update.py 后面跑，只列清单，不改网站上的数。
哪些公司要更新：发了新的业绩公告（8-K 第 2.02 项），而本站用的指引（guide.js）或逐家预测（forecast.js）还是上一次的。
每家附上公告链接和从公告里认出来的“每股盈利预计 a 到 b”，写进 data/guide_todo.csv。这些只是线索：
2026 年 12 月试过：把日期往回拨，抽 70 家有指引的公司，69 家的新公告都找到了，其中 51 家的指引数字自动认对，其余认不出或认错。必须人看过公告才能放上网站。
用法：python guide_find.py            联网
      python guide_find.py --cache 目录  优先用目录里已下载的
"""
import re, os, csv, html, json, datetime as D
from concurrent.futures import ThreadPoolExecutor
import update as U

PER = re.compile(r'per (diluted |common |basic |ordinary |american )*(share|unit)|\bD?EPS\b|\bA?FFOA?\b', re.I)
GUID = re.compile(r'guidance|outlook|expect|anticipat|forecast|project(s|ed|ion)\b|target|estimate|reaffirm|reiterat', re.I)
PAIR = re.compile(r'(?<![\d.,])~?\(?(\d{1,3}\.\d{1,3})\)?((?:\s|\||\$|~|per (?:diluted |common )*share|to|and|through|[-–—−])+)\(?(\d{1,3}\.\d{1,3})(?![\d%]| ?%| ?(?:billion|million|x\b))', re.I)
PLUS = re.compile(r'(\d{1,3}\.\d{1,3})[^.%]{0,40}?(?:\+ ?/ ?[-–−]|±|plus or minus)[\s|$]*(\d{0,2}\.\d{1,3})', re.I)
ONE = re.compile(r'(?:at least|greater than|more than|above|approximately|about|around|~|roughly|or better|to be|of) ?\$ ?(\d{1,3}\.\d{1,3})(?![\d%]| ?%| ?(?:billion|million|[BM]\b)|[\s|$]*(?:to|[-–—−])[\s|$]*\d)', re.I)
def hints(text, near=None):
    """业绩公告里像“每股盈利预计 a 到 b”的地方，按像不像排好：[低, 高, 分数, 原文]。只当线索，要人看过才用"""
    x = re.sub(r'\s+', ' ', re.sub('[\u200b\xa0]', ' ', text)); out = {}
    for n, rx in enumerate((PAIR, PLUS, ONE)):
        for m in rx.finditer(x):
            a = float(m[1]); b = a if n == 2 else float(m[3] if n == 0 else m[2])
            if n == 1: a, b = a - b, a + b
            if not 0 < a <= b <= max(1.7 * a, a + .3) or n < 2 and a == b: continue
            w = x[max(0, m.start() - 130):m.start()]; far = x[max(0, m.start() - 900):m.start()]; y = [z for z in PER.finditer(w)]
            if not y and not PER.match(x[m.end():m.end() + 30].strip()) and not PER.search(x[m.end():m.end() + 30]): continue
            loose = n == 0 and not re.search('to|and|through|[-–—−]', m[2], re.I)      # 表格里相邻两格，没有“到”字
            if n == 2 and not GUID.search(w): continue
            s = 2 * bool(GUID.search(w)) + bool(GUID.search(far)) + bool(re.search(r'full[- ]year|fiscal|\bFY|20\d\d|annual', w, re.I)) + 2 * (not loose) + 2 * bool(y and len(w) - y[-1].end() < 45) - bool(re.search('previous|prior|compared (to|with)', w[-60:], re.I)) - 2 * bool(re.search('per share data|months ended|quarters? ended', w, re.I))
            if near: s += 2 * (.6 < (a + b) / 2 / near < 1.7)
            k = (round(a, 3), round(b, 3))
            if k not in out or s > out[k][0]: out[k] = (s, x[max(0, m.start() - 150):m.end() + 30].strip())
    return [[*k, *v] for k, v in sorted(out.items(), key=lambda z: -z[1][0])]

def plain(b):
    s = re.sub(r'(?is)<(script|style|ix:header).*?</\1>', ' ', b); s = re.sub(r'(?i)</t[dh]>', ' | ', s); s = re.sub(r'(?i)</?(tr|p|div|br|h\d|li)[^>]*>', '\n', s)
    return html.unescape(re.sub(r'<[^>]+>', '', s))

def release(cik, since):
    """since 之后最近一次业绩公告：(公告日, 目录, [(链接, 全文)])。没有就返回 None"""
    q = U.cached(f'g_{cik}', lambda: U.fetch(f'https://data.sec.gov/submissions/CIK{cik:010d}.json', U.SEC_UA, .13))['filings']['recent']
    n = next((n for n, f in enumerate(q['form']) if f == '8-K' and '2.02' in q['items'][n] and q['filingDate'][n] > since), None)
    if n is None: return None
    acc = q['accessionNumber'][n].replace('-', ''); base = f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/'
    names = [z['name'] for z in U.cached(f'gi_{acc}', lambda: U.fetch(base + 'index.json', U.SEC_UA, .13))['directory']['item']]
    out = []
    for x in names:
        if not x.lower().endswith(('.htm', '.html')) or 'index' in x or re.match(r'R\d+\.htm', x) or x == q['primaryDocument'][n]: continue
        t = plain(U.cached(f'gt_{acc}_{x}', lambda: U.fetch(base + x, U.SEC_UA, .13, raw=True).decode('utf8', 'replace')))
        if len(t) > 400: out.append((base + x, t[:400000]))
    return q['filingDate'][n], base, out

def main():
    db = U.get('now.js'); info = db['co']; cik = {v['ticker']: v['cik_str'] for v in U.cached('tickers', lambda: U.fetch('https://www.sec.gov/files/company_tickers.json', U.SEC_UA)).values()}
    s = open(os.path.join(U.HERE, 'forecast.js'), encoding='utf-8').read(); s = s[s.index('const FC=') + 9:]; fc = json.JSONDecoder().raw_decode(s)[0]
    ago = lambda d, n: str(D.date.fromisoformat(d) - D.timedelta(n))
    own = {c['t']: c['cik'] for c in csv.DictReader(open(os.path.join(U.HERE, 'companies.csv'), encoding='utf-8-sig'))}
    def one(r):
        t, end, g = r[0], r[2], U.GUIDE.get(r[0]); k = int(own.get(t) or cik.get(t) or 0)
        if not k: return None
        # 上次看到哪天：有指引的看指引的公告日；没有的，按上次整理指引的日子算
        last = g['d'] if g else SEEN
        if D.date.today() < D.date.fromisoformat(last) + D.timedelta(45 if g else 0): return None
        try: z = release(k, ago(last, -20) if g else last)
        except Exception as e: return [t, '公告没取到', repr(e)[:80]]
        if not z: return None
        d, base, docs = z; near = r[15] if r[15] and r[6] == 'E' else None; near = near and near * (1 if near > 0 else 0) or None
        H = {}
        for u, x in docs:
            for a, b, p, q in hints(x, near):
                if p >= 5 and p > H.get((a, b), (0,))[0]: H[a, b] = (p, q, u)
        H = sorted(H.items(), key=lambda z: -z[1][0])[:4]
        if not g and t not in fc['c'] and (not H or H[0][1][0] < 8): return None      # 以前没有指引、这次也不像有的
        why = '指引过期' if g else '逐家预测过期' if t in fc['c'] else '可能新给了指引'
        if t in fc['c'] and g: why += '，逐家预测也要重做'
        return [info[t][0] or info[t][1], t, why, d, last if g else '', re.sub('<[^>]+>', '', g['x'][0][0]) if g else ''] + [x for (a, b), (p, q, u) in (H + [(('', ''), ('', '', ''))] * 4)[:4] for x in (f'{a:g} 到 {b:g}' if a != '' and a != b else f'{a:g}' if a != '' else '', q)] + [base]
    SEEN = max(g['d'] for g in U.GUIDE.values())
    with ThreadPoolExecutor(6) as ex: R = [x for x in ex.map(one, db['now']) if x]
    bad = [x for x in R if len(x) == 3]; R = [x for x in R if len(x) > 3]      # 名单本来就按市值从大到小
    head = ['公司', '代码', '原因', '新公告日', '上次用的公告日', '上次的指引'] + [x for i in '1234' for x in (f'线索{i}', f'原文{i}')] + ['新公告']
    with open(os.path.join(U.HERE, 'data', 'guide_todo.csv'), 'w', newline='', encoding='utf-8-sig') as f: csv.writer(f, lineterminator='\n').writerows([head] + R)
    U.tell('出了新业绩公告、指引要更新的（线索在 data/guide_todo.csv）', [f'{x[1]}（{x[3]}，{x[6] or "没认出数字"}）' for x in R])
    if bad: U.tell('公告没取到、下周再试的', [x[0] for x in bad])
    print('指引清单', len(R), '家，取不到', len(bad), '家')

if __name__ == '__main__':
    main()
