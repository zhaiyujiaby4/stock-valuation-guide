"""从公司的业绩公告里抄“调整后”每股盈利，写进 adjauto.js。财报季过后手动跑一次：

  python3 adj_find.py --rel 公告文件夹 --cache 行情缓存文件夹

公告文件夹里每份公告一个文件，名字是 代码_提交日期.txt.gz（已转成纯文字，第一行“@@ 网址”），每家要有最近两年的。
缓存文件夹用 update.py --cache 存下的那个，只拿来查拆股。
每季的数要在公告里至少两处互相对得上（表格、正文、去年同季公告）才收；对不上的不收，网页上就仍用本站口径。
adjusted.js 里人工核过的优先，这里不覆盖。公司出新财报后，旧的数在网页上自动失效。"""
import os,gzip,re,json,argparse,collections,csv,datetime as D
from concurrent.futures import ProcessPoolExecutor
_a=argparse.ArgumentParser();_a.add_argument('--rel',required=True);_a.add_argument('--cache',required=True);_a=_a.parse_args()
R=os.path.join(_a.rel,'');C2=_a.cache
def js(p,k):
    s=open(p,encoding='utf8').read();s=s[s.index(k)+len(k):];return json.JSONDecoder().raw_decode(s.lstrip())[0]
A0=r'(?:non[- ]?gaap|adjusted|adj\.|\bcore\b(?! ?(?:deposit|loan))|operating(?= (?:earnings|income|eps|net))|normalized|as adjusted|comparable|on-?going|underlying|excluding (?:special|certain|specified|items|amort)[a-z ]*|before (?:special|certain)[a-z ]*)'
S0=r'(?:per (?:basic and |fully )?(?:diluted )?(?:class a )?(?:common |ordinary |american depositary )?(?:share|ads|unit)s?|\beps\b)'
FN=r'(?:\s*[\(\[][^()\[\]]{1,60}[\)\]]|(?!(?<!non-)(?<!non )(?<!non)gaap)[^\d$().;•]|(?<=[a-z,])\d(?=[ :])){0,70}?'
VAL=r'\(?-?\s?\$?\s?\(?-?\s?\d{1,3}\.\d{2,3}\s?\)?(?![\d%])(?!\s?(?:%|billion|million|x\b))'
SEQ=r'('+VAL+r'(?:'+VAL+r'|\(?-?\d{1,3}(?:\.\d+)?\s?%\)?|\s|\$|\||—|–|nm|n/m|pp|\*)*)'
T1=re.compile(A0+r'(?:(?!(?<!non-)(?<!non )(?<!non)gaap)[^\d$.;•]|\([^)]{1,40}\)){0,70}?'+S0+FN+r'\s*'+SEQ,re.I)
T3=re.compile(S0+r'[^\d$.;•]{0,45}?'+A0+FN+r'\s*'+SEQ,re.I)
T4=re.compile(A0+r'[^\d$.;•]{0,60}?per (?:common )?share\s?:?\s*(?:Basic'+SEQ+r')?Diluted\s*'+SEQ,re.I)
G=r'(?:[^.;•$]|\.(?=\d))'
P1=re.compile(A0+G+r'{0,70}?'+S0+G+r'{0,75}?\$ ?(\d{1,3}\.\d\d)(?!\d)(?! ?(?:billion|million|to |and \$|[-–]))',re.I)
P2=re.compile(A0+r' (?:diluted )?(?:net )?(?:income|earnings|profit)(?:(?!gaap net)[^;•]){0,110}?(?:or|and|,) \$ ?(\d{1,3}\.\d\d)(?: per basic and \$(\d{1,3}\.\d\d))? (?:per|a) (?:diluted |common |fully diluted )*(?:share|ads)',re.I)
P3=re.compile(r'(?:to|was|and|of) \$ ?(\d{1,3}\.\d\d)[^$.;•]{0,40}? on an? (?:adjusted|non-?gaap|core) basis',re.I)
OUTL=re.compile(r'guidance|outlook|expect|forecast|anticipat|project|target|range|at least|raises|impact of|benefit|dividend|book value|cash flow|\bffo\b|funds from|adjustments? (?:to|per)|weighted|growth in|basic(?! and)|discontinued|fiscal year|full[- ]year|year[- ]to[- ]date|(?:six|nine|twelve)[- ]month|for (?:the )?(?:year|20\d\d)|ebitda|constant currency|currency|tangible',re.I)
def vals(s):
    s=re.sub(r'\(?-?\d{1,3}(?:\.\d+)?\s?%\)?',' ',s);out=[]
    if re.search(r'\d\.\d\d\s*(?:to|[-–—])\s*\$?\s*\d+\.\d\d',s): return []
    for m in re.finditer(r'(\(|-)?\s?\$?\s?(\(|-)?\s?(\d{1,3}\.\d{2,3})(?!\d)',s): out.append(-float(m[3]) if m[1] or m[2] else float(m[3]))
    return out
