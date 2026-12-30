"""自动标出新业绩公告里的一次性项目。每周跟在 guide_find.py 后面跑，只列清单，不改网站上的数。
看最近三周出了新财报的公司，在业绩公告里找：关税退款、收购在研药、资产或业务出售、提前还债、官司和解、保险赔款、税务准备释放、精算复核。
能认出金额、折成每股占过去一年盈利 3% 以上、而 onetime.js 里那一季还没有同类项目的，写进 data/once_todo.csv，附原句和公告链接。
这些只是线索：金额可能是税前的、累计的、去年的，或者公司已经剔除了。人看过公告，要剔的写进 onetime.js，不用剔的把“代码: 财报截止日”写进 once_done.json，就不再列。
用法：python once_find.py            联网
      python once_find.py --cache 目录  优先用目录里已下载的
"""
import re, os, csv, datetime as D
from concurrent.futures import ThreadPoolExecutor
import update as U
import guide_find as G

# 名称、公告里的说法、onetime.js 里算同一类的说法
KIND = [
    ('关税退款', r'tariff[- ](?:refund|recover(?:y|ies))|refunds? (?:of|from|for|related to) (?:[\w\'’,()-]+ ){0,8}tariff|IEEPA[^.|]{0,80}(?:refund|recover|benefit)|(?:refund|recover)[^.|]{0,60}IEEPA', '关税|退税|公司列'),
    ('收购在研药', r'acquired in-process research|acquired IPR ?& ?D|\bIPR ?& ?D (?:charge|expense|milestone)|in-process research (?:and|&) development', '在研|研发'),
    ('资产或业务出售', r'gains? (?:on|from|related to) (?:the )?(?:[\w\'’,-]+ ){0,6}?(?:sales?|disposals?|divestitures?|disposition|deconsolidation)\b|(?:sale|divestiture)[^.|]{0,60}resulted in (?:a|an) (?:[\w-]+ ){0,3}gain', '售|出表|处置|资产|投资|重估'),
    ('提前还债', r'(?:gain|loss|benefit)s?/?\(?(?:gain|loss)?\)? (?:on|from) (?:the )?(?:early )?(?:debt )?(?:extinguishment|retirement|prepayment|repurchase of debt)', '债'),
    ('官司和解或获赔', r'(?:litigation|legal|lawsuit|patent|arbitration|interchange)[^.|]{0,40}(?:settlement|judgment|award)|settlement (?:gain|income|benefit|charge)', '诉|官司|和解|赔|法律|监管|仲裁'),
    ('保险赔款', r'insurance (?:recover|proceeds|settlement|reimbursement)', '保险|赔'),
    ('税务准备或税务一次性收益', r'(?:release|reversal|reduction)[^.|]{0,50}(?:valuation allowance|tax reserve|uncertain tax)|valuation allowance (?:release|reversal)|(?:discrete|one-time|non-?recurring) (?:income )?tax (?:benefit|item|gain)', '税'),
    ('精算复核', r'actuarial (?:assumption )?review|assumption (?:review|update)', '精算|假设'),
]
KIND = [(a, re.compile(b, re.I), re.compile(c)) for a, b, c in KIND]
AMT = re.compile(r'\$ ?\(?([\d,]+(?:\.\d+)?)\)? ?(million|billion|[MB]\b)', re.I)
PS = re.compile(r'\$ ?\(?(\d{0,2}\.\d\d)\)?(?: of| net| after-tax| tax| benefit| gain| charge| or)*(?: in| to| on)?(?: \w+){0,2}? ?(?:per (?:diluted )?(?:common )?share|a share|(?:diluted )?EPS|earnings per)|(?:EPS|per share)[^.|$]{0,50}\$ ?\(?(\d{0,2}\.\d\d)', re.I)

BAD = re.compile(r'includ|exclud|baseline|guidance|outlook', re.I)
LOAN = re.compile(r'(?:sales? of|on) (?:[\w-]+ )?(?:loans?|mortgage|securities)', re.I)

