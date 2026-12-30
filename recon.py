"""自动对账。每周跟在 update.py 后面跑，只列清单，不改网站上的数。
一、逐家预测里的“过去一年盈利”，和本站过去四季的盈利，差 2% 以上、又没在 forecast.js 的 FW 里写原因的。
二、公司自己“调整后”的盈利，反而比本站低 3% 以上的：可能有一次性收益没去掉，也可能是数字抄错。
三、季报要靠人工抄的海外公司里，过去四季的一次性项目还没人对照公告核过的。程序自动识别不了这些公司。
用法：python recon.py
Copyright (c) 2026 zhaiyujiaby4. All rights reserved.
"""
import json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
# 看过公告、确实是算法不同的，不再列出。公司出新财报后重新列
SEEN = {'GE': '2026-09-30', 'WMB': '2026-09-30', 'RGA': '2026-09-30', 'RNR': '2026-09-30', 'RGLD': '2026-09-30'}      # 养老金和保险业务；衍生品未实现盈亏；投资损益算法；同前；股票涨跌算法

def js(name, var):
    s = open(os.path.join(HERE, name), encoding='utf-8').read(); m = re.search(r'\b' + var + r'\s*=\s*(?=[\[{])', s); b = s[m.end():]
    try: return json.JSONDecoder().raw_decode(b)[0]
    except ValueError: return {k: json.loads(v) for k, v in re.findall(r'"([A-Z.\-]+)":\s*(\[[^\]]*\])', b[:b.find('};')])}      # 末尾多逗号、每家一行的

def main():
    D = js('data/now.js', 'DB'); n = len(D['cols']); I = {k: i for i, k in enumerate(D['cols'])}; X = {r[0]: r for r in D['now']}; nm = lambda t: f"{D['co'][t][0] or D['co'][t][1]}（{t}）"
    FC, FW, ADJ, ADJA, GD, GO = js('forecast.js', 'FC')['c'], js('forecast.js', 'FW'), js('adjusted.js', 'ADJ'), js('adjauto.js', 'ADJA'), js('guide.js', 'GD'), js('guide.js', 'GO')
    done = json.load(open(os.path.join(HERE, 'checked.json'), encoding='utf-8')); A, B = [], []
    for t, f in FC.items():
        r = X.get(t); own = r and r[n + 4][6]
        if not own or r[I['end']] not in f['end'] or t in FW: continue
        if abs(f['past'] / own - 1) > .02: A.append(f"- {nm(t)}：预测按 {f['past']:.2f}，本站过去四季是 {own:.2f}")
    for t, r in X.items():
        end = r[I['end']]; a = ADJ.get(t); a = a if a and a[0] >= end else ADJA.get(t)
        if not a or a[0] < end or a[1] is None or r[n + 4][6] is None: continue
        k = a[2] if len(a) > 2 and isinstance(a[2], int) else 0
        if k in (1, 3) or SEEN.get(t, '') >= end or D['co'][t][2] == '房地产信托': continue
        g = GO.get(t); o = g[1] if g and g[0] >= end else GD[t].get('o') or 0 if t in GD and GD[t]['end'] >= end else 0; d = a[1] - o - r[n + 4][6]
        if d < 0 and -d > .03 * max(abs(a[1]), .5): B.append(f"- {nm(t)}：公司 {a[1] - o:.2f}，本站 {r[n + 4][6]:.2f}")
    OT = js('onetime.js', 'OT'); C = [nm(t) for t in X if D['co'][t][3] > 1 and done.get(t, '') < X[t][I['end']] and not any(z[0] == X[t][I['end']] for z in OT.get(t, []))]
    print('## 自动对账\n'); print(f'### 逐家预测和过去四季差 2% 以上、还没写原因的：{len(A)} 家\n' + '\n'.join(A)); print(f'\n### 公司调整后盈利比本站还低的：{len(B)} 家\n' + '\n'.join(B)); print(f'\n### 海外公司最近一季还没核过一次性项目的：{len(C)} 家\n' + '、'.join(C[:80]) + ('……' if len(C) > 80 else ''))

if __name__ == '__main__': main()