def rows(t):
    x=re.sub(r'\.{4,}',' ',t);x=re.sub(r'[\s\xa0|]+',' ',x);out=[]
    for rx in (T1,T3,T4):
        for m in rx.finditer(x):
            q=m[m.lastindex];lab=x[m.start():m.start(m.lastindex)];pre=x[max(0,m.start()-25):m.start()]
            if OUTL.search(lab if rx is not T4 else lab[:40]) or re.search('expect|guidance|outlook|target|project',x[max(0,m.start()-60):m.start()],re.I): continue
            n=vals(q)
            if len(n)>=2: out.append((lab.strip()[:90],n[:8]))
    return out
GA=re.compile(r'(?<!non-)(?<!non )(?<!non)(?:\bgaap |reported |\bdiluted |\bnet |^)(?:diluted )?(?:net )?(?:income|earnings|loss|\(loss\)|eps|income \(loss\))(?:[^\d$.;•]|\([^)]{1,40}\)){0,50}?(?:per (?:diluted |common |ordinary )*share|\beps\b)?(?:[^\d$.;•]|\([^)]{1,30}\)){0,40}?\s*'+SEQ,re.I)
def gaap(t):
    x=re.sub(r'\.{4,}',' ',t);x=re.sub(r'[\s\xa0|]+',' ',x);C=set()
    for m in GA.finditer(x):
        if re.search(A0,x[max(0,m.start()-22):m.start(1)],re.I): continue
        n=vals(m[1])
        if len(n)>=2: C.add(n[0])
    return C
def prose(t):
    x=re.sub(r'[\s\xa0|]+',' ',t)[:16000];C=collections.Counter()
    for rx in (P1,P2,P3):
        for m in rx.finditer(x):
            if OUTL.search(m[0]) or re.search('expect|guidance|outlook|forecast|full[- ]year|fiscal (?:year )?20|year[- ]to[- ]date|month',x[max(0,m.start()-70):m.start()],re.I): continue
            C[float(m[m.lastindex])]+=1
    return C