def scan(text, shares, year, now=None, skip=()):
    """一份公告里的一次性项目：{类别: (每股大约多少, 占全年盈利几成, 原句)}。金额取离说法最近的一个，总额按 21% 的税折成每股"""
    x = re.sub(r'\s+', ' ', re.sub('[\u200b\xa0]', ' ', text)); out = {}
    for name, rx, _ in KIND:
        if name in skip: continue
        for m in rx.finditer(x):
            a = max(x.rfind('. ', 0, m.start()) + 2, m.start() - 160); b = x.find('. ', m.end()); b = min(b if b > 0 else len(x), m.end() + 160); w = x[a:b]; p, q = m.start() - a, m.end() - a; c = []
            if now and (y := set(re.findall(r'\b20[12]\d\b', w))) and max(y) < now or LOAN.search(w[p:q + 20]): continue      # 只说往年的、日常卖贷款的不算
            far = lambda z: BAD.search(w[z.end():p]) if z.end() <= p else re.search(r'^ ?(?:to|-|–|—) ?\$|adjusted|guidance', w[z.end():z.end() + 5] + ' ' + w[q:z.start()], re.I)      # “每股 6.34，其中包括退税”，前面那个是总数，不是退税
            for z in PS.finditer(w):
                if not far(z): c.append((max(p - z.end(), z.start() - q, 0) - 40, float(z[1] or z[2])))      # 写明每股的优先
            for z in AMT.finditer(w):
                if far(z): continue
                v = float(z[1].replace(',', '')) * (1000 if z[2][0] in 'bB' else 1)
                if shares: c.append((max(p - z.end(), z.start() - q, 0), v * .79 / shares))
            if not c: continue
            v = min(c)[1]; r = v / max(abs(year), .5)
            if .03 <= r < 5 and (name not in out or r > out[name][1]): out[name] = (round(v, 2), r, w.strip()[:420])
    return out

PAST = re.compile(r'(?:six|nine|twelve) months|year[- ]to[- ]date|\b(?:26|39|52) weeks|(?:first|second|third) quarter|full[- ]year|fiscal (?:year )?20', re.I)
def known(t, end, rx, s):
    """本站这一季已经记过同类项目；或者原句说的是累计数、前几季的事，而前几季已经记过"""
    g = [U.gap(z[0], end) for z in U.ONCE.get(t, []) if rx.search(z[2])]; return any(abs(x) < 20 for x in g) or bool(PAST.search(s)) and any(0 < x < 300 for x in g)

def main():
    db = U.get('now.js'); info = db['co']; I = {k: i for i, k in enumerate(db['cols'])}; n = len(db['cols'])
    cik = {v['ticker']: v['cik_str'] for v in U.cached('tickers', lambda: U.fetch('https://www.sec.gov/files/company_tickers.json', U.SEC_UA)).values()}
    own = {c['t']: c['cik'] for c in csv.DictReader(open(os.path.join(U.HERE, 'companies.csv'), encoding='utf-8-sig'))}
    done = U.load_json('once_done.json') or {}; new = str(D.date.today() - D.timedelta(21))
    def one(r):
        t, end = r[0], r[I['end']]; k = int(str(own.get(t) or '').split('+')[0] or cik.get(t) or 0)
        if not k or r[I['filed']] < new or done.get(t, '') >= end: return None
        try: z = G.release(k, end)
        except Exception as e: return [t, repr(e)[:80]]
        if not z: return None
        cap, ex, p = r[n + 3], r[n + 4], r[I['p']]; H = {}
        for u, x in z[2]:
            for a, v in scan(x, cap and p and cap * 1000 / p, ex[6] or 0, end[:4], ('资产或业务出售',) * (r[I['k']] == 'F') + ('保险赔款',) * (info[t][2] in ('保险', '银行'))).items():
                if a not in H or v[1] > H[a][1]: H[a] = (*v, u)
        return [[info[t][0] or info[t][1], t, end, z[0], a, v, f'{100 * q:.0f}%', s, u] for a, (v, q, s, u) in H.items() if not known(t, end, next(c for b, _, c in KIND if b == a), s)]
    with ThreadPoolExecutor(6) as ex: R = [x for x in ex.map(one, db['now']) if x]
    bad = [x for x in R if not isinstance(x[0], list)]; R = sorted((y for x in R if isinstance(x[0], list) for y in x), key=lambda y: -float(y[6][:-1]))
    head = ['公司', '代码', '财报截止日', '公告日', '像是哪一类', '每股大约', '占过去一年盈利', '公告原句', '公告']
    with open(os.path.join(U.HERE, 'data', 'once_todo.csv'), 'w', newline='', encoding='utf-8-sig') as f: csv.writer(f, lineterminator='\n').writerows([head] + R)
    U.tell('新公告里像有一次性项目、要人看的（原句在 data/once_todo.csv）', [f'{y[1]}（{y[4]}，约占全年 {y[6]}）' for y in R])
    if bad: U.tell('一次性项目：公告没取到、下周再试的', [x[0] for x in bad])
    print('一次性项目清单', len(R), '条，取不到', len(bad), '家')

if __name__ == '__main__':
    main()