def one(a):
    t,end,core,F=a;X=[]
    for f in F:
        s=gzip.open(R+f).read().decode('utf8','ignore');d=f[-17:-7];u=re.search(r'@@ (\S+)',s)
        gs=gaap(s);X.append((d,rows(s),prose(s),u and u[1],bool(re.search(r'(non[- ]?gaap|adjusted|core|operating|normalized)[^.\n]{0,60}(per (diluted |common |ordinary )*share|\beps\b)',s,re.I)),bool(re.search(r'per (diluted |common |ordinary |basic )*share|\beps\b',s,re.I)),gs))
    dd=lambda s:D.date.fromisoformat(s)
    # 最新一季对应的公告
    c=[i for i,x in enumerate(X) if 5<=(dd(x[0])-dd(end)).days<=110 and x[5]]
    if not c: return t,None,'没有最新公告'
    real=[i for i in c if X[i][1] or X[i][2]] or c;i=real[0];Q=[]
    for k in range(4):
        w=dd(X[i][0])-D.timedelta(91*k);z=[j for j in range(len(X)) if abs((dd(X[j][0])-w).days)<=(24 if k<3 else 28)]
        z=[j for j in z if X[j][1] or X[j][2]] or z
        if not z: return t,None,'公告不齐'
        Q.append(min(z,key=lambda j:abs((dd(X[j][0])-w).days)))
    if not any(X[j][4] for j in Q): return t,dict(gaap=1,u=X[i][3],d=X[i][0]),'公告里没有调整后每股盈利'
    VV=[]
    for j in Q:
        d,rs,top,u,*_=X[j];w=dd(d)-D.timedelta(364);old=[y for y in range(len(X)) if abs((dd(X[y][0])-w).days)<=28 and X[y][1]];C={}
        pv=[r[1][0] for y in old for r in X[y][1]]
        for lab,n in rs:
            v=n[0];s=2+(3 if any(abs(p-q)<.0051 for p in n[1:] for q in pv) else 0)+(2 if top[v] or top[abs(v)] and v<0 else 0)-(3 if v in X[j][6] and not top[v] else 0)
            if s>C.get(v,(0,))[0]: C[v]=(s,lab,n[:4])
        ot={abs(p) for r in rs for p in r[1][1:]}|{p for y in old for p in X[y][2]}
        for v,k in top.items():
            if v not in C and -v not in C: C[v]=(1+(k>1)-(v in ot),'正文',[v])
        VV.append((d,C,u))
    return t,dict(q=[[d,sorted([[s,v,l,n] for v,(s,l,n) in C.items()],key=lambda z:-z[0])[:6],u] for d,C,u in VV]),'好'
SP={}
def split(t):
    if t not in SP:
        try: j=json.loads(gzip.open(os.path.join(C2,'m_'+t+'.gz')).read())['chart']['result'][0].get('events',{}).get('splits',{})
        except Exception: j={}
        SP[t]=[(str(D.datetime.fromtimestamp(v['date'],D.timezone.utc).date()),v['numerator']/v['denominator']) for v in j.values()]
    return SP[t]
def pick(r,t):
    if not r or 'q' not in r: return None
    R=[]
    for dt,C,u in r['q']:
        k=1
        for sd,z in split(t):
            if sd>dt and .02<z<100: k*=z
        L=[[c[0],c[1]/k,c[2],c[3]] for c in C if not re.search(r'attributable to non|guid',c[2],re.I)]
        if not L: return None
        m=L[0][0];top=sorted([c for c in L if c[0]==m],key=lambda c:abs(c[1]));R.append((dt,top[0],L,u,k))
    # 年报那一季常把全年数排在前面：比另外三季的中位数大出一倍以上，就换成表里合适的单季数；没有就用全年减前三季
    out=[]
    for i,(dt,c,L,u,k) in enumerate(R):
        o=sorted(abs(x[1][1]) for j,x in enumerate(R) if j!=i);md=o[1];s0,v,l,n=c
        if md>.05 and v>2.4*md and o[2]<2.2*md:
            z=[x for x in L if .35*md<x[1]<1.9*md and x[0]>=2]
            if z: s0,v,l,n=z[0];s0=min(s0,5)
            else: return None
        out.append((dt,round(v,4),s0,l,n,u))
    return round(sum(o[1] for o in out),2),min(o[2] for o in out),out
SB=r'(?:stock|share|equity)[- ]based (?:compensation|payment)|(?:stock|equity|share) (?:award )?compensation|(?:stock|equity)-based award'
def sbc(t,dt):
    x=re.sub(r'[\s\xa0|]+',' ',gzip.open(R+t+'_'+dt+'.txt.gz').read().decode('utf8','ignore'));n=0
    # 从账面净利润调到调整后净利润（或每股）的那张表里有没有员工股票这一行
    for m in re.finditer(r'(?:non[- ]?gaap|adjusted|core)[^.;$]{0,30}(?:net income|net earnings|earnings|eps|net \(?loss\)?|income)(?! before)[^.;$]{0,60}?\(?\$? ?\(?\d',x,re.I):
        w=x[max(0,m.start()-1800):m.start()]
        k=max((q.end() for q in re.finditer(r'(?<!non-)(?<!non )(?:gaap |reported |\bas reported|\b)(?:diluted )?(?:net (?:income|loss|earnings|\(loss\))|earnings per|eps)[^.;$]{0,60}?\(?\$? ?\(?\d',w,re.I)),default=None)
        f=[q.start() for q in re.finditer(r'(?<!non-)(?<!non )(?<!non)\bgaap[^.;$]{0,20}(?:net|earnings|eps)|net (?:income|loss|earnings)[^.;$a-z]{0,20}(?:attributable|\(?gaap|\$|\()',w,re.I)]
        if f and re.search(SB,w[f[0]:],re.I) and not re.search('ebitda',w[f[0]:],re.I): n+=1
    return n
if __name__=='__main__':
    db=js('data/now.js','DB=');cols=db['cols'];ie=cols.index('end');I=28
    N={r[0]:r for r in db['now']};GD=js('guide.js','const GD=');cur={r['t'] for r in csv.DictReader(open('companies.csv',encoding='utf-8-sig')) if r['cur']}
    byf=collections.defaultdict(list)
    for f in os.listdir(R):
        if f.endswith('.gz'): byf[re.sub(r'_\d{4}-.*','',f)].append(f)
    T=[(r[0],r[ie],0,sorted(byf[r[0]])) for r in db['now'] if r[0] in byf and r[0] not in cur]      # 用外币公布的不收，汇率会混进来
    with ProcessPoolExecutor(10) as e: d={t:(r,w) for t,r,w in e.map(one,T,chunksize=8)}
    ok={};cc=collections.Counter()
    for t,(r,w) in d.items():
        x=N[t][I];end=N[t][ie]
        if r and r.get('gaap'): ok[t]=[end,None,4,r['u']];cc['只公布财报口径']+=1;continue
        p=pick(r,t)
        if not p or p[1]<5: cc['证据不够']+=1;continue
        v=[o[1] for o in p[2]];sv=sorted(v);gp=p[0]-x[6]
        if v[0]>1.25*v[1]>1.25*1.25*v[2]>0 and p[2][0][0][5:7] in('10','11') and v[0]>2.4*v[2]: cc['抄成累计数']+=1;continue
        if p[1]<7 and (len(set(v))<4 or sv[0]<.25*sv[1]): cc['可疑']+=1;continue
        if sv[3]>2.2*sv[2]+.05 and abs(gp)>.3*max(abs(x[6]),.3): cc['某季特别大']+=1;continue
        n=sbc(t,p[2][0][0]);b=x[1] or 0
        ok[t]=[end,p[0],0 if n and gp>.4*b else 2 if b<=.02 or gp<.4*b else 5,p[2][0][5]];cc['收下']+=1
    A=set(re.findall(r'^"([A-Z.-]+)":\[',open('adjusted.js',encoding='utf8').read(),re.M))
    for t,g in GD.items():      # 公司指引原样就是本站在用的数、当时没有换算过的，不用再折
        if t in N and t not in A and t not in cur and g['end']==N[t][ie] and not g.get('k') and g.get('a'):
            a,s=g['a'][0],g['x'][0][0]
            if f"{a[2]:.2f}" in s and f"{a[3]:.2f}" in s and not any('每季减去' in z[0] or '每季加' in z[0] for z in g['x']): ok[t]=[g['end'],None,6,g['u']]
    with open('adjauto.js','w',encoding='utf8',newline='\n') as f:
        f.write('// 程序从最近四份业绩公告里抄的“调整后”每股盈利合计，只收公告里至少两处互相对得上的；人工核过的在 adjusted.js，以那边为准。\n// 依次是：截止日、四季合计（null 表示不用换算）、口径（0 不扣员工股票，2 已扣掉或影响很小，4 公司只公布财报口径，5 高出一截但没认出员工股票这一项，6 指引和本站口径差不多）、最新公告。由 adj_find.py 生成\nconst ADJA={\n'+',\n'.join(json.dumps(t)+':'+json.dumps(v) for t,v in sorted(ok.items()))+'\n};\n')
    print(dict(cc),'写进 adjauto.js',len(ok))
