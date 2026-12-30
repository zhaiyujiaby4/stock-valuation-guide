"""估值数据库更新程序。只用 Python 标准库。
用法：python update.py             联网更新全部公司
      python update.py --cache 目录  优先用目录里已下载的数据，没有的再下载并存进去
      python update.py --rebuild    重写全部历史记录（改了算法时用；平时只补新记录）
公司名单在 companies.csv，加公司在那里加一行。
Copyright (c) 2026 zhaiyujiaby4. All rights reserved.
"""
import json, math, os, re, html, sys, time, gzip, csv, datetime as D, urllib.request, bisect, statistics as st, threading
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
def sec_ua():
    """美国证监会要求程序在请求里写联系邮箱。邮箱不进仓库：GitHub 上从加密变量 SEC_UA 读，本机从仓库外的小文件读，都没有就用占位的"""
    p = os.path.join(HERE, '..', '共识_只在本机', 'SEC联系邮箱.txt')
    return (os.environ.get('SEC_UA') or (open(p, encoding='utf-8').read() if os.path.exists(p) else '')).strip() or 'valuation-tracker admin@example.com'
SEC_UA = sec_ua()
TAX = 0.21             # 一次性损益按 21% 联邦税率折成税后。2018 年以前的税率是 35%
def tax(e): return TAX if e >= '2018-01-01' else .35
WINDOW = 5 * 365       # 跟过去 5 年比
R, YEARS = 0.10, 10    # 想要的年回报、年数
EXIT_PE = 18           # 10 年后的市盈率上限
FAR = 0.65             # 现价不到区间下限的这个比例，说明市场给的倍数早就变了，改用折中区间
G_BOOK = 0.04          # 反推净资产回报率时，净资产每年增长 4%
CACHE = sys.argv[sys.argv.index('--cache') + 1] if '--cache' in sys.argv else None
REBUILD = '--rebuild' in sys.argv

# ---------- 财报科目 ----------
EPS = ['EarningsPerShareDiluted', 'EarningsPerShareBasicAndDiluted', 'DilutedEarningsLossPerShare', 'EarningsPerShareBasic', 'BasicEarningsLossPerShare', 'IncomeLossFromContinuingOperationsPerDilutedShare']
SH = ['WeightedAverageNumberOfDilutedSharesOutstanding', 'WeightedAverageNumberOfShareOutstandingBasicAndDiluted', 'AdjustedWeightedAverageShares', 'WeightedAverageNumberOfSharesOutstandingBasic', 'WeightedAverageShares']
NI = ['NetIncomeLossAvailableToCommonStockholdersDiluted', 'NetIncomeLossAvailableToCommonStockholdersBasic', 'NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent', 'ProfitLoss']
EQ = ['StockholdersEquity', 'EquityAttributableToOwnersOfParent', 'StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest', 'Equity']
PREF = ['PreferredStockValue', 'PreferredStockValueOutstanding', 'PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount', 'PreferredStockIncludingAdditionalPaidInCapital', 'AdditionalPaidInCapitalPreferredStock']
PDOC, LIQ, OEI, PSO, TSO = 'PrefFromDoc', 'PreferredStockLiquidationPreferenceValue', 'OtherEquityInterest', 'PreferredStockSharesOutstanding', 'TemporaryEquitySharesOutstanding'
# 依次是：原文件里读到的账面金额；清算价值；汇丰的永续债（性质同优先股）；优先股股数；本来就不算在股东权益里的优先股股数
# 这些公司的优先股金额在汇总接口里没有或不全，要逐份读财报原文件，结果存在 data/extra/pref
PREFDOC = set('BAC MS PNC STT NTRS VLY WTFC ASB RY TD MET BHF VOYA EQH CRBG ALL AIG COF C KKR AXP BA FOUR GOOGL GOOG DUK T SRE AMH KIM EPR MCHP BRKR HPE MRVL WHR SMCI'.split())
NOPREF = {'JEF'}      # 它的优先股其实等同普通股
GW, GWA = ['Goodwill'], 'IntangibleAssetsAndGoodwill'      # 后一个是商誉和无形资产合在一起报的，只有汇丰这样用
IA = ['IntangibleAssetsNetExcludingGoodwill', 'FiniteLivedIntangibleAssetsNet', 'IntangibleAssetsOtherThanGoodwill']
OCF = ['NetCashProvidedByUsedInOperatingActivities', 'NetCashProvidedByUsedInOperatingActivitiesContinuingOperations', 'CashFlowsFromUsedInOperatingActivities']
REV = ['Revenues', 'RevenueFromContractWithCustomerExcludingAssessedTax', 'RevenueFromContractWithCustomerIncludingAssessedTax', 'SalesRevenueNet', 'RevenuesNetOfInterestExpense', 'RegulatedAndUnregulatedOperatingRevenue', 'RegulatedOperatingRevenue', 'Revenue', 'RevenueFromContractsWithCustomers']
NII, NON = 'InterestIncomeExpenseNet', 'NoninterestIncome'      # 银行的营收 = 净利息 + 其他收入
CSO = 'CommonStockSharesOutstanding'
OUT = 'EntityCommonStockSharesOutstanding'                # 封面上的总股数，实在没有别的才用
DPS = ['DiscontinuedOperationIncomeLossFromDiscontinuedOperationNetOfTaxPerDilutedShare', 'IncomeLossFromDiscontinuedOperationsNetOfTaxPerDilutedShare', 'DiscontinuedOperationIncomeLossFromDiscontinuedOperationNetOfTaxNetOfProvisionPerDilutedShare']
BIZ, DISC = ['GainLossOnSaleOfBusiness'], ['IncomeLossFromDiscontinuedOperationsNetOfTaxAttributableToReportingEntity', 'IncomeLossFromDiscontinuedOperationsNetOfTax']
GWI = ['GoodwillAndIntangibleAssetImpairment', 'GoodwillImpairmentLoss']
SBC = ['ShareBasedCompensation', 'AllocatedShareBasedCompensationExpense', 'AdjustmentsForSharebasedPayments', 'ExpenseFromSharebasedPaymentTransactionsWithEmployees']      # 发给员工的股票
CAPEX = ['PaymentsToAcquirePropertyPlantAndEquipment', 'PaymentsToAcquireProductiveAssets', 'PaymentsToAcquireOilAndGasPropertyAndEquipment', 'PaymentsToAcquireOilAndGasProperty', 'PaymentsToExploreAndDevelopOilAndGasProperties', 'PaymentsForCapitalImprovements',
         'PaymentsToAcquireOtherPropertyPlantAndEquipment', 'PaymentsToAcquireOtherProductiveAssets', 'PaymentsToAcquireMiningAssets', 'PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets', 'PaymentsToAcquireMachineryAndEquipment', 'PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities',
         'PurchaseOfPropertyPlantAndEquipmentIntangibleAssetsOtherThanGoodwillInvestmentPropertyAndOtherNoncurrentAssets']      # 买设备、盖厂房、打井的钱，同一段时间有几个科目就取最大的
PLANE = 'PaymentsForFlightEquipment'      # 达美把飞机和地面设备分开报，要加起来
OTH, GLI, EQS, DEQ = 'OtherNonoperatingIncomeExpense', 'GainLossOnInvestments', 'EquitySecuritiesFvNiGainLoss', 'DebtAndEquitySecuritiesGainLoss'
UNR, UNI, EMD = 'EquitySecuritiesFvNiUnrealizedGainLoss', 'UnrealizedGainLossOnInvestments', 'EquityMethodInvestmentRealizedGainLossOnDisposal'
# 反向合并（会计上以前各年的数换成了另一家的），或者换股合并、新股占合并后四分之一以上的：过去的每股数代表不了现在，一年内不下结论
MERGED = {'VMRK': '2026-08-17', 'SUPN': '2026-11-02', 'KMB': '2026-11-02', 'FOXA': '2026-11-06', 'SWKS': '2026-10-05', 'HZN': '2026-11-13', 'RIG': '2026-12-01'}
# 合并时新发的股数（完成合并的公告）。最近一季在合并前截止的，算市值时加上。SUPN：原 Supernus 58,254,131 股 × 1.5401
# 上市公司只持有一部分份额、其余由原股东直接持有的（Up-C、合伙结构）：全部份额 = 封面上的 A 类 + B 类。每季财报出来核对一次
UNITS = {'QNT': 265816057, 'MAIR': 592051474, 'JAN': 310290776, 'MWH': 202393799, 'JMKE': 317638900}
NEWSH = {'SPCX': ('2026-10-01', 1.106e9), 'SUPN': ('2026-11-02', 89.7e6), 'KMB': ('2026-11-02', 281060840), 'FOXA': ('2026-11-06', 144.5e6), 'SWKS': ('2026-10-05', 85.3e6), 'HZN': ('2026-11-13', 60.2e6),
         'RIG': ('2026-12-01', 1.058e9), 'SYY': ('2026-12-16', 91.5e6)}
SPUN = {'APTV': ('2026-04-01', 1.157)}      # 雅虎漏记的分拆：(日期, 比例)。每 3 股分到 1 股 Versigent，前一天收盘 69.44，Versigent 首日开盘 28.27：69.44 ÷ (69.44 − 28.27 ÷ 3)
AUTO = [EQS, GLI, DEQ, UNI, UNR, EMD]   # 没有人工指定时，取第一个最近一年有数的科目
INV = {**{t: [] for t in 'SR NDSN MMM ORA ETR D AEE DUK SO XEL DTE FE PNW EVRG AEP WEC ES LNT TXNM BX KKR CG GLXY FLR STEP FWONA'.split()},
       # 3M 填的是累计余额不是当季数，福陆的全年数和前三季口径不同，都改按公告逐季剔；奥玛特是每季都有的税收抵免出售；受监管公用事业的核电退役基金涨跌由监管账户抵消、不进利润；
       # 黑石、KKR、凯雷的投资收益有一大半归外部投资人；Galaxy 的主业就是持有数字资产
       'CNP': [], 'BIIB': [],      # 森特波因特有方向相反的挂钩债务，两边都不剔；渤健申报的正负号前后不一
       'MSFT': [GLI, OTH], 'NVDA': [GLI], 'ARM': [GLI], 'GOOGL': [EQS], 'GOOG': [EQS], 'META': [UNR], 'AMZN': [OTH], 'TSLA': [UNI], 'ORCL': [GLI], 'CRM': [GLI], 'AMD': [OTH],
       'INTC': [EQS], 'QCOM': [GLI], 'MU': [UNI], 'AMAT': [GLI], 'NOW': [OTH], 'CSCO': [GLI], 'UBER': [DEQ], 'WMT': [GLI], 'KO': [EQS], 'BKNG': [EQS],
       'MRK': [EQS], 'PFE': [EMD], 'AMGN': [UNI], 'AXP': [EMD],
       **{t: [] for t in 'AAPL AVGO ADBE TXN LRCX NFLX IBM PLTR INTU COST HD MCD NKE SBUX PEP PG DIS LOW TGT LLY JNJ UNH ABBV TMO ABT JPM BAC MA GS CVX COP CAT UPS BA LMT DE RTX UNP T VZ'.split()}}
MANUAL = {'RNR': {'2025-12-31': -497e6}}      # 全年科目把前三季的 4.97 亿多加了一遍，公告写第四季是 1.88 亿
#     # 要并进投资收益一起剔的单笔税前金额：{代码: {季末: 金额}}
IMPFIX = {'JCI': {'2025-03-31': 0}, 'ROK': {'2025-09-30': 0}, 'TSCO': {'2026-09-26': 0}, 'ETSY': {'2025-06-30': 0}, 'IP': {'2025-12-31': 2196e6},      # 前几家填的是去年的数、累计数或税前总额，税后数在 onetime.js；IP 用公告的税后数
          'INTC': {'2025-03-29': 0}, 'JACK': {'2025-07-06': 0}, 'TRIP': {'2026-09-30': 344.5e6}, 'HPE': {'2025-07-31': 0},      # 申报里填了 28 亿商誉减值，公告和利润表里都没有；HPE 同一笔 14 亿减值在第二、三季各填了一次
          'AVTR': {'2025-12-31': 0},      # 减值发生在第三季，第四季的申报重复填了一次
          'VMI': {'2026-06-27': 0}, 'CMI': {'2026-09-30': 0},      # 去年的减值被重复标到今年
          'ALLY': {'2024-12-31': 93e6, '2025-03-31': 241e6},      # 信用卡业务的商誉减值可以抵税，按税后剔
          'BBY': {'2025-02-01': 427e6, '2025-11-01': 155e6},      # 公告写的税后口径（每股 2.02 和 0.73），比税前全额少
          'TTWO': {'2025-03-31': 3.708e9},      # 减值 35.45 亿。亏损那季的每股按较少的股数算，这里折成同一口径，加回后约 -1.02
          'DVA': {'2026-09-30': 28.2e6}}  # 其中 3400 万美元由少数股东承担
# 一次性的税收收益（正）或税费（负），税后金额，都来自公司公告。只核对了最近一年税率明显反常、又靠市盈率下结论的公司
TAXONE = {'QCOM': {'2025-09-28': -5.7e9, '2026-03-29': 5.7e9},      # 递延税资产先减记、后转回
          'IBM': {'2025-09-30': -.3e9, '2025-12-31': 1.468e9},      # 税法变化；税务审计了结
          'COO': {'2021-01-31': 2.0e9, '2026-07-31': 307.2e6},      # 知识产权转到英国；税务审计了结
          'VICR': {'2025-12-31': 27.3e6}}                           # 递延税资产入账
# 利润率和利息。同一段时间有几个科目就取最大的
GROSS, OPER, PRE = ['GrossProfit'], ['OperatingIncomeLoss', 'ProfitLossFromOperatingActivities'], ['IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest', 'IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments', 'ProfitLossBeforeTax']
COST = ['CostOfRevenue', 'CostOfGoodsAndServicesSold', 'CostOfSales']
INTR, PAID = ['InterestExpense', 'InterestExpenseNonoperating', 'InterestExpenseOperating', 'InterestAndDebtExpense', 'InterestExpenseDebt', 'InterestExpenseBorrowings'], ['InterestPaidNet', 'InterestPaid', 'InterestPaidClassifiedAsOperatingActivities']
HOME, COSTS, NETI, TAXES = ['RealEstateInventoryCapitalizedInterestCostsIncurred', 'InterestCostsIncurred'], ['FinanceCosts'], ['InterestIncomeExpenseNonoperatingNet', 'InterestIncomeExpenseNet'], ['IncomeTaxExpenseBenefit']      # 房屋建筑商的利息大多计入房子的成本；外国公司的财务费用；只公布利息收支净额的
ARM = set('F GM TM HMC DE CAT PCAR CNH HOG KMX IBM DELL HPE'.split())      # 借款里有一大块是旗下贷款、租赁业务借来再放出去的
DATA = set('SPGI MCO MSCI FDS MORN MSTR HUT RIOT WULF CIFR MARA CLSK'.split())      # 分在金融服务里，但不靠借钱放贷赚钱，照样列借款
OWED = ['LongTermDebt', 'LongTermDebtNoncurrent', 'LongTermDebtAndCapitalLeaseObligations', 'DebtInstrumentCarryingAmount', 'ConvertibleDebtNoncurrent', 'LongtermBorrowings']      # 表上没单列借款时，看附注里有没有
# 各行业要看的经营数据，只列事实，不参与下结论
RND, INVT, RPO = ['ResearchAndDevelopmentExpense', 'ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost', 'ResearchAndDevelopmentExpenseSoftwareExcludingAcquiredInProcessCost'], ['InventoryNet', 'InventoryNetOfAllowancesCustomerAdvancesAndProgressBillings', 'InventoryRealEstate', 'Inventories'], ['RevenueRemainingPerformanceObligation']
NIE, PROV = ['NoninterestExpense'], ['FinancingReceivableExcludingAccruedInterestCreditLossExpenseReversal', 'ProvisionForLoanLeaseAndOtherLosses', 'ProvisionForLoanLossesExpensed']
PREM, CLAIM = ['PremiumsEarnedNet'], ['PolicyholderBenefitsAndClaimsIncurredNet']
ALL_TAGS = set(RND + INVT + RPO + NIE + PROV + PREM + CLAIM + OWED + ['LongTermDebtCurrent', 'LongTermDebtAndCapitalLeaseObligationsCurrent'] + GROSS + OPER + PRE + COST + INTR + PAID + HOME + COSTS + NETI + TAXES + EPS + SH + NI + EQ + PREF + GW + IA + OCF + REV + BIZ + DISC + GWI + DPS + AUTO + SBC + CAPEX + [PLANE, OTH, NII, NON, OUT, CSO, LIQ, OEI, PSO, TSO, GWA])
FORMS = ('10-Q', '10-K', '20-F', '40-F', '6-K')

# ---------- 口径 ----------
# E 市盈率  B 市净率  C 市现率（股价÷营运现金流）  S 市销率  F 股价÷营运资金（房地产信托，只用在最新一期）。前面的不能用才轮到后面
UPC = set('BROS CRGY EE FOUR HESM KNTK LB MGY PR RPRX RRR SEI SYM VNOM YOU'.split())
FIN = ('银行', '保险', '金融服务')
def chain(kind, group):
    if group == '银行': return 'B'
    if group == '房地产信托': return kind
    if group in FIN: return 'BE' if kind == 'B' else 'EB'
    return {'E': 'ECS', 'B': 'BES', 'C': 'CBS'}[kind]

# ---------- 下载 ----------
_lock, _next = threading.Lock(), {}
def fetch(url, ua, every=0.0, raw=False):
    err = None
    for k in range(5):
        host = url.split('/')[2]
        with _lock:
            now = time.time(); at = max(now, _next.get(host, 0)); _next[host] = at + every
        if at > now: time.sleep(at - now)
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': ua, 'Accept-Encoding': 'gzip'}), timeout=60).read()
            b = gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b
            return b if raw else json.loads(b)
        except Exception as e:
            err = e
            if '404' in str(e): break
            time.sleep(4 * (k + 1))
    raise RuntimeError(f'{url}: {err}')

def cached(name, get):
    p = CACHE and os.path.join(CACHE, name + '.gz')
    if p and os.path.exists(p): return json.loads(gzip.open(p).read())
    d = get()
    if p: gzip.open(p, 'wb').write(json.dumps(d).encode())
    return d

def slim(d):
    """只留用得到的科目"""
    out = {}
    for ns in ('us-gaap', 'ifrs-full', 'dei'):
        for tag, v in d.get('facts', {}).get(ns, {}).items():
            if tag not in ALL_TAGS: continue
            for unit, a in v['units'].items():
                out.setdefault(tag, {}).setdefault(unit, []).extend([x.get('start', ''), x['end'], x['val'], x['filed']] for x in a if x.get('form', '').startswith(FORMS))
    acc = [(x['end'], x['filed'], x['accn']) for ns in ('us-gaap', 'ifrs-full') for tag in ('Assets', 'StockholdersEquity', 'Equity') for a in d.get('facts', {}).get(ns, {}).get(tag, {}).get('units', {}).values() for x in a if x.get('form') in FORMS]
    yr = {}      # 每份年报的财年末：年报里时间跨度满一年的数，最晚的那个截止日
    for ns in ('us-gaap', 'ifrs-full'):
        for tag in NI + OCF + REV:
            for a in d.get('facts', {}).get(ns, {}).get(tag, {}).get('units', {}).values():
                for x in a:
                    if x.get('form') in ('10-K', '10-K/A', '10-KT', '20-F', '40-F') and x.get('start') and 350 < gap(x['start'], x['end']) < 380: yr[x['accn']] = max(yr.get(x['accn'], ('', '')), (x['end'], x['filed']))
    if yr: out['_fy'] = {'x': [['', e, 0, f] for e, f in sorted(set(yr.values()))]}
    if acc:      # 最近一期是哪份财报，读资产负债表原表要用
        e = max(acc)[0]; f, n = min((f, n) for z, f, n in acc if z == e); out['_acc'] = {str(int(d['cik'])): [['', e, n, f]]}
    return out

# 有多类股票时取哪一类的每股数据
PICK = ['EquivalentClassBMember', 'CommonClassAMember', 'CommonStockMember', 'OrdinarySharesMember', 'VotingCommonStockMember']

def instance(xml, filed):
    """从一份财报原文件里取数。汇总接口漏掉的季度、按股票类别披露的每股数据靠它补"""
    cur = {}
    for m in re.finditer(r'<(?:\w+:)?unit\s[^>]*?id="([^"]+)"[^>]*>(.*?)</(?:\w+:)?unit>', xml, re.S):
        a = re.findall(r'measure>\s*(?:\w+:)?([\w-]+)\s*<', m[2]); cur[m[1]] = '/'.join(a[:2])
    ctx = {}
    for m in re.finditer(r'<(?:\w+:)?context\s[^>]*?id="([^"]+)"[^>]*>(.*?)</(?:\w+:)?context>', xml, re.S):
        dim = re.findall(r'dimension="([^"]+)"\s*>\s*([^<\s]+)', m[2])
        if len(dim) > 1 or (dim and not dim[0][0].endswith(('StatementClassOfStockAxis', 'ClassesOfShareCapitalAxis'))) or 'typedMember' in m[2]: continue
        g = lambda k: (re.findall(k + r'>\s*([\d-]{10})', m[2]) or [''])[0]
        ctx[m[1]] = (g('startDate'), g('endDate') or g('instant'), dim[0][1].split(':')[1] if dim else '')
    got = {}
    for m in re.finditer(r'<(?:us-gaap|ifrs-full|dei):(\w+)\s([^>]*)>([^<]+)</', xml):
        if m[1] not in ALL_TAGS: continue
        c = re.search(r'contextRef="([^"]+)"', m[2]); u = re.search(r'unitRef="([^"]+)"', m[2])
        if not c or not u or c[1] not in ctx: continue
        s, e, k = ctx[c[1]]
        if k and m[1] not in EPS + SH + [OUT]: continue
        got.setdefault((m[1], cur.get(u[1], ''), s, e), {})[k] = float(m[3])
    out = []
    for (tag, unit, s, e), v in got.items():
        k = '' if '' in v else next((x for x in PICK if x in v), None) or next((x for x in v if not re.search('Prefer|ClassB|ClassC|Depositary|^Nonvoting', x)), None)
        if k is not None: out.append([tag, unit, s, e, v[k], filed])
    return out

def supplement(t, cik, after):
    """逐份读 after 之后的财报原文件，结果存进 data/extra，下次不再重读"""
    p = os.path.join(HERE, 'data', 'extra', f'{t}.json')
    d = json.load(open(p)) if os.path.exists(p) else {'seen': [], 'facts': []}
    r = fetch(f'https://data.sec.gov/submissions/CIK{cik:010d}.json', SEC_UA, .13)
    lists = [r['filings']['recent']]
    if after < '2022' : lists += [fetch('https://data.sec.gov/submissions/' + f['name'], SEC_UA, .13) for f in r['filings']['files'] if f['filingTo'] > '2019-06']
    new = 0
    for q in lists:
        for i, form in enumerate(q['form']):
            acc = q['accessionNumber'][i]
            if form not in ('10-Q', '10-K', '20-F', '40-F') or not q['isInlineXBRL'][i] or q['reportDate'][i] <= after or acc in d['seen']: continue
            u = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{q['primaryDocument'][i].rsplit('.', 1)[0]}_htm.xml"
            try: x = fetch(u, SEC_UA, .13, raw=True).decode('utf8', 'replace')
            except Exception as e: print('  原文件读不到', t, form, q['reportDate'][i], e); continue
            d['facts'] += instance(x, q['filingDate'][i]); d['seen'].append(acc); new += 1
    if new:
        d['facts'] = [list(x) for x in dict.fromkeys(map(tuple, sorted(d['facts'], key=lambda x: x[5])))]
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w', newline='\n').write('{"seen":' + json.dumps(d['seen']) + ',"facts":[\n' + ',\n'.join(json.dumps(x) for x in d['facts']) + ']}')
    return d['facts']

def prospectus(t, cik):
    """刚上市的公司，上市前的季度没有季报。招股书（S-1、F-1、S-4）里有两三年的全年数和上一年同季的数，存进 data/extra/ipo"""
    p = os.path.join(HERE, 'data', 'extra', 'ipo', f'{t}.json')
    d = json.load(open(p)) if os.path.exists(p) else {'seen': [], 'facts': []}
    q = fetch(f'https://data.sec.gov/submissions/CIK{cik:010d}.json', SEC_UA, .13)['filings']['recent']; new = 0
    for i, form in enumerate(q['form']):
        acc = q['accessionNumber'][i]
        if form not in ('S-1', 'S-1/A', 'F-1', 'F-1/A', 'S-4') or not q['isInlineXBRL'][i] or acc in d['seen']: continue
        u = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{q['primaryDocument'][i].rsplit('.', 1)[0]}_htm.xml"
        d['seen'].append(acc); new += 1
        try: d['facts'] += instance(fetch(u, SEC_UA, .13, raw=True).decode('utf8', 'replace'), q['filingDate'][i])
        except Exception: pass      # 有的只有收费表，没有财务数据
    if new:
        best = {}
        for x in sorted(d['facts'], key=lambda x: x[5]): best[tuple(x[:4])] = x      # 几份招股书里同一个数，用最后一份的
        d['facts'] = [x for x in best.values() if x[3] > '2020']
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w', newline='\n').write('{"seen":' + json.dumps(d['seen']) + ',"facts":[\n' + ',\n'.join(json.dumps(x) for x in d['facts']) + ']}')
    return d['facts']

PMEM = re.compile(r'^(\w*Convertible|Cumulative|Noncumulative|NonCumulative|Redeemable)?(Preferred(Stock|Shares)|Preference(Stock|Shares))(IncludingAdditionalPaidInCapital|AndOtherEquityInstruments)?(Outstanding)?Member$', re.I)
def pref_in(x, end):
    """一份财报原文件里，期末优先股的账面金额和清算价值"""
    ctx = {}
    for m in re.finditer(r'<(?:\w+:)?context\s[^>]*?id="([^"]+)"[^>]*>(.*?)</(?:\w+:)?context>', x, re.S):
        if re.search(r'instant>\s*' + end, m[2]) and 'typedMember' not in m[2]:
            ctx[m[1]] = [(a.split(':')[-1], b.split(':')[-1]) for a, b in re.findall(r'dimension="([^"]+)"\s*>\s*([^<\s]+)', m[2])]
    val, series, liq, lser = [], {}, [], {}
    for m in re.finditer(r'<(?:[\w-]+):(\w+)\s([^>]*)>\s*([\d.-]+)\s*</', x):
        tag, c = m[1], re.search(r'contextRef="([^"]+)"', m[2])
        if not c or c[1] not in ctx or not re.fullmatch(r'-?\d+(\.\d*)?', m[3]): continue      # 日期之类的不是金额
        d, v = ctx[c[1]], float(m[3])
        if tag in EQ and d and all(re.search('EquityComponents|ComponentsOfEquity|ClassOfStock|ClassesOfShare', a) for a, _ in d):
            pm = [b for a, b in d if PMEM.match(b)]; ot = [b for a, b in d if not PMEM.match(b)]
            if pm and not ot: val.append(v)
            elif pm and len(ot) == 1: series[ot[0]] = v
        elif not d and (tag in PREF or re.fullmatch('PreferredStock(CarryingValue|RedeemableAndNonRedeemableValue|AndAdditionalPaidInCapitalValueIssued)', tag)): val.append(v)
        elif tag in PREF[:2] and len(d) == 1 and re.search('ClassOfStock', d[0][0]): series[d[0][1]] = v
        elif tag == LIQ and not d: liq.append(v)
        elif tag == LIQ and len(d) == 1 and re.search('ClassOfStock', d[0][0]): lser[d[0][1]] = v
    if not any(val) and series: val.append(sum(series.values()))
    return max(val) if val else None, max(liq) if liq else sum(lser.values()) if lser else None

def pref_docs(t, cik):
    """逐份读财报原文件，记下每季末的优先股。读过的不再读"""
    p = os.path.join(HERE, 'data', 'extra', 'pref', f'{t}.json')
    d = json.load(open(p)) if os.path.exists(p) else {'seen': [], 'pref': []}
    r = fetch(f'https://data.sec.gov/submissions/CIK{cik:010d}.json', SEC_UA, .13)
    lists = [r['filings']['recent']] + ([] if d['seen'] else [fetch('https://data.sec.gov/submissions/' + f['name'], SEC_UA, .13) for f in r['filings']['files'] if f['filingTo'] > '2009-06'])
    new = 0
    for q in lists:
        for i, form in enumerate(q['form']):
            acc = q['accessionNumber'][i]
            if form not in ('10-Q', '10-K', '20-F', '40-F') or not q['isXBRL'][i] or acc in d['seen']: continue
            b = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/"
            try:
                if q['isInlineXBRL'][i]: n = q['primaryDocument'][i].rsplit('.', 1)[0] + '_htm.xml'
                else: n = next(z['name'] for z in fetch(b + 'index.json', SEC_UA, .13)['directory']['item'] if re.search(r'-\d{8}\.xml$', z['name']))
                v, l = pref_in(fetch(b + n, SEC_UA, .13, raw=True).decode('utf8', 'replace'), q['reportDate'][i])
            except Exception as e: print('  原文件读不到', t, form, q['reportDate'][i], repr(e)[:90]); continue
            d['seen'].append(acc); d['pref'].append([q['reportDate'][i], v, l, q['filingDate'][i]]); new += 1
    if new:
        d['pref'].sort(); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w', newline='\n').write('{"seen":' + json.dumps(d['seen']) + ',"pref":[\n' + ',\n'.join(json.dumps(x) for x in d['pref']) + ']}')
    return d['pref']

# 在美国上市不久、本国早就上市的：上市前的股价用本国原股 × 每份存托凭证合几股 ÷ 当天汇率
ABROAD = {'SKHY': ('000660.KS', .1, 'KRW')}
def yahoo(t): return cached(f'm_{t}', lambda: fetch(f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1=1199145600&period2={int(time.time()) + 86400}&interval=1d&events=split%2Cdiv', 'Mozilla/5.0', .2))
def days(chart):
    r = chart['chart']['result'][0]; off = r['meta'].get('gmtoffset', 0); q = r['indicators']
    return {str(D.datetime.fromtimestamp(s + off, D.timezone.utc).date()): (p, a) for s, p, a in zip(r['timestamp'], q['quote'][0]['close'], (q.get('adjclose') or q['quote'])[0].get('adjclose') or q['quote'][0]['close']) if p}
def with_home(chart, t):
    """接上本国股价，并算出美国价格比本国贵多少"""
    code, ratio, cur = ABROAD[t]; r = chart['chart']['result'][0]; q = r['indicators']; us = days(chart); h = yahoo(code); kr, fx = days(h), days(yahoo(cur + '=X'))
    rate = lambda d: next((fx[x][0] for x in (iso_ago(d, n) for n in range(10)) if x in fx), None)
    usd = {d: (p * ratio / rate(d), a * ratio / rate(d)) for d, (p, a) in kr.items() if rate(d)}
    day = max(d for d in us if d in usd); start = min(us); old = [d for d in sorted(usd) if d < start]
    noon = lambda d: int(D.datetime.fromisoformat(d + 'T12:00:00+00:00').timestamp())
    join = us[start][1] / us[start][0]                                   # 复权价在上市日接平
    k = usd[old[-1]][0] / usd[old[-1]][1] * join
    r['timestamp'] = [noon(d) for d in old] + r['timestamp']
    q['quote'][0] = {'close': [usd[d][0] for d in old] + q['quote'][0]['close']}
    q['adjclose'][0]['adjclose'] = [usd[d][1] * k for d in old] + q['adjclose'][0]['adjclose']
    ev = r.setdefault('events', {}).setdefault('dividends', {})
    for v in h['chart']['result'][0].get('events', {}).get('dividends', {}).values():
        d = str(D.datetime.fromtimestamp(v['date'] + 32400, D.timezone.utc).date())
        if d < start and rate(d): ev['home' + d] = {'date': noon(d), 'amount': v['amount'] * ratio / rate(d)}
    return chart, [code, start, day, round(us[day][0] / usd[day][0] - 1, 3)]

def listed(t, k, F):
    """第一份季报到现在不满一年半、连着的四个季度还凑不齐的公司：用招股书补，再用半年数减二季度数补出一季度"""
    sent = [x[3] for g in NI for a in F.get(g, {}).values() for x in a]
    if not sent or gap(min(sent), str(D.date.today())) > 540: return
    def lack():
        q = merge([quarters(first(F, g, u)) for g in NI for u in F.get(g, {})]); return not q or not four(sorted(q), max(q))
    try: a = prospectus(t, k) if lack() else []
    except Exception as e: print('  招股书读不到', t, e); a = []
    have = {(g, u, x[0], x[1]) for g in F for u in F[g] for x in F[g][u]}
    for g, u, s, e, v, f in a:
        if (g, u, s, e) not in have: F.setdefault(g, {}).setdefault(u, []).append([s, e, v, f])
    for g in F:
        for u, a in F[g].items():
            if u.endswith('/shares') or g in OUT: continue
            A = first(F, g, u); add = []
            for (s, e), (v, f) in A.items():
                if not s or not 150 < gap(s, e) <= 200: continue
                q2 = next((b for b in A if b[1] == e and 75 <= gap(*b) <= 125), None)
                if not q2 or any(b[0] == s and 75 <= gap(*b) <= 125 for b in A): continue
                w = A[q2][0]; add.append([s, iso_ago(q2[0], 1), 2 * v - w if g in SH else v - w, max(f, A[q2][1])])
            a += add
def load(c, cik):
    t = c['t']; k = int(cik.get(t) or 0)
    chart = yahoo(t)
    if t in ABROAD: chart, c['home'] = with_home(chart, t)
    if not c['group']: return chart, None
    F, ciks = {}, [k] + [int(x) for x in c['cik'].split('+') if x]     # 换过登记号的公司，新旧两个号都读
    for n in ciks:
        try: d = slim(cached(f'f_{t}' + (f'_{n}' if n != k else ''), lambda: fetch(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{n:010d}.json', SEC_UA, .13)))
        except Exception:
            if len(ciks) == 1: raise
            continue
        for g, us in d.items():
            for u, a in us.items(): F.setdefault(g, {}).setdefault(u, []).extend(a)
    c['sheet'] = None
    ends = lambda tags: sorted({x[1] for g in tags for u in F.get(g, {}).values() for x in u})
    today = str(D.date.today()); eps = ends(EPS[:4]) or ['2000-01-01']; have = min((ends(OCF) or eps)[-1], (ends(EQ) or eps)[-1])
    if c['annual']:                                                      # 只看全年的数，季报不算
        yr = sorted(x[1] for g in EPS[:4] for u in F.get(g, {}).values() for x in u if x[0] and 350 <= gap(x[0], x[1]) <= 380)
        have = min(have, yr[-1]) if yr else have
    after = None
    if eps[-1] < '2024' and have > '2024': after = '2018-12-31'          # 每股数据按股票类别披露，汇总接口里没有
    elif gap(min(eps[-1], have), today) > (395 if c['annual'] else 125): after = min(eps[-1], have)
    elif not c['annual']:                                                # 中间漏了一季
        a = [e for e in eps if gap(e, today) < 560]
        after = next((x for x, y in zip(a, a[1:]) if gap(x, y) > 125), None)
    for n in ciks if after else []:
        try:
            for tag, unit, s, e, v, f in supplement(t, n, after): F.setdefault(tag, {}).setdefault(unit, []).append([s, e, v, f])
        except Exception as e: print('  补数失败', t, e)
    p = os.path.join(HERE, 'data', 'extra', 'hand', f'{t}.json')           # 换财年时财报里没有单季数，从业绩公告里人工补
    if os.path.exists(p):
        for tag, unit, s, e, v, f in json.load(open(p))['facts']: F.setdefault(tag, {}).setdefault(unit, []).append([s, e, v, f])
    if not c['annual'] and k: listed(t, k, F)
    # 平时只交普通公告的外国公司：最近四季合计是从公告里人工取的，当成“截至季末的一整年”用
    p = os.path.join(HERE, 'data', 'extra', 'year', f'{t}.json')
    if os.path.exists(p):
        cur = c['cur'] or 'USD'; c['hand'] = []
        for end, filed, v, _ in json.load(open(p))['rows']:
            c['hand'].append(end)
            for key, val in v.items():
                tag, unit = {'eps': (EPS[0], cur + '/shares'), 'ni': (NI[2], cur), 'rev': (REV[0], cur), 'ocf': (OCF[0], cur), 'eq': (EQ[0], cur), 'sh': (SH[0], 'shares'),
                             'inv': (AUTO[0], cur), 'disc': (DISC[1], cur), 'gd': (GW[0], cur), 'pref': (PDOC, cur), 'out': (CSO, 'shares'), 'gwi': (GWI[0], cur)}[key]
                if key == 'gwi': F.setdefault(GWI[1], {}).setdefault(unit, []).append([iso_ago(end, 364), end, val, filed])
                F.setdefault(tag, {}).setdefault(unit, []).append(['' if key in ('eq', 'gd', 'pref', 'out') else iso_ago(end, 364), end, val, filed])
    if t in PREFDOC:
        try:
            cur = c['cur'] or 'USD'
            for e, v, l, f in pref_docs(t, k):
                for g, z in ((PDOC, v), (LIQ, l)):
                    if z is not None: F.setdefault(g, {}).setdefault(cur, []).append(['', e, z, f])
        except Exception as e: print('  优先股补数失败', t, e)
    for tk, g in BADTAG:
        if tk == t: F.pop(g, None)
    if c['group'] not in FIN or t in DATA:
        try: c['sheet'] = sheet(t, F, ciks, c)
        except Exception as e: print('  资产负债表读不到', t, repr(e)[:90])
    F.pop('_acc', None)
    return chart, F

# ---------- 资产负债表原表 ----------
# 汇总接口里借款分散在几十个科目，还有公司自己起的科目名，直接加会漏会重。改读财报里的那张表，一行一行认
MON = {m: i + 1 for i, m in enumerate('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split())}
def face(h):
    """一张报表：标题、币种、每列的日期、[(科目, 名称, 每列的数)]。只要整家公司的行，分部的另放"""
    text = lambda z: ' '.join(html.unescape(re.sub('<[^>]+>', ' ', z)).split())
    m = re.search(r'<th class="tl"[^>]*>(.*?)</th>', h, re.S); title = text(m[1]) if m else ''
    k = next((n for w, n in (('Thousands', 1e3), ('Millions', 1e6), ('Billions', 1e9)) if re.search(r'(?<!shares )\bin ' + w, title, re.I)), 1)
    days = [f'{y}-{MON[a]:02d}-{int(b):02d}' for a, b, y in re.findall(r'\b(' + '|'.join(MON) + r')\w*\.? (\d{1,2}), (\d{4})', ' '.join(re.findall(r'<th class="th"[^>]*>(.*?)</th>', h, re.S)))]
    heads = ' '.join(re.findall(r'<th class="t[lh]"[^>]*>(.*?)</th>', h, re.S))
    cur = (re.findall(r'- ([A-Z]{3}) \(', title) or re.findall(r'\b([A-Z]{3}) \(', text(heads)) or ['USD'])[0]
    out, part, firm = [], [], []; to = out
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>', h, re.S):
        g, c = re.search(r'defref_([\w.-]+)', r), re.findall(r'<td class="([^"]*)"[^>]*>(.*?)</td>', r, re.S)
        if not g or not c: continue
        if g[1].endswith(('Axis', 'Member')): to = firm if 'LegalEntityAxis' in g[1] else part; continue      # 往下是分部的数。合写财报的子公司另放
        v = []
        for cl, x in c[1:]:
            if cl in ('th', 'fn'): continue      # 脚注那一列
            z = re.search(r'\(?-?[\d,]*\.?\d+\)?', text(re.sub(r'<sup>.*?</sup>', '', x, flags=re.S)))
            v.append(float(re.sub('[(),-]', '', z[0])) * (-1 if z[0][0] in '(-' else 1) * k if z else None)
        to.append((g[1].split('_')[-1], text(c[0][1]), v))
    whole = {r[0] for r in out if any(z is not None for z in r[2])}
    return title, cur, days, out, part + ([r for n, r in enumerate(firm) if r not in firm[:n]] if not any('Cash' in g for g in whole) else [])      # 德事隆连现金都只按旗下两家公司列，这时才用

OWE = re.compile(r'debt|borrow|\bnotes?\b|debenture|\bloans?\b|commercial paper|credit (facilit|agreement|line)|lines? of credit|revolv|\bbonds?\b|mortgages?|indebtedness|overdraft|convertible|financing (oblig|arrang)|term facilit|bank facilit|interest.bearing liab|(finance|capital|financing) leases?\b', re.I)
OWE_NOT = re.compile(r'receivable|accounts? |trade|accrued|interest payable|operating lease|deferred|commitment|contingen|derivative|\btax|common stock|preferred|warrant|noncontrolling|equity|held.for.sale|discontinued|deposit|royalt|earn.?out|embedded|shares|other than|performance bond|capital stock|servicing|customer|credits|obligation to return|capitalization|book overdraft', re.I)
OWE_TAG = re.compile('OperatingLease|(?<!Debt)OtherThan|Receivable|AccountsPayable|Deferred|Deposit|Accrued|PreferredStock|CommonStock|Accumulated|Derivative|Contract')
CASH = re.compile(r'\bcash\b|short.term (bank )?(investment|deposit|marketable|securit)|marketable (debt )?securities|time deposits|temporary (cash )?investments|treasury (bills|securities)|^investments$|^investments in (marketable|debt|securit)|current investments|available.for.sale|short.term financial (assets|investments)|short.term and other investments|marketable investment|^investments (measured )?at fair value|^investment securities|^corporate investments|^investments?( securities)? ?[—–-] ?current', re.I)
CASH_NOT = re.compile(r'receivable|customer|settlement|client|held.for.sale|discontinued|prepaid|trust|escrow|^(total )?restricted|[-–—] ?restricted|loans|distribution|mortgage|collateral|segregated|surrender|equity method|affiliat|non-?current|long.term|funds held|other than|margin|decommission|derivative|non.marketable|other (current )?assets|insurance|tenant|digital|crypto|equity securities', re.I)

def balance(h, end, bonds=False):
    """从资产负债表里认出借款、现金和短期投资、长期有价证券。认不出来返回 None"""
    title, cur, days, R, part = face(h); live = lambda r: any(z is not None for z in r[2])
    if 'PARENTH' in title.upper() or end not in days: return None
    j = days.index(end); val = lambda r: r[2][j] if j < len(r[2]) else None
    i = next((n for n, r in enumerate(R) if r[0] == 'Assets' and live(r)), None)
    if i is None: return None
    z = next((n for n, r in enumerate(R) if re.search('EquityAndLiabilities$|LiabilitiesAndStockholdersEquity$', r[0]) and live(r)), len(R))
    if abs(R[i][2][j] or 0) > 1e17:      # 浦项的表头写着百万，数却已经是全额，多乘了一遍
        for r in R + part: r[2][:] = [v and v / 1e6 for v in r[2]]
    A, L = (R[:i], R[i + 1:z]) if z > i else (R[z:i], R[:z])      # 有的公司先列负债
    now = next((n for n, r in enumerate(A) if r[0] in ('AssetsCurrent', 'CurrentAssets')), None)
    fix = next((n for n, r in enumerate(A) if r[0] in ('NoncurrentAssets', 'AssetsNoncurrent') and live(r)), None) if now else None      # 壳牌这类公司先列非流动资产
    owe, cash, far, kinds = [], [], [], []
    def add(out, l, v):      # 小计不重复加：等于前面连着几行之和的跳过
        s = 0
        for n, (_, w) in enumerate(reversed(out), 1):
            s += w
            if n > 1 and abs(s - v) <= 2e-3 * abs(v) or n == 1 and w == v and re.match('total', l, re.I): return False
        out.append([l, v]); return True
    # 名称里“扣除递延融资费”之类的说明不算，只看主名
    plain = lambda l: re.sub(r'(trade )?(accounts )?receivables? (securitization|facility|financing)', 'facility', l, flags=re.I)      # 拿应收款抵押借来的钱也是借款
    clean = lambda l: re.split(r'\(|,? (net|less|excluding|exclusive|including)\b|,? see note| [-–—] note', re.sub(r'\bnotes? \d+[\w, ]*', '', l, flags=re.I), flags=re.I)[0].strip()
    def also(rows):      # 有的公司只按分部列（福特的汽车和贷款两块），没有合计。整家公司没有这个科目时才把分部的加起来
        have = {r[0] for r in rows if live(r)}
        return rows + [r for r in part if r[0] not in have]
    for r in also(L):
        g, l, v = r[0], clean(r[1]), val(r)
        if re.search('lease', l, re.I) and (not re.search('financ|capital', l, re.I) or re.search('operating|right.of.use', l, re.I)): continue      # 租赁只算写明是融资租赁的
        if v is not None and OWE.search(l + ' ' + re.sub('([a-z])([A-Z])', r'\1 \2', g)) and not OWE_NOT.search(plain(l)) and not (OWE_TAG.search(g) and not re.match('finance lease', l, re.I)): add(owe, r[1], v) and kinds.append(g)
    if 'DebtInstrumentCarryingAmountNoncurrent' in kinds and 'LongTermDebtNoncurrent' in kinds: owe.pop(kinds.index('DebtInstrumentCarryingAmountNoncurrent'))      # 扣融资费之前和之后各列了一行
    if sum(v for _, v in owe) < 0: owe = [[l, abs(v)] for l, v in owe]
    for n, r in enumerate(also(A)):
        g, l, v = r[0], clean(r[1]), val(r); late = re.search('Noncurrent|NonCurrent|LongTerm', g) or now is not None and now < n < len(A) and any(live(y) for y in A[now + 1:]) or fix is not None and n < fix < now
        if v is None: continue
        if cash and re.match('total', l, re.I): continue
        if not late and CASH.search(l) and not CASH_NOT.search(l) and not re.search('^Restricted(?!CashAndCash)', g): add(cash, r[1], v)
        elif late and (re.search('marketable|available.for.sale', l, re.I) or re.search('DebtSecurities.*Noncurrent$|MarketableSecuritiesNoncurrent$|HeldToMaturitySecuritiesNoncurrent$', g) or bonds and re.match('(long.term )?investments', l, re.I)) and not re.search('equity|non.marketable|held|affil|restrict|trust', l, re.I): add(far, r[1], v)
    owed = next((val(r) for r in L if r[0] == 'Liabilities'), None)
    mix = not owe and any(re.match('(other )?financial liabilities', r[1], re.I) and val(r) for r in L)      # 联合利华、SAP 把借款并在“金融负债”里，没单独列
    return dict(cur=cur, owe=owe, cash=cash, far=far, all=owed and abs(owed), **({'mix': 1} if mix else {}))

def income(h):
    """利润表上有没有单列毛利、营业成本、营业利润"""
    R = [r for r in face(h)[3] if any(z is not None for z in r[2])]; tags = [r[0] for r in R]
    cost = [r for r in R if re.match('Cost(?!sAndExpenses)', r[0])]
    return [bool(set(GROSS) & set(tags)) and 'GrossProfit' or (cost[0][0] if len(cost) == 1 and cost[0][0] in COST and not re.search('exclu|exclusive|depreciation', cost[0][1], re.I) else ''), next((g for g in OPER if g in tags), '')]

SHEETS, _sheets = os.path.join(HERE, 'data', 'extra', 'sheets.json'), {}
BONDS = set('AXTI CGNX DUOL FTNT IONQ KRYS MNST PANW SMR ISRG RBLX SNOW CYTK DASH OLLI MRNA DOCU CIEN'.split())      # “长期投资”这一行九成以上是债券的（逐家看过附注）。股权和债券混在一起的不算
HIDE = ['LongTermDebtCurrent', 'LongTermDebtAndCapitalLeaseObligationsCurrent']
CLIENT = {'WEX'}      # 表上的“投资证券”是拿客户存款买的，不是公司自己的闲钱
BADTAG = {('VALE', 'InterestExpense')}      # 公司把税务争议里的股本利息标成了利息支出
HANDS = os.path.join(HERE, 'data', 'extra', 'hand_sheets.json')      # 人工从公告抄的资产负债表：外国公司的季报、半年报不进汇总接口。财报里有了更新的一期就自动让位
def sheet(t, F, ciks, c):
    """最近一期的资产负债表：财报和人工抄的公告，哪个日期新用哪个"""
    b, h = filed_sheet(t, F, ciks, c), _hands.get(t)
    if b and b.get('owe') and not any(re.search('current|short|within|one year|matur|due|paper', l, re.I) and not re.search('non-?current|less|net of|exclu|after', l, re.I) for l, _ in b['owe']):
        for g in HIDE:      # 一年内到期的长期借款并在应计负债里、表上看不出来的（联邦快递、亚马逊），从附注里补
            v = [x for a in F.get(g, {}).get(b['cur'], []) if a[1] == b['end'] for x in a[2:3]]
            if v and v[-1] > 0: b = {**b, 'owe': b['owe'] + [['Current portion (from notes)', v[-1]]]}; break
    if b and b.get('cash') and t in CLIENT: b = {**b, 'cash': [z for z in b['cash'] if not re.match('investment', z[0], re.I)]}
    if not h or b and 'owe' in b and (b['end'] > h['end'] or b['end'] == h['end'] and b['owe'] and t not in ('SAP',)): return b
    n = h.get('unit', 1); return {**{k: v for k, v in (b or {'prof': ['', '']}).items() if k != 'mix'}, 'cur': h['cur'], 'end': h['end'], 'all': h['all'] and h['all'] * n, 'src': h['src'], **{g: [[l, v * n] for l, v in h[g]] for g in ('owe', 'cash', 'far')}, 'hand': 1}

_hands = {}
def filed_sheet(t, F, ciks, c):
    """最近一期财报的资产负债表。读过的存进 data/extra/sheets.json，同一份不再读"""
    want = max(((x[0][1], x[0][2], n) for n, x in F.pop('_acc', {}).items()), default=None)
    ends = [x[1] for g in OCF + NI for u in F.get(g, {}).values() for x in u]
    if want and max(ends) > want[0] and (not c.get('hand') or gap(want[0], max(ends)) > 380):      # 汇总接口还没收进最新一期，去申报清单里找
        q = cached(f's_{t}', lambda: fetch(f'https://data.sec.gov/submissions/CIK{ciks[0]:010d}.json', SEC_UA, .13))['filings']['recent']
        want = max([(q['reportDate'][i], q['accessionNumber'][i], str(ciks[0])) for i, f in enumerate(q['form']) if f in FORMS[:4]] + [want])
    if not want: return None
    end, acc, n = want; old = _sheets.get(t)
    if old and old['acc'] == acc: return old
    new, prof = None, None
    for i in range(2, 40):
        if i > 15 and new: break      # 几家公司合写一份财报的，资产负债表排得很靠后
        try: h = cached(f'r_{acc}_{i}', lambda: fetch(f"https://www.sec.gov/Archives/edgar/data/{n}/{acc.replace('-', '')}/R{i}.htm", SEC_UA, .13, raw=True).decode('utf8', 'replace'))
        except Exception: break
        title = face(h)[0].upper()
        if 'PARENTH' in title: continue
        new = new or balance(h, end, t in BONDS)
        if not prof and re.search('OPERATIONS|INCOME|EARNINGS|PROFIT|LOSS', title) and any(r[0] in REV + NI + ['Revenues'] for r in face(h)[3]): prof = income(h)
        if new and prof: break
    new = dict(acc=acc, end=end, **(new or {}), prof=prof or ['', ''])
    with _lock: _sheets[t] = new
    return new

# ---------- 整理财报 ----------
def gap(a, b): return (D.date.fromisoformat(b) - D.date.fromisoformat(a)).days
def iso_ago(d, n): return str(D.date.fromisoformat(d) - D.timedelta(n))

def first(F, tag, unit, adj=None):
    """{(起, 止): (数值, 首次申报日)}。每个数取首次申报的版本，再按之后的拆股折算"""
    a = {}
    for s, e, v, f in F.get(tag, {}).get(unit, []):
        if (s, e) not in a or f < a[s, e][1]: a[s, e] = (v, f)
    return {k: (v * adj(f, k[1]) if adj else v, f) for k, (v, f) in a.items()}

def latest(F, tag, unit):
    """同一期有几个版本时取最后改过的那个。拆出业务以后，公司会把往年的营收、成本按新口径重报一遍，算利润率要用同一口径"""
    a = {}
    for s, e, v, f in F.get(tag, {}).get(unit, []):
        if (s, e) not in a or f >= a[s, e][1]: a[s, e] = (v, f)
    return a

def year(A, e):
    """缺某一季时，用累计数拼出截至 e 的一年：上一财年 − 去年同期 + 今年累计"""
    for (s, z), (v, _) in A.items():
        if z != e: continue
        if 350 < gap(s, e) < 380: return v
        for (a, b), (w, _) in A.items():
            if 0 < gap(b, s) < 5 and 350 < gap(a, b) < 380:
                for (c, d), (u, _) in A.items():
                    if c == a and abs(gap(d, e) - 365) < 8: return w - u + v

def quarters(A):
    """{季末: (单季值, 申报日)}。没有单季数就用累计数相减"""
    out, span = {}, {}
    for (s, e), v in A.items():      # 同一季的起始日写法可能不同，取最早公布的那次
        if s and 75 <= gap(s, e) <= 125 and (e not in out or (v[1], abs(gap(s, e) - 91)) < (out[e][1], span[e])): out[e] = v; span[e] = abs(gap(s, e) - 91)      # 改财年的公司同一天会有 3 个月和 4 个月两个数，取 3 个月的
    for (s, e), v in sorted(A.items()):
        if s and gap(s, e) > 150 and e not in out:
            p = [w for (s2, e2), w in A.items() if s2 == s and e2 < e and 75 <= gap(e2, e) <= 125]
            if p: out[e] = (v[0] - p[0][0], v[1])
    for (s, e), v in A.items():      # 全年减前三季，补第四季
        if s and 350 <= gap(s, e) <= 380 and e not in out:
            q = [w[0] for e2, w in out.items() if s < e2 < e]
            if len(q) == 3: out[e] = (v[0] - sum(q), v[1])
    return out

def four(ends, e, n=4):
    """截至 e、首尾相接的 n 个季末。换过财年的公司会有重叠的季度，不能直接取最近 n 个"""
    out = [e]
    while len(out) < n:
        z = [x for x in ends if 75 <= gap(x, out[0]) <= 126]
        if not z: return None
        out.insert(0, min(z, key=lambda x: (abs(gap(x, out[0]) - 91), x)))
    return out

def annual(A):
    out = {}
    for (s, e), v in A.items():
        if s and 350 <= gap(s, e) <= 380 and (e not in out or v[1] < out[e][1]): out[e] = v
    return out
def merge(ds, pick=None):
    out = {}
    for d in ds:
        for e, v in d.items():
            if pick and e in out and abs(gap(v[1], out[e][1])) > 60 and abs(v[0] - out[e][0]) <= .05 * abs(out[e][0]):      # 差不多大的两个数，后来那个是换了会计准则重报的，用当时的
                if v[1] < out[e][1]: out[e] = v
            elif e not in out or (not pick and gap(v[1], out[e][1]) > 60) or (pick and pick(v[0], out[e][0]) != out[e][0]): out[e] = v
    return out

def pct(a, p):
    k = (len(a) - 1) * p; i = int(k)
    return a[i] + (a[min(i + 1, len(a) - 1)] - a[i]) * (k - i)

def need_growth(price, x, div, exit_m):
    """想每年赚 R，每股数值每年要增长多少"""
    lo, hi = -0.5, 1.5
    for _ in range(50):
        g = (lo + hi) / 2; q = (1 + g) / (1 + R)
        v = sum(div * q ** i for i in range(1, YEARS + 1)) + x * exit_m * q ** YEARS
        lo, hi = (g, hi) if v < price else (lo, g)
    return round(g, 4)

def backward(r, price, div):
    """盈利刚暴增、跟过去没法比时，反过来问：每年增长 10% 到 18% 才撑得住的价格当区间，低于它是便宜，高于它是偏贵"""
    m = min(EXIT_PE, r['mid']); at = lambda g: r['x'] * m * ((1 + g) / (1 + R)) ** 10 + sum(div * ((1 + g) / (1 + R)) ** n for n in range(1, 11))
    r['lo'], r['hi'] = at(.10), at(.18)
    r['v'] = '便宜' if price < r['lo'] else '偏贵' if price > r['hi'] else '中间'
    r['why'] = '盈利刚暴增，改用增长倒推'

def judge(k, price, x, mults, vals, div, near, wild=2):
    """一把尺子：体检、跟自己比、反过来问。near 是最近 3 年的数；更早的亏损不管，那时的生意可能已经不一样"""
    r = dict(k=k, x=x, m=price / x if x and x > 0 else None, lo=None, hi=None, need=None, why='', v='看不清')
    if x is None: r['why'] = '没有这项数据'
    elif x <= 0: r['why'] = '最近一年是负数'
    elif min(near) <= 0: r['why'] = '过去 3 年里有过负数'
    elif len(mults) < 700: r['why'] = '历史数据不到 3 年'
    if r['why']: return r
    a = sorted(mults); p1, p2, p3 = pct(a, .25), pct(a, .5), pct(a, .75); r['mid'] = p2
    r['need'] = round(G_BOOK + r['m'] * (R - G_BOOK), 4) if k == 'B' else need_growth(price, x, div, min(EXIT_PE, p2) if k == 'E' else p2)
    if p3 / p1 > wild: r['why'] = '倍数忽高忽低'      # 1.6 到 2 之间照样给区间，网页上标明“起伏大”
    elif x > 3 * st.mean(vals): r['why'] = '数字突然暴增'
    elif x < .4 * st.median(vals): r['why'] = '数字突然大跌'
    if r['why']: return r
    r['lo'], r['hi'] = x * p1, x * p3
    hard = k != 'B' and r['need'] > .18
    r['v'] = ('中间' if hard else '便宜') if price < r['lo'] else '偏贵' if price > r['hi'] or hard else '中间'
    if k != 'B' and price < FAR * r['lo']:
        # 用旧记录试过：这种情况一年后倍数回到原区间下限以上的只有三分之一，折中的倍数误差最小。结论不变，只是区间更实际
        r['far'] = (r['lo'], r['hi']); q = (price / r['lo']) ** .5; r['lo'] *= q; r['hi'] *= q
    return r

def feats(rows, x):
    """本站模型用的 13 个特征：盈利、收入、现金流的变化，利润率和自己过去比，等等。训练和每周更新用同一个函数"""
    c = lambda v, a=-1, b=1.5: max(a, min(b, v))
    grow = lambda a, b: c((b - a) / a) if a is not None and b is not None and a > 0 else None
    def at(d):
        w = [y for y in rows if abs(gap(y['end'], x['end']) - d) <= 20 and y['filed'] <= x['filed']]
        return min(w, key=lambda y: abs(gap(y['end'], x['end']) - d)) if w else {}
    a, b, q1, q2 = at(365), at(730), at(91), at(182); e, S = x['e'], x['S']
    was = [y for y in rows if 0 <= gap(y['end'], x['end']) < 1500]; oe = [y['e'] for y in was]; om = [y['e'] / y['S'] for y in was if y['S'] and y['S'] > 0]
    return [grow(a.get('e'), e), grow(a.get('S'), S), grow(a.get('C'), x['C']), grow(b.get('e'), a.get('e')),
            c((e - q1['e']) / e, -1, 1) if q1 else None, c((q1['e'] - q2['e']) / e, -1, 1) if q1 and q2 else None,
            c((S - q1['S']) / S, -.3, .3) if q1 and S and q1['S'] else None,
            c(st.median(om) * S / e - 1, -1, 2) if len(om) > 5 and S else None, c(st.median(oe) / e - 1, -1, 2) if len(oe) > 5 else None,
            c(x['C'] / e, 0, 5) if x['C'] else None, c(x['E'] / e - 1, -1, 1), c(st.pstdev(oe) / e, 0, 3) if len(oe) > 5 else None,
            c(x['E'] / x['B'] if x['B'] and x['B'] > 0 else 0, -.5, 1)]

def tree(m, f):      # 一棵树：[特征, 界线, 缺数时往左, 左, 右]，叶子是一个数
    v = m['base']
    for t in m['trees']:
        while isinstance(t, list): z = f[t[0]]; t = t[3] if (t[2] if z is None else z in t[1] if isinstance(t[1], list) else z <= t[1]) else t[4]
        v += t
    return v

def load_json(name):
    p = os.path.join(HERE, name); return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
def load_guide(name='guide.js'):
    p = os.path.join(HERE, name); s = open(p, encoding='utf-8').read() if os.path.exists(p) else ''
    return json.JSONDecoder().raw_decode(s[s.index('=') + 1:])[0] if s else {}
MODEL, GUIDE = load_json('model.json'), load_guide()
FFO = load_json('ffo.json')      # 房地产信托公布的每股营运资金：{代码: {b: 叫法, q: {年季: 数}}}，从业绩公告里抄的。同一家各季是同一种口径
FFO_OLD = []
E4 = []      # 第四季改用净利润÷股数的记录，检查用
BIZ2, FLIP, MIXED, SIGN = [], [], [], []
STUB = {'LIVN': ['2016-10-18'], 'AMRX': ['2018-05-03']}      # 合并、重组时多报的半截季度，跟正常季度重复
def mixed(A, e):
    if any(z == e and s and gap(s, e) <= 125 for s, z in A): return False
    return any(z == e and s and gap(s, e) > 150 and any(a and s <= a and b < e and y[0] and y[1] > x[1] for (a, b), y in A.items()) for (s, z), x in A.items())
# 税后数跟按统一税率算的差很多、或者填错季度的：这里先不剔，公告写明的税后数在 onetime.js
BIZFIX = {'WDC': ['2024-12-27'], 'DUK': ['2026-03-31'], 'NOC': ['2025-06-30'], 'WTW': ['2024-12-31'], 'CPAY': ['2024-12-31', '2026-03-31'], 'OMC': ['2025-12-31'], 'PHM': ['2025-03-31'], 'SWK': ['2026-07-04'],
          'ASH': ['2024-06-30', '2025-03-31', '2025-06-30'], 'CMI': ['2024-06-30'], 'INGR': ['2026-06-30'], 'LGND': ['2025-12-31']}      # 出售业务的科目填的是累计数或别的季度，那一季并没有这笔
TWICE = []
Q4 = load_json('q4.json')      # 业绩公告里写的第四季单季每股盈利：{代码: {季末: 数}}。同一行的全年数跟财报一致才收
READ = load_json('checked_range.json')      # 逐份看过公告的季度范围：{代码: [最早季末, 最晚季末]}。范围里没写进 onetime.js 的，就是没有大额一次性项目
ONCE = load_guide('onetime.js')      # 公告里写明的大额一次性项目：{代码: [[季末, 每股税后（正数是多赚）, 中文, 英文, 公告链接], …]}
def next_year(t, group, rows, x, price, f, kind='', uneven=False):
    """未来四季每股（保守、中间、乐观）。有公司指引、之后又没出新财报的用指引算好的数；其余用本站模型。亏损的不给"""
    g = GUIDE.get(t)
    if g and g['end'] == x['end'] and .6 < price / g['p'] < 1.6: return [g['n'], *[money(v) for v in g['v']]]
    if not MODEL: return None
    if group == '房地产信托' and x.get('ffo'): return [0, *[money(x['F'] * (1 + q) / f) for q in MODEL['ffo']]] if x['F'] > 0 else None
    if group == '房地产信托': return [0, *[money(x['C'] * (1 + q) / f) for q in MODEL['reit']]] if x['C'] and x['C'] > 0 else None
    if x['e'] <= 0 or group not in MODEL['groups']: return None
    z = feats(rows, x) + [MODEL['groups'].index(group)]
    lo, mid, hi = [x['e'] * (1 + q) for q in sorted(tree(MODEL[k], z) for k in ('lo', 'mid', 'hi'))]
    if not uneven and kind == 'E' and z[0] is not None and z[0] >= .5 and len(x['q']) == 4 and mid > 0:
        # 盈利一年涨了 50% 以上的，模型平时估得偏低。最近两季乘 2 比模型高时，中间值取两者的平均。
        # 用 2023 年以后的 1,092 条记录试过：误差从 22.7% 降到 21.3%，偏低 11.6% 变成 6.5%。钢铁、存储、油气这类周期股不用，那边会估得过高
        new = max(mid, (mid + 2 * (x['q'][-1] + x['q'][-2])) / 2); hi *= new / mid; mid = new
    return [0, *[money(v / f) for v in (lo, mid, hi)]]

def jump(rows, f):
    """最新一季的盈利是不是突然变了样：跟去年同季、跟前三季的平均都差很多。多半是一次性的收入或损失还没剔除，列出来人工去核对公告。
    用最近一年已经核对出来的项目试过：占全年盈利 25% 以上的，能抓到大约四分之三"""
    h = [(r['end'], r['q'][-1] / f) for r in rows]; q = [v for _, v in h]
    if len(q) < 6: return None
    year = next((v for e, v in h if 350 <= gap(e, h[-1][0]) <= 380), None); near = sum(q[-4:-1]) / 3; new = q[-1]
    diff = min([new - near] + ([new - year] if year is not None else []), key=abs)
    if abs(diff) <= max(.5 * st.median(map(abs, q[-9:-1])), .15 * sum(map(abs, q[-4:]))): return None
    return [new, year, near, diff, sum(q[-4:])]
def build(c, chart, F, spy, fx):
    t, group = c['t'], c['group']; order = chain(c['kind'], group)
    ch = chart['chart']['result'][0]; ev = ch.get('events', {}); off = ch['meta'].get('gmtoffset', -18000)
    iso = lambda s: str(D.datetime.fromtimestamp(s + off, D.timezone.utc).date())
    px = [(iso(s), p) for s, p in zip(ch['timestamp'], ch['indicators']['quote'][0]['close']) if p]
    m = ch['meta']; end = m.get('currentTradingPeriod', {}).get('regular', {}).get('end', 9e18)
    if m.get('regularMarketTime', 0) >= min(end, 9e17) - 60 and iso(m['regularMarketTime']) > px[-1][0]: px.append((iso(m['regularMarketTime']), m['regularMarketPrice']))
    px = [x for i, x in enumerate(px) if i == len(px) - 1 or px[i + 1][0] != x[0]]
    adjc = {iso(s): p for s, p in zip(ch['timestamp'], ch['indicators']['adjclose'][0]['adjclose']) if p}
    splits, spins = [], []      # 雅虎把“分拆出一家新公司”也记成拆股，比例是 1.253 这样的零头
    for v in ev.get('splits', {}).values():
        d, q = iso(v['date']), v['numerator'] / v['denominator']
        if (t, d) == ('HON', '2026-06-29'): splits.append((d, .5)); spins.append((d, q * 2))      # 分拆和二合一同一天
        elif q > 1 and t != 'CBSH' and abs(q * 4 - round(q * 4)) > .001: spins.append((d, q))
        else: splits.append((d, q))
    divs = sorted((iso(v['date']), v['amount']) for v in ev.get('dividends', {}).values())
    if t in SPUN and not any(abs(gap(d, SPUN[t][0])) < 10 for d, _ in spins):
        d0, k0 = SPUN[t]; spins.append((d0, k0)); px = [(d, p / k0 if d < d0 else p) for d, p in px]; adjc = {d: p / k0 if d < d0 else p for d, p in adjc.items()}; divs = [(d, a / k0 if d < d0 else a) for d, a in divs]
    def spun(end):      # 分拆前的那几季还包含分出去的业务，按股价的折算比例一起折
        k = 1
        for d, f in spins:
            if end < d: k *= f
        return k
    def k_split(filed, end):
        k = spun(end)
        for d, f in splits:
            if filed < d: k *= f
        return k
    if c['ratio'].endswith('x'): splits = []      # 存托凭证改了兑换比例，不是真的拆股
    ratio = float(c['ratio'].strip('x') or 1); cur = c['cur'] or 'USD'
    up, dn = k_split, (lambda f, e: ratio / k_split(f, e))   # 股数乘、每股数除；一份存托凭证 = ratio 股
    us, uu = f'{cur}/shares', cur
    ann = bool(c['annual'])
    turn = lambda A: {**{e: (v, f, 1) for e, (v, f) in annual(A).items()}} if ann else quarters(A)
    np, sp = [merge([first(F, g, *a) for g in tags]) for tags, a in ((NI, (uu,)), (SH, ('shares', up)))]
    def eps(g):      # 财报里偶尔把每股数填错（-0.10 填成 -100），和净利润÷股数差 20 倍以上的不用
        fix = lambda q, w: (-w[0], *w[1:]) if q in np and q in sp and np[q][0] < 0 < w[0] and abs(w[0] * sp[q][0] / ratio / -np[q][0] - 1) < .3 else w      # 亏损写成了正数
        A = first(F, g, us, dn); top = max((e for _, e in A), default='')      # 最近一年半的，公司事后更正过就用更正后的数，不然拿全年减前三季会错；申报日仍记第一次
        for (a, e), (v, f) in latest(F, g, us).items():
            if a and gap(e, top) < 560: A[a, e] = (v * dn(f, e), A[a, e][1])
        return {q: fix(q, w) for q, w in A.items() if not (q in np and q in sp and sp[q][0] > 0 and abs(w[0]) > 20 * abs(np[q][0] / sp[q][0] * ratio) + 1)}
    if t == 'BRK-B':      # 2021 年以前的财报只填 A 类股的每股盈利，一股 A 等于 1500 股 B
        eps0 = eps; eps = lambda g: {q: (w[0] / 1500, *w[1:]) if abs(w[0]) > 200 else w for q, w in eps0(g).items()}
    E = merge([turn(eps(g)) for g in EPS])
    N = merge([turn(first(F, g, uu)) for g in NI])
    shares = {}
    for g in SH:
        best = {}; base = first(F, SH[3], 'shares', up) if g == SH[0] else {}      # 摊薄股数不会比基本股数少一大截。少了的，是只填了其中一类股（如 UHAL 只填有投票权的）
        for (s, e), (v, f) in first(F, g, 'shares', up).items():
            if s and v > 0 and v > .5 * base.get((s, e), (0,))[0] and (e not in best or gap(s, e) < best[e][0]): best[e] = (gap(s, e), v / ratio)
        for e, (_, v) in best.items(): shares.setdefault(e, v)
    for e, v in N.items():      # 封面股数兜底
        if e not in shares:
            a = [(z, w[0]) for (_, z), w in first(F, OUT, 'shares', up).items() if 0 <= gap(e, z) <= 120 and w[0] > 0]
            if a: shares[e] = min(a)[1] / ratio
    guess = {e: N[e][0] / E[e][0] for e in E if e in N and abs(E[e][0]) > .02 and N[e][0] / E[e][0] > 0}
    near = lambda e: st.median(guess[x] for x in sorted(guess, key=lambda x: abs(gap(x, e)))[:5]) if guess else st.median(shares.values())
    for e, v in shares.items():      # 有的公司把“千股”“百万股”直接填成了股
        q = near(e) / v
        for f in (1e6, 1e3):
            if q > f / 8 and q < f * 8: shares[e] = v * f; break
            if 1 / q > f / 8 and 1 / q < f * 8: shares[e] = v / f; break
        else:
            if not .02 < q < 50: shares[e] = near(e)
    ks = sorted(shares)
    for x, y, z in zip(ks, ks[1:], ks[2:]):      # 夹在中间、只有一季对不上的股数
        if gap(x, z) < 400 and .8 < shares[z] / shares[x] < 1.25 and not .4 < shares[y] / shares[x] < 2.5: shares[y] = shares[x]
    for e in E:
        if e not in shares and e in N and abs(E[e][0]) > .02 and N[e][0] / E[e][0] > 0: shares[e] = N[e][0] / E[e][0]
    for e in N:
        if e not in E and shares.get(e): E[e] = (N[e][0] / shares[e], N[e][1], 1)
    if not ann:      # 第四季是全年减前三季。年中刚上市或大量增发的，股数差太多，相减会错，改用当季净利润÷股数
        direct = {e for g in EPS for (s0, e) in eps(g) if s0 and gap(s0, e) <= 125}
        for e in [e for e in E if e not in direct and e in N]:
            y = next((x for x in sorted(shares) if 60 <= gap(e, x) <= 125 and x in direct), None)
            if y and shares.get(e) and not 1 / 1.15 < shares[y] / shares[e] < 1.15:
                w = N[e][0] / shares[y]
                if abs(w - E[e][0]) > max(.1, .25 * abs(w)): E4.append((t, e, round(E[e][0], 2), round(w, 2), round(shares[y] / shares[e], 2))); E[e] = (w, *E[e][1:])
        for e, v in Q4.get(t, {}).items():      # 公告里写明了第四季实际数的，直接用
            if e in E and e not in direct: E[e] = (v * dn(E[e][1], e), *E[e][1:])
    if t in UNITS and not ann:      # 合伙结构的公司：净利润取整家公司的，除以全部份额
        for e, v in quarters(first(F, 'ProfitLoss', uu)).items(): N[e] = (*v, 1); shares[e] = UNITS[t] / ratio; E[e] = (v[0] / shares[e], v[1], 1)
    if px[0][0] > iso_ago(str(D.date.today()), 540) and N and not ann and min(v[1] for v in N.values()) > iso_ago(str(D.date.today()), 540):      # 刚上市的（破产重组后重新挂牌、早就在交财报的不算）：上市前后股数差很多（优先股转普通股、发新股），有的季度连股数都没披露。上市前和上市当季的每股数按现在的股数重算
        s1 = shares.get(max(N))
        for e in N:
            if s1 and (e not in E or e < iso_ago(px[0][0], -95) and not 1 / 1.15 < (shares.get(e) or 0) / s1 < 1.15): E[e] = (N[e][0] / s1, N[e][1], 1); shares[e] = s1
    if t == 'JEF':      # 无投票权股份不在摊薄股数里，用净利润倒推
        shares = {e: N[e][0] / E[e][0] if e in N and E[e][0] > .2 else v for e, v in shares.items()}
    flow = lambda tags, pick=None: merge([turn(first(F, g, uu)) for g in tags], pick)
    CF, RV, SB, cx = flow(OCF), flow(REV, max), flow(SBC), {}
    for g in CAPEX:      # 有的公司年中换科目，先按同一段时间合并，再拆成单季
        for q, w in first(F, g, uu).items():
            if q not in cx or w[0] > cx[q][0]: cx[q] = w
    if t == 'DAL':
        a = first(F, PLANE, uu); cx = {q: (w[0] + a[q][0], w[1]) for q, w in first(F, 'PaymentsToAcquireOtherProductiveAssets', uu).items() if q in a}
    CX = turn(cx)
    if group == '银行':
        a, b = flow([NII]), flow([NON])
        for e in a:
            if e not in RV and e in b: RV[e] = (a[e][0] + b[e][0], a[e][1])
    inst = lambda tags: merge([{e: v for (s, e), v in first(F, g, uu).items() if not s} for g in tags])
    QE, GD, IN = inst(EQ), inst(GW + [GWA] if t == 'HSBC' else GW), inst(IA)
    ks, wrong = sorted(QE), []
    for x, y, z in zip(ks, ks[1:], ks[2:]):      # 只有一季差了好几倍的净资产是填错了，不用
        if gap(x, z) < 400 and QE[x][0] > 0 and .7 < QE[z][0] / QE[x][0] < 1.4 and not .2 < QE[y][0] / QE[x][0] < 5: wrong.append(y)
    for y in wrong: del QE[y]
    # 优先股：同一天有几个数就取最大的（有的只填面值）。清算价值是账面金额 10 倍以上，说明账面填的是面值，改用清算价值
    PV, LV = {}, {}
    for g, to in [(g, PV) for g in PREF + [PDOC]] + [(LIQ, LV)] + ([(OEI, PV)] if t == 'HSBC' else []):
        for (s0, e), (v, _) in first(F, g, uu).items():
            if not s0: to[e] = max(v, to.get(e, 0))
    for (_, e), (v, _) in first(F, TSO, 'shares').items():
        if v > 0: LV.pop(e, None)
    left = {e: v for (s0, e), (v, _) in first(F, PSO, 'shares').items() if not s0}
    def yearly(d, e):      # 平时只在年报里披露的，季报沿用上一份年报的数
        z, w = max((y for y in d if y < e), default=None), min((y for y in d if y > e), default=None)
        if z and w and d[w] and .7 < d[z] / d[w] < 1.4 and gap(z, w) < 1100: return d[z]      # 中间几季换了标签，前后差不多，沿用之前的
        return d[z] if z and gap(z, e) < 300 and (left.get(e, 0) > 0 or not any(60 < gap(y, z) < 330 for y in d)) else 0
    def pref(e):
        if t in NOPREF: return 0
        v, l = PV[e] if e in PV else yearly(PV, e), LV[e] if e in LV else yearly(LV, e)
        real = any(0 <= gap(y, e) < 800 and w > .1 * l for y, w in PV.items())      # 最近两年填过真实金额，现在的 0 就是已经赎回
        return l if l > 10 * v and not real else v
    held = {e: v / ratio for g in ((OUT, CSO) if t == 'HSBC' else (CSO,)) for (_, e), (v, _) in first(F, g, 'shares', up).items()}
    # 每股净资产按期末股数算（公司公布的也是这样）。金融公司只要期末股数齐全就用；其他公司只在增发很快时用
    back = [e for e in QE if e in shares and gap(e, max(QE)) <= WINDOW + 400]
    if group in FIN and t != 'HSBC':      # 有些银行季报里不填期末股数，改用封面上离季末最近的股数
        cover = {e: v / ratio for (_, e), (v, _) in first(F, OUT, 'shares', up).items()}
        for e in back:
            z = min((d for d in cover if -5 <= gap(e, d) <= 60), key=lambda d: abs(gap(e, d)), default=None)
            if e not in held and z: held[e] = cover[z]
    rat = {e: held[e] / shares[e] for e in back if e in held and .85 < held[e] / shares[e] < 1.1}      # 差太多的是把已发行股数填成了流通股数
    full = group in FIN and len(rat) >= .7 * len(back) > 0 and max(back) in rat
    def inst_sh(e, s):
        if s and 1.25 < held.get(e, 0) / s < 30: return held[e]
        return s * rat[min(rat, key=lambda z: abs(gap(z, e)))] if s and full and e >= min(back) else s
    inv_tags = INV.get(t); autos = {g: flow([g]) for g in (AUTO if inv_tags is None else inv_tags)}
    # 停止经营业务的正负号有时填反：每股的同一项方向相反，而且「总数 − 持续经营」也站在每股那边，就改过来
    def signed(g):
        A = first(F, g, uu); pp = [first(F, x, uu + '/shares') for x in DPS]; tt, cc = first(F, 'EarningsPerShareDiluted', uu + '/shares'), first(F, 'IncomeLossFromContinuingOperationsPerDilutedShare', uu + '/shares')
        for k, (v, f) in A.items():
            w = next((x[k][0] for x in pp if k in x), 0)
            if v * w < 0 and abs(w) >= .03 and k in tt and k in cc and abs(tt[k][0] - cc[k][0] - w) < .015: A[k] = (-v, f); FLIP.append((t, *k, v / 1e6, w))
        return A
    biz, disc, imp = flow(BIZ), merge([turn(signed(g)) for g in DISC]), merge([flow([GWI[0]]), flow([GWI[1]])], max)
    if t == 'SEDG': biz = {e: (-w[0], *w[1:]) for e, w in biz.items()}      # 出售业务的亏损填成了正数
    for e, v in IMPFIX.get(t, {}).items(): imp[e] = (v, *imp.get(e, (0, e, 1))[1:])
    man, tx = MANUAL.get(t, {}), TAXONE.get(t, {}); ot = {}
    for e, v, *_ in ONCE.get(t, []):
        if e in E: ot[e] = ot.get(e, 0) + v * dn(E[e][1], e) / ratio
    # 停止经营业务的亏损里常常已经含了商誉减值，两样都加回就重复了。两种算法里，取跟前后几季更接近的那种
    for e in [e for e, w in imp.items() if w[0] > 0 and disc.get(e, (0,))[0] < -.4 * w[0] and e in E and shares.get(e)]:
        near4 = [E[y][0] * shares[y] - disc.get(y, (0,))[0] + imp.get(y, (0,))[0] for y in E if y != e and abs(gap(y, e)) < 400 and shares.get(y)]
        if not near4: continue
        a = E[e][0] * shares[e] - disc[e][0]; ref = st.median(near4)
        if abs(a - ref) < abs(a + imp[e][0] - ref): TWICE.append((t, e, imp[e][0] / 1e6, disc[e][0] / 1e6, a / 1e6, ref / 1e6)); imp[e] = (0, *imp[e][1:])
    for e in BIZFIX.get(t, []): biz.pop(e, None)
    # 全年数先公布，前几季的数后来才按新口径公布，相减就混了口径。扣掉后反而离前后几季更远的，不扣
    for e in [e for e, w in disc.items() if w[0] and e in E and shares.get(e)]:
        if ann or not any(mixed(first(F, g, uu), e) for g in DISC): continue
        near4 = [E[y][0] * shares[y] - disc.get(y, (0,))[0] + imp.get(y, (0,))[0] for y in E if y != e and abs(gap(y, e)) < 400 and shares.get(y)]
        if len(near4) < 3: continue
        a = E[e][0] * shares[e] + imp.get(e, (0,))[0]; ref = st.median(near4); MIXED.append((t, e, disc[e][0] / 1e6, a / 1e6, ref / 1e6, abs(a - ref) <= abs(a - disc[e][0] - ref)))
        if MIXED[-1][-1]: disc[e] = (0, *disc[e][1:])
    # 同一时段的出售业务、投资损益，前后两次申报正负号相反（康明斯 2024 年第一季把赚的 13.33 亿填成了亏）。两个版本都算，后来那个明显更接近前后几季的才换
    for g, d in [(BIZ[0], biz)] + list(autos.items()):
        A, Z = first(F, g, uu), latest(F, g, uu)
        bad = {k[1] for k in A if A[k][0] * Z[k][0] < 0 and .7 < abs(A[k][0] / Z[k][0]) < 1.43}
        if not bad: continue
        z = turn(Z)
        for e in [e for e in d if e in bad and e in z and e in E and shares.get(e) and abs(z[e][0] - d[e][0]) > 0]:
            near4 = [E[y][0] * shares[y] - disc.get(y, (0,))[0] + imp.get(y, (0,))[0] for y in E if y != e and abs(gap(y, e)) < 400 and shares.get(y)]
            if len(near4) < 3: continue
            k = 1 - tax(e); a = E[e][0] * shares[e] - disc.get(e, (0,))[0] + imp.get(e, (0,))[0]; ref = st.median(near4); mid = st.median(abs(v) for v in near4)
            if abs(z[e][0] - d[e][0]) * k > .1 * mid and abs(a - z[e][0] * k - ref) < .5 * abs(a - d[e][0] * k - ref): SIGN.append((t, g[:24], e, d[e][0] / 1e6, z[e][0] / 1e6, a / 1e6, ref / 1e6)); d[e] = (z[e][0], *d[e][1:])
    # 出售业务的收益常常已经含在停止经营业务里，两样都去掉就重复了。不单独去掉它反而跟前后几季接近得多的，就不去掉
    for e in [e for e, w in biz.items() if e in E and shares.get(e) and disc.get(e, (0,))[0] * w[0] > 0 and abs(disc[e][0]) > .4 * abs(w[0])]:
        near4 = sorted((abs(gap(y, e)), E[y][0] * shares[y] - disc.get(y, (0,))[0] + imp.get(y, (0,))[0]) for y in E if y != e and abs(gap(y, e)) < 400 and shares.get(y))
        if len(near4) < 3: continue
        w = biz[e][0] * (1 - tax(e)); a = E[e][0] * shares[e] - disc.get(e, (0,))[0] + imp.get(e, (0,))[0]; ref = st.median(v for _, v in near4); mid = st.median(abs(v) for _, v in near4)
        if abs(w) > .5 * mid and abs(a - ref) < .4 * abs(a - w - ref): BIZ2.append((t, e, w / 1e6, disc.get(e, (0,))[0] / 1e6, a / 1e6, (a - w) / 1e6, ref / 1e6)); biz[e] = (0, *biz[e][1:])
    ends = sorted(E); rows = []; n = 1 if ann else 4
    for i, e in enumerate(ends):
        q = [e] if ann else four(ends, e)
        if not q or e < (c['start'] or '0') or (not ann and (e in STUB.get(t, []) or any(0 < gap(z, e) <= 10 and four(ends, z) for z in ends))): continue      # 同一季写了两个相近的截止日，只留一条
        ttm = sum(E[x][0] for x in q); s = shares.get(e) or next((shares[x] for x in reversed(q) if x in shares), None)
        tot = lambda d: sum(d[x][0] for x in q) if all(x in d for x in q) else None
        part = lambda d: sum(d[x][0] for x in q if x in d)
        if inv_tags is None: inv = next((v for v in (part(autos[g]) for g in AUTO) if v), 0)
        else: inv = sum(part(autos[g]) for g in inv_tags)
        use = [g for g in AUTO if inv and part(autos[g]) == inv][:1] if inv_tags is None else inv_tags      # 同一笔投资涨跌常常填在两个科目里，只剔一次
        items = [inv + sum(man.get(x, 0) for x in q), part(biz), -part(imp), part(disc), sum(tx.get(x, 0) for x in q), sum(ot.get(x, 0) for x in q) * (s or 0)]
        per = lambda v: v / s if v is not None and s else None
        cnt = [shares.get(z) for z in q]; mix = bool(not ann and s and all(cnt) and q[0] > px[0][0] and max(cnt) < 3 * min(cnt) and not .87 < sum(cnt) / 4 / s < 1.15)      # 上市前的股数没有意义，不这样算
        def ps(d, v):      # 一年里股数变化很大的（合并、大量增发），每季各除各的股数再相加，跟每股盈利的算法一样
            return sum(d[z][0] / shares[z] for z in q) if mix and all(z in d for z in q) else per(v)
        one = lambda d, y: d[y][0] if y in d else 0
        known = max(E[x][1] for x in q)
        def clean(day):
            """去掉一次性项目以后的每股盈利。有的公司后来才把一块业务改列成停止经营，回头补报往年的数。给了 day 就只算那天以前已经公布的，旧记录用这个"""
            amt = lambda d, x: d[x][0] if x in d and (not day or d[x][1] <= day) else 0
            return ttm - (sum((sum(amt(autos[g], x) for g in use) + man.get(x, 0) + amt(biz, x)) * (1 - tax(x)) - amt(imp, x) + amt(disc, x) + tx.get(x, 0) for x in q) + items[5]) / s + sum(twice(x, day) for x in q) if s else ttm
        # 分拆前的季度，每股数按股价的折算比例缩小过，为的是去掉分出去的业务。公司后来重列、已经把那块业务单独减掉的，不能再缩一次
        def twice(x, day):
            w = disc.get(x)
            if not w or not s or day and w[1] > day: return 0
            k = 1
            for d, f in spins:
                if x < d <= w[1]: k *= f
            if k == 1 or abs(w[0]) < max(.03, .15 * (k - 1)) * abs(E[x][0]) * s: return 0      # 停止经营的金额太小，说明分出去的那块并没有重列进来
            amt = lambda d: d[x][0] if x in d and (not day or d[x][1] <= day) else 0
            return (k - 1) * (E[x][0] - ((sum(amt(autos[g]) for g in use) + man.get(x, 0) + amt(biz)) * (1 - tax(x)) - amt(imp) + w[0] + tx.get(x, 0)) / s - ot.get(x, 0))
        if s: items[3] -= sum(twice(x, '') for x in q) * s
        core = clean('')
        bv = QE.get(e, (None,))[0]; pf = pref(e)
        z = inst_sh(e, s); pb = lambda v: v / z if v is not None and z else None
        bv = pb(bv - pf) if bv is not None else None
        tb = bv - pb(GD.get(e, (0,))[0] + IN.get(e, (0,))[0]) if bv is not None else None
        rows.append(dict(end=e, filed=max(E[x][1] for x in q), E=ttm, e=core, a=clean(known), B=bv, b=tb, C=ps(CF, tot(CF)), S=ps(RV, tot(RV)), sb=ps(SB, tot(SB)), cx=ps(CX, year(cx, e) if tot(CX) is None else tot(CX)), n=sum(cnt) / len(cnt) if all(cnt) else None, mix=mix, items=items, sh=z and z / spun(e), q=[E[x][0] - ((sum(autos[g][x][0] for g in use if x in autos[g]) + man.get(x, 0) + one(biz, x)) * (1 - tax(x)) - one(imp, x) + one(disc, x) + tx.get(x, 0)) / s - ot.get(x, 0) + twice(x, '') if s else E[x][0] for x in q], qr=[E[x][0] for x in q], qe=q))
    if not rows: raise ValueError('没有可用的财报')
    rows.sort(key=lambda r: (r['filed'], r['end']))
    born = {}      # 每个财报截止日第一次出现在哪天的财报里
    for g in EQ + OCF + NI:
        for u in F.get(g, {}).values():
            for _, e, _, f in u:
                if e not in born or f < born[e]: born[e] = f
    # 现金流、营收是整家公司的，每股数用的却只是上市的那类股。别人还占着不少的，只算归本公司股东的那一份。
    # 管理层或原股东直接持有运营公司份额的（UPC），按净利润里归本公司的比例；子公司有外部股东的，只扣掉分给他们的利润（利润很薄时，按比例算会失真）
    NP, PL = flow([NI[2], NI[3], NI[1]]), flow([NI[4]]); mine = []
    if t in UPC and group not in FIN:      # 有的没标合并净利润，用税前利润减所得税
        A, B = flow(PRE), flow(TAXES); PL = {**{e: (A[e][0] - B[e][0], *A[e][1:]) for e in A if e in B}, **PL}
    if group not in FIN and group != '房地产信托':
        for x in rows:
            q = [x['end']] if ann else four(ends, x['end']) or []; n, p, k = [sum(d[z][0] for z in q) if q and all(z in d for z in q) else 0 for d in (NP, PL, CF)]
            mine.append((n / p if p and .05 < n / p <= 1.02 else None) if t in UPC else 1 - (p - n) / k if n and p and k > 0 and 0 <= p - n < .8 * k else None)
        ok = [v for v in mine if v]
        if len(ok) >= 4 and st.median(ok) < .95:      # 单看四季会被一次性项目带偏，取当时最近四个数的中位数
            for i, x in enumerate(rows):
                a = [v for v in mine[:i + 1] if v][-4:] or ok[:1]; x['own'] = min(1, st.median(a))
                for k in ('C', 'S', 'sb', 'cx') if t in UPC else ('C', 'cx'): x[k] = x[k] and x[k] * x['own']
                if t in UPC and x['sh']:      # 一次性项目也是整家公司的，只剔除归本公司股东的那一份（公告里人工核对的本来就是每股数，不用折）
                    h = x['items'][5] / x['sh']; x['e'], x['a'] = [x['E'] - (x['E'] - v - h) * x['own'] - h for v in (x['e'], x['a'])]
                    x['items'] = [v and v * x['own'] for v in x['items'][:5]] + x['items'][5:]
    late = 300 if ann else 150
    for x in rows:
        if gap(x['end'], x['filed']) > 100 and gap(x['end'], born.get(x['end'], x['filed'])) >= 15: x['filed'] = min(x['filed'], born.get(x['end'], x['filed']))
    rows = [x for x in rows if gap(x['end'], x['filed']) <= late or x['end'] == max(y['end'] for y in rows)]      # 事后才补披露的老季度，当时没人看得到
    rows.sort(key=lambda r: (r['filed'], r['end']))
    rows = [r for i, r in enumerate(rows) if all(r['end'] > y['end'] for y in rows[:i])]
    dates = [x[0] for x in px]; stale = 480 if ann else 200
    for y, z in zip(rows, rows[1:]) if ann else []:      # 人工补的季度有的只补了盈利，其他几项沿用当时最近一次公布的数
        z['kept'] = {}
        for k in 'BbCS' if z['end'] in c.get('hand', []) else '':
            a = y.get('kept', {}).get(k, y['end'])      # 这个数原来是哪一期的，最多沿用一年
            if z[k] is None and y[k] is not None and gap(a, z['end']) <= 380: z[k] = y[k]; z['kept'][k] = a
    if cur != 'USD':
        fd = sorted(fx[cur]); fa = [fx[cur][d] for d in fd]
        rate = [fa[max(0, bisect.bisect_right(fd, d) - 1)] for d in dates]
    else: rate = None
    fq = FFO.get(t, {}).get('q', {}); qn = lambda e: int(e[:4]) * 4 + (int(e[5:7]) + 2) // 3 - 1
    for y, x in zip([None] + rows, rows):
        z = [fq.get(f'{n // 4}Q{n % 4 + 1}') for n in range(qn(x['end']) - 3, qn(x['end']) + 1)]; x['F'] = sum(z) if None not in z else None
        if fq and x['F'] is None and x is rows[-1] and y and y['F']: x['F'] = y['F']; x.setdefault('kept', {})['F'] = y['end']; FFO_OLD.append((t, y['end']))      # 新财报的营运资金还没抄，先用上一期的，页面上写明
    M = {k: [] for k in 'EeaBbCSF'}; j = -1; J = []
    for i, (dt, p) in enumerate(px):    # 每天只用当天之前已经公布的数字
        while j + 1 < len(rows) and (rows[j + 1]['filed'] < dt or i == len(px) - 1): j += 1      # 最新一天一律用最新财报，跟每股盈利对得上
        x = rows[j] if j >= 0 and gap(rows[j]['end'], dt) < stale else None; f = rate[i] if rate else 1; J.append(x)
        for k in M: M[k].append(p * f / x[k] if x and x[k] and x[k] > 0 else None)
    # 营运资金的历史够 3 年，最新一期就用它当尺子；往年的记录仍是经营现金流
    ffo = bool(rows[-1]['F']) and sum(z is not None for z in M['F'][bisect.bisect_left(dates, iso_ago(dates[-1], WINDOW)):]) >= 700; rows[-1]['ffo'] = ffo; base = order
    def snap(n, dt):
        order = 'F' if ffo and dt is None else base
        i = bisect.bisect_right(dates, dt) if dt else len(dates) - 1
        if i >= len(dates): return None
        x = rows[n]; dd, price = px[i]; f = rate[i] if rate else 1
        s = bisect.bisect_left(dates, iso_ago(dd, WINDOW)); old = [y for y in rows[:n + 1] if gap(y['end'], x['end']) <= WINDOW]
        div = sum(a for z, a in divs if iso_ago(dd, 365) < z <= dd and a <= .08 * price)      # 一次就发掉股价 8% 以上的是特别分红，不会年年有，不往后推
        last = c.get('last') if dt is None else None      # 上次更新时的财报和尺子
        now_e = 'a' if dt else 'e'      # 旧记录只用当时已经公布的数，最新一期用现在知道的
        def run(key):
            # 还是同一期财报时，不因为倍数的起伏刚好越过 2 倍这条线就换尺子：原来用的放宽到 2.1，上次没通过的（包括看不清的）要降到 1.9
            wild = 2 if not last or last[0] != x['end'] or last[1] not in order or key.upper() not in order else 1.9 if last[2] == '看不清' else 2.1 if key.upper() == last[1] else 1.9 if order.index(key.upper()) < order.index(last[1]) else 2
            vals = [y[key] / f for y in old if y[key] is not None]
            return judge('E' if key == 'a' else key.upper(), price, x[key] / f if x[key] is not None else None, [y for y in M[key][s:i + 1] if y], vals or [0], div, [y[key] for y in old if y[key] is not None and gap(y['end'], x['end']) < 1080] or [0], wild)
        core = raw = None; skip = ''
        for k in order:
            a = run({'E': now_e, 'B': 'b'}.get(k, k)); b = run(k)
            if k == 'B' and a['why'] and not b['why']: a = b      # 有形净资产不能用（商誉太大），退回账面净资产
            if core is None or not a['why']: core, raw, prev = a, b, core
            if not a['why'] or k == order[0] == 'E' and a['why'] == '数字突然暴增': break      # 盈利暴增的不换尺子，下面改用增长倒推
            if not skip: skip = a['why']
        # 先看盈利的公司，盈利刚暴增就改用增长倒推。周期股先看市净率，不走这条路。市盈率忽高忽低的也不走：
        # 用旧记录试过，按过去盈利倒推，判便宜的只有 36.5% 跑赢大盘，还不如判偏贵的 47.5%
        if order[0] == core['k'] == 'E' and core['why'] == '数字突然暴增':
            for o in (core, raw):
                if o['why'] == '数字突然暴增': backward(o, price, div)
        # 换了尺子的，再用盈利和现金流各问一次：两样都要连续十年每年增长 18% 以上才撑得住现价，原来的“中间”改成“偏贵”，“便宜”改成“中间”
        if core['k'] in 'CS' and core['k'] != order[0] and core['v'] in ('便宜', '中间') and x['C'] and x['C'] > 0 \
           and all(need_growth(price, v / f, div, EXIT_PE) > .18 for v in (x[now_e], x['C']) if v and v > 0):
            core.update(v='偏贵' if core['v'] == '中间' else '中间', why='按现在赚的钱算太贵'); raw.update(v=core['v'], why=core['why'])
        if any(q >= 1.15 and iso_ago(x['end'], 365) < d <= dd for d, q in spins):      # 一年内拆出去一大块业务，前后没法比
            for o in (core, raw): o.update(v='看不清', why='刚拆分出一块业务', lo=None, hi=None)
        if t in MERGED and iso_ago(dd, 365) < MERGED[t] <= dd:
            for o in (core, raw): o.update(v='看不清', why='刚和别家合并', lo=None, hi=None)
        roe = x['E'] / x['B'] if x['B'] and x['B'] > 0 else None
        if core['k'] == 'B' and core['v'] == '便宜' and group in ('银行', '保险'):
            h = [y['E'] / y['B'] for y in old if y['B'] and y['B'] > 0]
            if roe is not None and roe < .6 * st.median(h): core.update(v='看不清', why='赚钱能力明显变差')
        o = dict(t=t, end=x['end'], filed=x['filed'], date=dd, price=price, items=x['items'], core=core, raw=raw, swap=skip if core['k'] != order[0] else '', roe=roe, i=i, s=s, x=x, f=f, div=div)
        fut = str(D.date.fromisoformat(dd) + D.timedelta(365)); a = bisect.bisect_left(dates, fut)
        o['x12'] = round((adjc[dates[a]] / adjc[dd] - spy[dates[a]] / spy[dd]) * 100, 1) if a < len(dates) and all(z in adjc and z in spy for z in (dd, dates[a])) else None
        return o
    hist = [flat(o) for n in range(len(rows)) if rows[n]['filed'] >= '2011-01-01' and rows[n]['filed'] <= dates[-1] and (o := snap(n, rows[n]['filed']))]
    o = snap(len(rows) - 1, None); x = o['x']
    if gap(x['end'], o['date']) > stale: raise ValueError(f"最近财报停在 {x['end']}")
    ruler = []
    kb = ('b' if x['b'] and abs(o['core']['x'] * o['f'] - x['b']) < 1e-9 * abs(x['b']) + 1e-9 else 'B') if o['core']['k'] == 'B' and o['core']['x'] else 'b' if group in FIN else 'B'      # 跟下结论用的是同一种净资产
    for k in ('e', kb, 'F' if ffo else 'C', 'S'):
        w = [y for y in M[k][o['s']:o['i'] + 1] if y]; v = M[k][o['i']]
        ruler.append([sig(v), round(100 * sum(y < v for y in w) / len(w)) if v and len(w) >= 500 else None])
    # 过去 5 年每天的股价，相当于“之后一年实际赚到的盈利”的多少倍。拿它跟“现价 ÷ 未来一年预测”比，才是同一种比法
    fk = 'F' if ffo else 'C' if group == '房地产信托' else 'e'      # 房地产信托看现金流，其他看盈利
    ahead = [next((y[fk] for y in rows if 350 <= gap(z['end'], y['end']) <= 380), None) for z in rows]; j, w = -1, []
    for i, (dt, p) in enumerate(px):
        while j + 1 < len(rows) and rows[j + 1]['filed'] < dt: j += 1
        if i >= o['s'] and j >= 0 and ahead[j] and ahead[j] > 0 and gap(rows[j]['end'], dt) < stale: w.append(p * (rate[i] if rate else 1) / ahead[j])
    w.sort(); fwd = [sig(pct(w, z)) for z in (.25, .5, .75)] if len(w) >= 500 and ahead[-1] is None and all(z is None or z > 0 for y, z in zip(rows, ahead) if gap(y['end'], x['end']) < 1080) else [None] * 3
    extra = [money(x['E'] / o['f']), money(x['sb'] / o['f']) if x['sb'] and x['S'] and 0 < x['sb'] < .5 * x['S'] else None, *fwd, round(o['div'], 2), money(x['e'] / o['f']), [money(v) for v in o['core']['far']] if o['core'].get('far') else 0, money(x['cx'] / o['f']) if x['cx'] is not None and x['cx'] >= 0 else None]
    # 往年的一次性项目没有逐家人工核过。某一季跟前后各季都差很多，这一年就标 1，不拿来算增速
    Qe = {}
    for y in rows: Qe.update(zip(y['qe'], y['q']))
    qk = sorted(Qe); at = lambda e, d: next((Qe[z] for z in qk if abs(gap(e, z) - d) <= 20), None)
    def odd(y):
        if read(y): return 0
        for e in y['qe']:
            i = qk.index(e); p3, n3 = qk[max(0, i - 3):i], qk[i + 1:i + 4]
            ref = [v for v in (at(e, -365), at(e, 365), st.mean(Qe[z] for z in p3) if len(p3) == 3 else None, st.mean(Qe[z] for z in n3) if len(n3) == 3 else None) if v is not None]
            df = [Qe[e] - v for v in ref]
            if len(df) > 2 and (min(df) > 0 or max(df) < 0) and min(map(abs, df)) > max(.25 * abs(sum(y['q'])), .5 * st.median(abs(Qe[z]) for z in qk[max(0, i - 4):i + 5])): return 1
        return 0
    # 今年人工去掉过一次性项目、去年没有核过，而且会让增速差 10 个百分点以上的，标 2：今年和去年不能直接比
    prev = next((y for y in rows if 350 <= gap(y['end'], x['end']) <= 380), None); fix = sum(ot.get(z, 0) for z in x['qe'])
    read = lambda y: t in READ and READ[t][0] <= y['qe'][0] and y['qe'][-1] <= READ[t][1]
    uneven = bool(prev and not read(prev) and prev['e'] > 0 and abs(fix) >= .1 * prev['e'] and not any(z in ot for z in prev['qe']))
    # 自己的过去：最近六年，每年同一季的四季合计、公布时的倍数（最新一年用现价）。中间拆出过一大块业务就到那里为止
    own = []
    for n in range(6):
        y = min(rows, key=lambda z: abs(gap(z['end'], x['end']) - 365.25 * n))
        if abs(gap(y['end'], x['end']) - 365.25 * n) > 40 or any(q >= 1.15 and iso_ago(y['end'], 365) < d <= o['date'] for d, q in spins): break
        k = o['i'] if y is x else bisect.bisect_right(dates, y['filed'])
        v = None if fk in y.get('kept', {}) or y[fk] is None else y[fk] / o['f']; w = M[fk][k] if k < len(dates) and v else None
        if own and any(shares.get(a) and shares.get(b) and shares[b] > 3 * shares[a] for a, b in zip(y['qe'], y['qe'][1:])): break      # 上市前后股数差好几倍，每股数没有意义
        if own and (y['filed'] <= px[0][0] or iso_ago(y['end'], 365) < px[0][0] and v is not None and v <= 0): break      # 上市以前的亏损，当时股数很少，每股数没有意义
        if w is not None and w < .3: v = w = None      # 一年赚的钱是股价的 3 倍以上，多半是每股数的单位错了，不显示
        flag = 0 if y is x or fk in 'CF' or ann else (4 if odd(y) else 2) if n == 1 and uneven else 1 if odd(y) else 0      # 4 是两样都有
        own.append([y['end'], money(v), sig(w)] + [flag] * (flag > 0))
    while fk == 'F' and len(own) > 1 and own[-1][1] is None: own.pop()      # 营运资金只抄到 2022 年前后，更早的不留空行
    if len(own) > 1 and any(spun(y[0]) != 1 for y in own[1:]): own[0].append(3)      # 往年的数按分拆比例折过
    extra.append(own)
    # 每股盈利的增长拆成两半：利润总额涨了多少、股数变了多少
    y = min(rows, key=lambda z: abs(gap(z['end'], x['end']) - 365)); more = None
    if len(own) > 1 and fk == 'e' and own[1][1] and own[1][1] > 0 and x['e'] > 0 and x['n'] and y['n'] and y['e'] > 0 and own[1][0] == y['end']:
        more = [round(x['e'] * x['n'] / (y['e'] * y['n']) - 1, 3), round(x['n'] / y['n'] - 1, 3)]
    extra.append(more)
    # 借款、付息能力和利润率历史。只列事实，不参与下结论
    bs = c.get('sheet') or {}; pf = bs.get('prof') or ['', '']
    if pf[0] != 'GrossProfit' and group in ('能源', '公用事业', '房地产信托', '航空旅游', '餐饮', '电信'): pf = ['', pf[1]]      # 这些行业表上那行“成本”只是一部分（买气的钱、直营店的食材），减出来不是毛利；公司自己列了毛利才用
    def raw(tags):      # 每个科目各自算，不混着拼。两个版本：最后改过的、首次公布的。末尾放一份拼起来的，单个科目都凑不齐一年时才用
        a = [(latest(F, g, uu), first(F, g, uu)) for g in tags if g in F]
        return a + [tuple({k: v for z in reversed(a) for k, v in z[n].items()} for n in (0, 1))] * (len(a) > 1)
    LAW = 'RevenueFromContractWithCustomerIncludingAssessedTax'      # 烟草公司把代收的烟税也算进这个科目，有不含税的就不用它
    RR, GG, II, CC = raw([g for g in REV if g != LAW] + [LAW]), raw([pf[0]] if pf[0] else []), raw(INTR), raw(OCF)
    # 营业利润；表上没有就用税前利润；税前利润也没单列就用净利润加回所得税（房地产信托基本不交所得税）
    KINDS = [('O', raw([pf[1]]))] if pf[1] else []
    tt, dd = (raw(z)[-1:] or [({}, {})] for z in (TAXES, DISC))
    KINDS += [('P', raw(PRE)), ('P', [tuple({k: (v[0] + (z[k][0] if k in z else 0), v[1]) for k, v in m.items() if (k in z or group == '房地产信托') and not (k in d and d[k][0])} for m, z, d in zip(n, tt[0], dd[0])) for n in raw([g for g in NI if 'ProfitLoss' in g] + ['NetIncomeLoss'])])]
    V, C = {}, {}; law = RR[-2 if len(RR) > 1 else -1] if LAW in F and RR else None
    cut = next((d for d, q in spins if q >= 1.15 and iso_ago(x['end'], 365) < d <= o['date']), '')      # 最近一年里拆出过业务
    def full(A, e): return max((w for (a, b), w in A.items() if a and b == e and 350 < gap(a, b) < 380), key=lambda w: w[1], default=None)      # 正好是一个完整财年
    def parts(A, e):
        if (id(A),) not in C: C[id(A),] = turn(A)
        d = C[id(A),]; q = None if ann else four(sorted(d), e) if e in d else None
        return [d[z][0] for z in q] if q and all(z in d for z in q) else None
    def span(A, e):      # 截至 e 的一年：上一财年减去年同期、加今年累计；缺累计数才用四季相加
        if (id(A), e) not in C:
            z, q = full(A, e), parts(A, e); y = z[0] if z else year(A, e); C[id(A), e] = y if y is not None else sum(q) if q else None
        return C[id(A), e]
    def spliced(T, e):
        """卖掉或拆出业务后，公司会把今年前几个季度也按新口径重报。这时今年累计数对不上原先各季之和，跟去年四季度拼不成一年"""
        z = [(gap(a, b), w[0], a) for (a, b), w in T[0].items() if a and b == e and 150 < gap(a, b) < 300]; q = quarters(T[1])
        if not z: return False
        y = max(z); d = [v[0] for b, v in q.items() if y[2] < b <= e]
        return len(d) == round(y[0] / 91) and y[1] and abs(sum(d) / y[1] - 1) > .03
    def moved(B, e):
        """去年同期的数今年重报过、去年全年没重报：全年减去年同期、加今年累计，三个数口径不一样，拼不成一年"""
        z = [(gap(a, b), a) for a, b in B[0] if a and b == e and 60 < gap(a, b) < 300]
        if not z or full(B[0], e): return False
        n, a = max(z); y, y1 = full(B[0], iso_ago(a, 1)), full(B[1], iso_ago(a, 1))
        k = next((k for k in B[0] if k[0] and k in B[1] and abs(gap(k[0], a) - 365) < 9 and abs(gap(k[1], e) - 365) < 9), None)
        return bool(y and y1 and k and y[0] == y1[0] and abs(B[0][k][0] - B[1][k][0]) > .05 * abs(y[0]))
    SPLIT = set()
    def main(e):
        """用哪个营收科目、哪个版本。往年的数改过口径时，全年改了、季度没改（或反过来），相减得出的数是错的"""
        if e not in V:
            z = [T for T in (RR[:-1] or RR) if span(T[0], e) is not None]; T = max([T for T in z if T is not law] or z or [T for T in RR[-1:] if span(T[0], e) is not None], key=lambda T: span(T[0], e), default=None); n = 0
            if T and not full(T[0], e):
                a, b = span(T[0], e), span(T[1], e)
                if not a or not b or abs(a / b - 1) > .03:
                    even = [bool(q) and min(q) > 0 and max(q) < 3 * min(q) for q in (parts(A, e) for A in T)]; n = 2 if even[1] else 0 if even[0] and a else None      # 2：四个季度都用首次公布的数相加
                elif year(T[0], e) is None and (q := parts(T[0], e)) and max(q) > 3 * min(q): n = None      # 只能四季相加、其中一季又大得离谱，多半是公司把全年数标成了一季
            if T and n is not None and not full(T[0], e) and spliced(T, e): n = None; SPLIT.add(e)
            V[e] = T, n
        return V[e]
    def total(A, e, big=False):
        T, n = main(e); pick = lambda B: None if n is None else span(B[n], e) if n < 2 else sum(q) if (q := parts(B[1], e)) else None
        if A is RR: return pick(T) if T else None
        if A is CC and e in SPLIT: n = 0      # 经营现金流的合计含卖掉的业务，前后口径没变，可以照拼
        elif A is not CC and any(moved(B, e) for B in A[:1]): return None
        one = [z[0] if z else pick(B) for B in A for z in [full(B[0], e)]]
        if len(A) > 1 and any(y is not None for y in one[:-1]): one = one[:-1]
        one = [y for y in one if y is not None]
        return None if not one else max(one) if big else one[0]
    def every(*need, limit=500):      # 最近一期数字不全的（多半是只有年报才披露的外国公司），退到最近一次齐全的
        return (e for e in sorted({k[1] for B in need[0] for k in B[0]} | {x['end']}, reverse=True) if e <= x['end'] and gap(e, x['end']) < limit and all(total(A, e) is not None for A in need))
    def newest(*need, limit=500): return next(every(*need, limit=limit), None)
    PT, OO = max(KINDS, key=lambda k: newest(RR, k[1]) or '')      # 同样新时取排在前面的
    lever, mar = None, []
    if bs:
        def put(e, r, g, v):
            if not r or r <= 0 or v is None or v > (1.5 if PT == 'P' else 1) * r: return False      # 利润比营收还多，多半是营收只标了一小块
            if g is not None and pf[0] != 'GrossProfit': g = r - g
            g = g / r if g is not None and v - .02 * r <= g <= r and not (group == '医疗' and pf[0] != 'GrossProfit' and g - v > .7 * r) else None      # 医疗保险公司表上那行“产品成本”不含赔付，也不算毛利
            mar.append([e, None if g is None else round(g, 3), round(v / r, 3)]); return True
        def book(tags):      # {财年末: {公布日: 全年数}}
            a = {}
            for g in tags:
                for b, e, v, f in F.get(g, {}).get(uu, []):
                    if b and 350 < gap(b, e) < 380: z = a.setdefault(e, {}); z[f] = max(z[f], v) if f in z else v
            return a
        # 第一行是过去一年，往前各行用年报的全年数；同一行的营收、成本、利润都取自同一份年报（重报过的取最后一份）
        done = lambda e: not cut or iso_ago(e, 365) >= cut or all(any((z := full(B[0], e)) and z[1] >= cut for B in A) for A in (RR, OO))      # 最近一年拆出过业务的，要有新口径的全年数
        e0 = next((e for e in every(RR, OO) if done(e) and put(e, total(RR, e), total(GG, e), total(OO, e))), None)
        if e0:
            net, wet, cost, tax_, gone = book([g for g in REV if g != LAW]), book([LAW]), book(pf[:1]), book(TAXES), book(DISC)
            if PT == 'O': win = [book(pf[1:2])]
            else: win = [book([g]) for g in PRE] + [{e: {f: v + tax_.get(e, {}).get(f, 0) for f, v in z.items() if (f in tax_.get(e, {}) or group == '房地产信托') and not gone.get(e, {}).get(f)} for e, z in book([g]).items()} for g in [g for g in NI if 'ProfitLoss' in g] + ['NetIncomeLoss']]
            e, b0 = e0, None
            while len(mar) < 6:
                top_ = e0 if len(mar) == 1 else mar[-1][0]
                e = max((z for z in {**net, **wet} if (10 < gap(z, top_) < 380 if len(mar) == 1 else 350 < gap(z, top_) < 380)), default=None)
                if not e: break
                r = net.get(e) or wet[e]; w = next((w[e] for w in win if set(w.get(e, {})) & set(r)), None)
                if not w: break
                f = max(set(w) & set(r)); d = next((d for d, q in spins if q >= 1.15 and iso_ago(e, 365) < d <= o['date']), '')
                if d and f < d: break      # 拆出业务以前的数，只有后来按新口径重报过的全年数才能用
                b1 = r[f] / r[min(r)] if r[min(r)] else 1
                if b0 and abs(b1 / b0 - 1) > .15: break      # 拆出大块业务后只重报了最近几年，再往前口径不同，不接在一起
                b0 = b1
                if not put(e, r[f], cost.get(e, {}).get(f), w[f]): break
        bn = lambda v: None if v is None else sig(v / 1e9 / o['f'], 4); add = lambda k: sum(v for _, v in bs[k])
        a, stale = None, 500 if ann else 280; ok = not cut or mar and mar[0][0] == x['end']
        ways = [II, raw(PAID), raw(HOME), raw(COSTS), [tuple({k: (-v[0], v[1]) for k, v in A.items()} for A in B) for B in raw(NETI)]]      # 利息支出、实际付的利息、建房利息、财务费用、利息收支净额
        e = newest(ways[2], OO, limit=stale); h = e and total(ways[2], e); w = e and total(II, e, True)
        if group == '房地产' and h and h > 2 * (w or 0): ways = [[], [], ways[2]]
        if group == '房地产' and not II: ways[1] = []      # 建房的利息大多计入房子成本，“实际付的利息”扣掉了这一块，不能用
        for n, A in enumerate(ways) if ok else []:
            e = newest(A, OO, limit=stale); w = e and total(A, e, n == 0)
            if w and w > 0: v = total(OO, e); a = [e, bn(v if PT == 'O' else v + w), bn(w), n]; break
        if 'owe' in bs and bs['cur'] == cur:
            hid = 'mix' in bs or not bs['owe'] and any(v[0] > 0 for g in OWED for (_, e), v in first(F, g, uu).items() if e == bs['end'])
            e = newest(CC, limit=stale) if ok else None
            lever = [bs['end'], None if hid else bn(add('owe')), bn(add('cash')) if bs['cash'] else None, bn(add('far')) if bs['far'] else 0, bn(total(CC, e)) if e else None, a, int(t in ARM)]
        elif a: lever = [None, None, None, 0, None, a, int(t in ARM)]
    extra += [lever, mar or (1 if cut and bs else None), PT] + ([round(x['own'], 2), int(t in UPC)] if x.get('own') else [])      # 1：最近一年拆出过业务，几个季度合不到一起
    # ---------- 按财年的数和各行业要看的经营数据 ----------
    fye = [e for _, e, _, _ in F.get('_fy', {}).get('x', []) if e <= x['end']]; fy, fin = [], {}
    def yearly(tags, big=False):      # {财年末: {公布日: 全年数}}
        a = {}
        for g in tags:
            for b, e, v, z in F.get(g, {}).get(uu, []):
                if b and 350 < gap(b, e) < 380: w = a.setdefault(e, {}); w[z] = max(w[z], v) if big and z in w else w.get(z, v)
        return a
    # 只有年报的外国公司，年末和最近一季对不上“每年同一季”，own 只有一行。年报是全年数，照样能列；拆分前、上市前、股数或倍数离谱的不列
    solo = len(own) == 1 and min(abs(abs(gap(z['end'], x['end'])) - 365.25) for z in rows) > 40
    def clean(y):
        k = bisect.bisect_right(dates, y['filed']); w = M[fk][k] if k < len(dates) and y[fk] else None; n0, n1 = shares.get(x['qe'][-1]), shares.get(y['qe'][-1])
        return not any(q >= 1.15 and iso_ago(y['end'], 365) < d <= o['date'] for d, q in spins) and y['filed'] > px[0][0] and not (iso_ago(y['end'], 365) < px[0][0] and y[fk] <= 0) and not (w is not None and w < .3) and not (n0 and n1 and not 1 / 3 < n0 / n1 < 3)
    if fye:
        yr, yo, yc, ml = yearly([g for g in REV if g != LAW], True) or {}, yearly(OCF), yearly(CAPEX + [PLANE], True), {z[0]: z for z in mar}
        lw = yearly([LAW]); pick = lambda A, e, z=None: (lambda w: None if not w else w[z] if z in w else w[max(w)])(A.get(e))
        ys = [fye[-1]]
        while (nx := next((z['end'] for z in reversed(rows) if 350 <= gap(ys[0], z['end']) <= 380), None)): ys.insert(0, nx)      # 汇总接口还没收进最近那份年报的，用四季合计补
        for e in reversed(fye[:-1]):
            if 340 < gap(e, ys[-1]) < 390: ys.append(e)
        for e in ys[:7]:
            if any(q >= 1.15 and iso_ago(e, 365) < d <= o['date'] and max([*yr.get(e, {}), *lw.get(e, {}), '']) < d for d, q in spins): break      # 拆出业务以前的数，没按新口径重报过的不列
            y = min(rows, key=lambda z: abs(gap(z['end'], e))); ok = abs(gap(y['end'], e)) <= 10 and fk not in y.get('kept', {}) and y[fk] is not None and (gap(own[-1][0], e) > -40 or solo and clean(y)) if own else False
            rv = pick(yr, e) or pick(lw, e); oc = yo.get(e, {}); z = max(set(oc) & set(yc.get(e, {})), default=None)
            if (group == '银行' or e > fye[-1]) and rv is None and y['S'] and y['n'] and abs(gap(y['end'], e)) <= 10: rv = y['S'] * y['n']
            fy.append([e, money(y[fk] / o['f']) if ok else None, bn4(rv, o['f']), *(ml[e][1:3] if ml.get(e) else (None, None)), bn4(oc.get(z) if z else pick(yo, e) if e in yo else y['C'] * y['n'] if e > fye[-1] and y['C'] and y['n'] and abs(gap(y['end'], e)) <= 10 else None, o['f']), bn4(yc[e][z], o['f']) if z else None, int(ok and fk == 'e' and y is not x and bool(odd(y)))])
        while fy and all(v is None for v in fy[-1][1:7]): fy.pop()
    fin = dict(m=int(D.date.fromisoformat(iso_ago(fye[-1], 12)).month) if fye else 0, fy=fy)
    y0 = next((y for y in rows if 350 <= gap(y['end'], x['end']) <= 380), None); cost = pf[0] and pf[0] != 'GrossProfit'
    add4 = lambda d: lambda y: sum(d[z][0] for z in y['qe']) if all(z in d for z in y['qe']) else None
    at4 = lambda d: lambda y: next((d[z][0] for z in sorted(d, reverse=True) if abs(gap(z, y['end'])) <= 10), None)
    revn = lambda y: total(RR, y['end']) or add4(RV)(y)
    cogs = lambda y: None if not (mar and mar[0][1] is not None) or (g := total(GG, y['end'])) is None else g if cost else (revn(y) or 0) - g
    capx = lambda y: v if (v := year(cx, y['end'])) is not None else add4(CX)(y)
    lone = lambda f_: None if not f_ else f_
    for k, fn in dict(r=revn, o=lambda y: total(CC, y['end']), c=capx, g=cogs, d=add4(flow(RND)), i=at4(inst(INVT)), b=at4(inst(RPO)), s=add4(SB), n=add4(N), t=lambda y: total(OO, y['end']),
                      ni=add4(flow([NII])), no=add4(flow([NON])), ne=add4(flow(NIE)), pv=add4(flow(PROV)), pr=add4(flow(PREM)), cl=add4(flow(CLAIM))).items():
        if k in ('ni', 'no', 'ne', 'pv') and group not in ('银行', '金融服务') or k in ('pr', 'cl') and group != '保险' or k == 'g' and group in ('银行', '保险', '金融服务'): continue
        v = [bn4(fn(y), o['f']) if y and not (cut and y is x and k in 'rocgdt') else None for y in (x, y0 if not cut else None)]
        if v[0] is not None: fin[k] = v
    if rate: fin['fx'] = 1      # 按现在的汇率折成美元
    if t == 'INSW':      # 买船的钱记在公司自己的科目里，汇总接口只有零星的办公设备，不列
        fin.pop('c', None)
        for r in fin['fy']: r[6] = None
    if fk == 'e' and not ann: fin['q'] = [[e, money(Qe[e] / o['f'])] for e in qk[-8:]]
    # 每月月末的股价和每股盈利，都除以现在的股价，算 ETF 的历史市盈率用
    last, mon = o['price'], []
    for n in range(61):
        i = bisect.bisect_right(dates, iso_ago(o['date'], round(30.4375 * n))) - 1; z = J[i] if i >= 0 else None; f = rate[i] if rate else 1
        mon.append(None if not z else [round(px[i][1] / last, 5), *[None if z[k] is None else round(z[k] / f / last, 6) for k in ('e', fk)]])
    ago = [y for y in rows if 330 <= gap(y['end'], x['end']) <= 400]
    yoy = lambda k: round(x[k] / ago[-1][k] - 1, 3) if ago and x[k] is not None and ago[-1][k] and ago[-1][k] > 0 and k not in {**x.get('kept', {}), **ago[-1].get('kept', {})} else None
    if len(own) > 1 and len(own[1]) > 3: yoy0 = yoy; yoy = lambda k: None if k == 'e' else yoy0(k)
    if any(q >= 1.15 and iso_ago(x['end'], 730) < d <= o['date'] for d, q in spins): yoy = lambda k: None
    nw = NEWSH.get(t); cap = round(o['price'] * (x['sh'] + (nw[1] if nw and x['end'] < nw[0] else 0)) / 1e9, 1) if x['sh'] else None
    for r, z in zip(hist, seasons([r[2] for r in hist], [r[3] for r in hist])): r[1] = z
    top = flat(o); top[1] = hist[-1][1] if hist and hist[-1][2] == top[2] else top[1]
    return top + [[round(z / 1e9 / o['f'], 3) for z in x['items']], ruler, [yoy('S'), yoy('e'), yoy('F' if ffo else 'C'), yoy('B')], cap, extra, next_year(t, group, rows, x, o['price'], o['f'], c['kind'], uneven and x['e'] + fix < 1.5 * prev['e'])], hist, None if ann else jump(rows, o['f']), fin, mon

def sig(x, n=4): return None if x is None else float(f'{x:.{n}g}')
def bn4(v, f=1): return None if v is None else sig(v / 1e9 / f, 4)
def money(x): return None if x is None else round(x, 2) if abs(x) >= 1 else round(x, 3)
def seasons(ends, filed):
    """一家公司全部财报的财报季。按“截止日加几十天”归季，天数在 45 上下挑一个不会让两份财报落进同一季的"""
    num = lambda z: int(z[:4]) * 4 + int(z[5]) - 1
    best = None
    for d in (45, 40, 50, 35, 55, 30, 60, 25, 20):
        a = [num(season(iso_ago(e, -d))) for e in ends]
        for i in range(1, len(a)):      # 前后有空档的，挪一格
            if a[i] == a[i - 1]:
                if i == 1 or a[i - 2] < a[i - 1] - 1: a[i - 1] -= 1
                elif i == len(a) - 1 or a[i + 1] > a[i] + 1: a[i] += 1
        k = len(a) - len(set(a))
        if best is None or k < best[0]: best = (k, a)
        if not k: break
    return [f'{z // 4}Q{z % 4 + 1}' for z in best[1]] if best else []
def season(filed):
    """按公布日期归到财报季：1–3 月公布的算上一年四季度"""
    y, q = int(filed[:4]), (int(filed[5:7]) - 1) // 3
    return f'{y}Q{q}' if q else f'{y - 1}Q4'

COLS = 't s end filed date p k swap inv rx rm rlo rhi rn rv cx cm clo chi cn cv why roe x12'.split()
def flat(o):
    a, b = o['raw'], o['core']; one = lambda r: [money(r['x']), sig(r['m']), money(r['lo']), money(r['hi']), r['need'] if r['need'] is None else round(r['need'], 3), r['v']]
    return [o['t'], season(o['filed']), o['end'], o['filed'], o['date'], money(o['price']), b['k'], o['swap'], round(sum(o['items']) / 1e9 / o['f'], 2)] + one(a) + one(b) + [b['why'], None if o['roe'] is None else round(o['roe'], 3), o['x12']]

def same(a, b):
    """两次计算只差一点点（股价源的小修正），就保留原来的记录"""
    for x, y in zip(a, b):
        if x == y: continue
        if isinstance(x, (int, float)) and isinstance(y, (int, float)) and abs(x - y) <= max(.006 * abs(x), .3 if x is a[-1] else .02): continue
        return False
    return True

def work(a):
    c, chart, F, spy, fx = a
    try: return c['t'], build(c, chart, F, spy, fx), ''
    except Exception as e: return c['t'], None, f'{type(e).__name__}: {e}'

HEAD = ['代码', '财报季', '财报截止日', '首次公布日', '定价日', '股价', '口径', '换口径原因', '近一年一次性损益_亿美元', '每股数_未调整', '倍数_未调整', '区间下限_未调整', '区间上限_未调整', '现价要求_未调整', '结论_未调整',
        '每股数_调整后', '倍数_调整后', '区间下限_调整后', '区间上限_调整后', '现价要求_调整后', '结论_调整后', '看不清或改判的原因', '净资产回报率', '之后一年比标普500_点']
HEAD_EN = ['ticker', 'season', 'period_end', 'first_filed', 'price_date', 'price', 'measure', 'reason_for_switch', 'one_time_items_usd_bn', 'per_share_reported', 'multiple_reported', 'range_low_reported', 'range_high_reported', 'needed_reported', 'verdict_reported',
           'per_share_adjusted', 'multiple_adjusted', 'range_low_adjusted', 'range_high_adjusted', 'needed_adjusted', 'verdict_adjusted', 'reason_unclear_or_changed', 'return_on_equity', 'next_year_vs_sp500_pts']
EN = {'便宜': 'Cheap', '中间': 'Mid-range', '偏贵': 'Expensive', '看不清': 'Unclear', '没有这项数据': 'Not reported', '最近一年是负数': 'Negative in the past year', '过去 3 年里有过负数': 'Negative within the past 3 years',
      '历史数据不到 3 年': 'Less than 3 years of history', '倍数忽高忽低': 'Multiple swung widely', '数字突然暴增': 'Figure suddenly jumped', '盈利刚暴增，改用增长倒推': 'Earnings just jumped, so judged by growth needed', '数字突然大跌': 'Figure suddenly dropped', '刚和别家合并': 'Recently merged, so the past does not compare', '刚拆分出一块业务': 'Recently split off a business', '按现在赚的钱算太贵': 'Too expensive for what it earns now', '赚钱能力明显变差': 'Profitability dropped sharply'}
KIND = {'E': ('市盈率', 'P/E'), 'B': ('市净率', 'P/B'), 'C': ('市现率', 'P/CF'), 'S': ('市销率', 'P/S'), 'F': ('市价÷营运资金', 'P/FFO')}
def table(rows, info, name):
    for en in (0, 1):
        with open(os.path.join(HERE, 'data', name + ('_en' if en else '') + '.csv'), 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f, lineterminator='\n'); w.writerow(['company'] + HEAD_EN if en else ['公司'] + HEAD)
            for r in rows:
                q = r[:24]; q[6] = KIND[r[6]][en]
                if en: q = [EN.get(x, x) if isinstance(x, str) else x for x in q]
                else: q[8] = round(q[8] * 10, 1)
                w.writerow([info[r[0]][1] if en else info[r[0]][0] or info[r[0]][1]] + q)

def tocheck(jumps, now, info, cik):
    """盈利突变、还没人核对过公告的公司，写进 data/check.csv。核对完把财报截止日填进 checked.json，或者把项目写进 onetime.js，就不再列"""
    done = load_json('checked.json'); R = {r[0]: r for r in now}; out = []
    for t, j in jumps.items():
        r = R.get(t)
        if not j or not r or t not in info or done.get(t, '') >= r[2] or any(z[0] == r[2] for z in ONCE.get(t, [])): continue
        new, year, near, diff, total = j
        out.append([info[t][0] or info[t][1], t, r[2], r[3], *[money(v) for v in (new, year, near)], '偏高' if diff > 0 else '偏低', round(100 * abs(diff) / max(abs(total), 1e-9)), money(total), money(total - diff), r[20],
                    f'https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik.get(t, t)}&type=8-K&count=10'])
    out.sort(key=lambda z: -z[8])
    head = ['公司', '代码', '财报截止日', '首次公布日', '最新一季每股盈利', '去年同季', '前三季平均', '最新一季偏高还是偏低', '差额占全年盈利_%', '过去一年每股盈利', '换成平时水平后的过去一年', '现在的结论', 'SEC公告']
    with open(os.path.join(HERE, 'data', 'check.csv'), 'w', newline='', encoding='utf-8-sig') as f: csv.writer(f, lineterminator='\n').writerows([head] + out)
    print('盈利突变、等人核对公告的', len(out), '家：', ' '.join(z[1] for z in out))
    if os.environ.get('GITHUB_STEP_SUMMARY'):      # GitHub 运行页面上直接看得到
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write(f'### 盈利突变、等人核对公告的 {len(out)} 家\n\n' + ''.join('| ' + ' | '.join('' if v is None else str(v) for v in z) + ' |\n' + ('|---' * len(head) + '|\n' if z is head else '') for z in [head] + out))
    return out

def uncovered(cos, cik):
    """市值大、网站却没收录的公司，写进 data/missing.csv。证监会的名单大致按市值从大到小排，看前 1500 名（约 40 亿美元以上）里纽交所和纳斯达克的。
    上次已经列过的不再提醒，只提醒新出现的（新上市、新到美国挂牌、市值涨上来的）"""
    p = os.path.join(HERE, 'data', 'missing.csv'); head = ['代码', '公司', '市值名次', '交哪种财报', '第一份财报', '行业']
    old = {r['代码']: r for r in csv.DictReader(open(p, encoding='utf-8-sig'))} if os.path.exists(p) else {}
    have = {c['t'] for c in cos}
    try:
        L = cached('exchange', lambda: fetch('https://www.sec.gov/files/company_tickers_exchange.json', SEC_UA))['data']
        seen = {a[0] for a in L if a[2] in have} | {int(x) for c in cos for x in c['cik'].split('+') if x}; want = []
        for i, (n, name, t, ex) in enumerate(L[:1500]):
            if n not in seen and ex in ('Nasdaq', 'NYSE'): seen.add(n); want.append((i + 1, n, t, ' '.join(w.capitalize() if w.isalpha() and w.isupper() and len(w) > 3 else w for w in name.split())))
        def one(a):
            i, n, t, name = a
            if t in old: return {**old[t], '市值名次': i}
            d = cached(f'c_{t}', lambda: fetch(f'https://data.sec.gov/submissions/CIK{n:010d}.json', SEC_UA, .13)); f = d['filings']['recent']
            form = '季报' if '10-Q' in f['form'] else '年报' if {'20-F', '40-F'} & set(f['form']) else '没有'
            return dict(zip(head, [t, name, i, form, min((x for x, y in zip(f['filingDate'], f['form']) if y in ('10-Q', '10-K', '20-F', '40-F')), default=''), d['sicDescription']]))
        with ThreadPoolExecutor(5) as ex: out = [r for r in ex.map(one, want) if not re.search('fund|acquisition|blank check|commodity contracts', r['公司'] + r['行业'], re.I) and not re.search(r'physical (gold|silver)|pimco', r['公司'], re.I)]
    except Exception as e: print('  没收录的大公司没查成', repr(e)[:90]); out = list(old.values())
    with open(p, 'w', newline='', encoding='utf-8-sig') as f: w = csv.DictWriter(f, head, lineterminator='\n'); w.writeheader(); w.writerows(out)
    if old: tell('市值大、网站还没收录的，新出现', [f"{r['公司']}（{r['代码']}，第 {r['市值名次']} 名，{r['交哪种财报']}）" for r in out if r['代码'] not in old])
    return {r['代码']: [r['公司'], '年季没'.index(r['交哪种财报'][0])] for r in out}

def fresh_ffo(now):
    """最新一期真正用营运资金当尺子的信托"""
    k = COLS.index('k'); return [r[0] for r in now if r[k] == 'F']

def tell(title, a):
    """自动检查出来的公司，打印出来，也写到 GitHub 的运行页面上"""
    if not a: return
    print(title, len(a), '家：', ' '.join(a))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f: f.write(f'### {title}：{len(a)} 家\n\n' + '、'.join(a) + '\n\n')

def scorecard(rows):
    out = {}
    for v in ('便宜', '中间', '偏贵', '看不清'):
        a = [x[23] for x in rows if x[20] == v and x[23] is not None]
        if a: out[v] = [len(a), round(st.median(a), 1), round(100 * sum(z > 0 for z in a) / len(a))]
    return out

def apart(rows):
    """同一家公司相邻两季的“之后一年”有九个月是重叠的。每家从第一条记录起，隔满 365 天才取下一条，看结果会不会变"""
    out, last = [], {}
    for r in sorted(rows, key=lambda r: (r[0], r[4])):
        if r[23] is None or r[0] in last and gap(last[r[0]], r[4]) < 365: continue
        last[r[0]] = r[4]; out.append(r)
    return out

def fresh(now, cik):
    """公司已经发了新的业绩公告（8-K 第 2.02 项），但程序能读的正式财报还没提交的：{代码: [公告日, 链接]}。季末后 95 天起才可能是下一季的"""
    out, today = {}, str(D.date.today())
    def one(r):
        t, end = r[0], r[2]
        if gap(end, today) < 95 or not cik.get(t): return
        try: q = cached('n_' + t, lambda: fetch(f'https://data.sec.gov/submissions/CIK{cik[t]:010d}.json', SEC_UA, .13)['filings']['recent'])
        except Exception as e: print('  公告清单没取到', t, e); return
        a = [(d, n) for f, d, n, i in zip(q['form'], q['filingDate'], q['accessionNumber'], q['items']) if f == '8-K' and '2.02' in i and gap(end, d) >= 95]
        if a: out[t] = [a[0][0], f'https://www.sec.gov/Archives/edgar/data/{cik[t]}/{a[0][1].replace("-", "")}/']
    with ThreadPoolExecutor(6) as ex: list(ex.map(one, now))
    return dict(sorted(out.items()))

def deals(now, cik):
    """最近 15 天公告完成收购或出售（8-K 第 2.01 项）的公司，列出来等人工看要不要写进 MERGED、NEWSH。每家都要取一次，只在每周自动更新时跑"""
    since = iso_ago(str(D.date.today()), 15)
    def one(r):
        t = r[0]
        if not cik.get(t) or t in MERGED: return
        try: q = cached('n_' + t, lambda: fetch(f'https://data.sec.gov/submissions/CIK{cik[t]:010d}.json', SEC_UA, .13)['filings']['recent'])
        except Exception as e: print('  公告清单没取到', t, e); return
        for f, d, i in zip(q['form'], q['filingDate'], q['items']):
            if d >= since and f.startswith('8-K') and '2.01' in i: return f'{t}（{d}）'
    with ThreadPoolExecutor(6) as ex: return [z for z in ex.map(one, now) if z]

def js(o): return json.dumps(o, ensure_ascii=False, separators=(',', ':'))
def put(path, text):
    p = os.path.join(HERE, 'data', path); os.makedirs(os.path.dirname(p), exist_ok=True)
    if not os.path.exists(p) or open(p, encoding='utf-8').read() != text: open(p, 'w', encoding='utf-8', newline='\n').write(text)
def get(path):
    p = os.path.join(HERE, 'data', path)
    if not os.path.exists(p): return None
    s = open(p, encoding='utf-8').read(); return json.loads(s[s.index('=') + 1:].rstrip().rstrip(';'))
def fname(t): return t.replace('-', '_') + '_' * bool(re.fullmatch(r'CON|PRN|AUX|NUL|(COM|LPT)\d', t))      # CON 这类名字 Windows 不让当文件名，后面加一横。网页里的 need('t/…') 要跟着改

def byhand(t, hist):
    """最新一期是不是人工从公告里取的。2 只有最近一两期，3 连过去几年的季度也补了"""
    p = os.path.join(HERE, 'data', 'extra', 'year', f'{t}.json')
    a = json.load(open(p))['rows'] if os.path.exists(p) else []
    return 0 if not a or hist[t][-1][2] != a[-1][0] else 3 if len(a) > 8 else 2

def main():
    t0 = time.time()
    cos = [r for r in csv.DictReader(open(os.path.join(HERE, 'companies.csv'), encoding='utf-8-sig'))]
    cik = {v['ticker']: v['cik_str'] for v in cached('tickers', lambda: fetch('https://www.sec.gov/files/company_tickers.json', SEC_UA)).values()}
    plain = lambda t: dict(t=t, group='', cik='', cur='', annual='')
    curs = sorted({c['cur'] for c in cos if c['cur']})
    if os.path.exists(SHEETS): _sheets.update(json.load(open(SHEETS, encoding='utf8')))
    if os.path.exists(HANDS): _hands.update(json.load(open(HANDS, encoding='utf8')))
    def grab(c):
        try:
            if c['cik'] and c['t'] not in cik: cik[c['t']] = int(c['cik'].split('+')[-1])      # 名单里没有这个代码的，用表里填的登记号
            return c['t'], load(c, cik)
        except Exception as e: return c['t'], str(e)
    with ThreadPoolExecutor(10) as ex: got = dict(ex.map(grab, [plain(x) for x in dict.fromkeys(['SPY', *load_json('etf.json')])] + [plain(x + '=X') for x in curs] + cos))
    def rate():
        a = fetch('https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10&cosd=' + iso_ago(str(D.date.today()), WINDOW), SEC_UA, raw=True).decode().split()[1:]
        a = [(d, float(v)) for d, v in (x.split(',') for x in a) if v not in ('', '.')]
        if len(a) < 1000: raise ValueError('利率数据太少')
        return [a[-1][0], a[-1][1], round(st.mean(v for _, v in a), 2)]
    def series(t, k='adjclose'):
        ch = got[t][0]['chart']['result'][0]; off = ch['meta'].get('gmtoffset', 0); a = ch['indicators']['adjclose'][0]['adjclose'] if k == 'adjclose' else ch['indicators']['quote'][0]['close']
        return {str(D.datetime.fromtimestamp(s + off, D.timezone.utc).date()): p for s, p in zip(ch['timestamp'], a) if p}
    spy = series('SPY'); fx = {x: series(x + '=X', 'close') for x in curs}
    keep = {c['t'] for c in cos}
    with open(SHEETS, 'w', encoding='utf8', newline='\n') as f: f.write('{\n' + ',\n'.join(json.dumps(t) + ':' + js(_sheets[t]) for t in sorted(_sheets) if t in keep) + '\n}\n')
    print('下载完', round(time.time() - t0), '秒', flush=True)
    old = get('now.js') or {'now': [], 'co': {}}; oldnow = {r[0]: r for r in old['now']}
    for c in cos:
        if c['t'] in oldnow: c['last'] = (oldnow[c['t']][2], oldnow[c['t']][6], oldnow[c['t']][20])
    jobs = [(c, *got[c['t']], spy, {c['cur']: fx[c['cur']]} if c['cur'] else {}) for c in cos if not isinstance(got[c['t']], str)]
    bad = {c['t']: got[c['t']] for c in cos if isinstance(got[c['t']], str)}
    with ProcessPoolExecutor() as ex: res = list(ex.map(work, jobs, chunksize=8))
    now, hist, jumps, fins, mons = [], {}, {}, {}, {}
    for t, r, err in res:
        if err: bad[t] = err
        else: now.append(r[0]); hist[t] = r[1]; jumps[t] = r[2]; fins[t], mons[t] = r[3:5]
    for t, e in bad.items(): print('  没算出来', t, e)
    for t in bad:                        # 这次没取到的，保留上次的结果
        h = get(f't/{fname(t)}.js')
        if t in oldnow and h: now.append(oldnow[t]); hist[t] = h
    oldfin = get('fin.js') or {}
    for t in bad:
        if t in hist and t in oldfin: fins[t] = oldfin[t]
    if not REBUILD:
        lost = [t for t in oldnow if t not in hist]
        if len(now) < .97 * len(oldnow) or len([t for t in bad if t in oldnow]) > .05 * len(oldnow) + 5: raise SystemExit(f'这次少了太多公司，停止更新：{lost[:20]}')
        for t, a in hist.items():        # 已经发布过的记录不来回改
            h = {r[2]: r for r in get(f't/{fname(t)}.js') or []}
            hist[t] = [h[r[2]] if r[2] in h and same(h[r[2]], r) else r for r in a]
    date = max(r[4] for r in now)
    try: tn = cached('rate', rate)      # 十年期美国国债收益率：日期、最新、过去 5 年平均。取不到就沿用上次的
    except Exception as e: print('  利率没取到', e); tn = old.get('rate')
    if gap(date, str(D.date.today())) > 7: raise SystemExit('股价日期太旧，停止更新')
    info = {c['t']: [c['zh'], c['en'], c['group'], byhand(c['t'], hist) or int(c['annual'] or 0), int(c['t'] in INV)] + [c['cur']] * (c['cur'] not in ('', 'USD')) for c in cos if c['t'] in hist}
    skip = {c['t']: [c['zh'], c['en']] for c in cos if c['t'] not in hist}
    now.sort(key=lambda r: -(r[len(COLS) + 3] or 0))
    every = [r for a in hist.values() for r in a]; seasons = {}
    for r in every: seasons.setdefault(r[1], []).append(r)
    for t, a in hist.items(): put(f't/{fname(t)}.js', f'HIS["{t}"]=[\n' + ',\n'.join(js(r) for r in a) + '\n];\n')
    for s, a in seasons.items(): put(f's/{s}.js', f'SEA["{s}"]=[\n' + ',\n'.join(js(r) for r in sorted(a, key=lambda r: r[0])) + '\n];\n')
    # 跟上次比：结论、尺子或财报变了的公司。同一天重算时，还跟更早那次比
    bp = os.path.join(HERE, 'data', 'base.json')
    if oldnow and old['date'] != date or not os.path.exists(bp):
        with open(bp, 'w', encoding='utf-8', newline='\n') as f: f.write(js(dict(date=old.get('date', date), rows={r[0]: [r[2], r[4], r[5], r[6], r[20], r[15], r[17], r[18]] for r in old['now']})))
    base = json.load(open(bp, encoding='utf-8')); B = base['rows']
    chg = {r[0]: B[r[0]] for r in now if r[0] in B and [r[2], r[6], r[20]] != [B[r[0]][i] for i in (0, 3, 4)]}
    big = sorted(s for s, a in seasons.items() if len(a) >= 200)
    late = fresh(now, cik); print('新业绩已公布、正式财报还没提交的', len(late), '家：', ' '.join(late))
    if os.environ.get('GITHUB_STEP_SUMMARY'): tell('最近 15 天完成收购或出售的（大额换股的要写进 MERGED 和 NEWSH）', deals(now, cik))
    home = {c['t']: c['home'][1] for c in cos if c.get('home')}; mk = {t: market(t, got[t][0], spy, date, home.get(t, '')) if t in got and not isinstance(got[t], str) else (old.get('mk') or {}).get(t) for t in hist}; rk, rn = rank(now, info, cik)
    put('now.js', 'DB=' + js(dict(date=date, mk=mk, spyv=(sm := market('SPY', got['SPY'][0], spy, date))[0], spym=sm[8], rank=rk, rankn=rn, cols=COLS, otc={c['t']: c['cur'] for c in cos if c['t'] in ONCE and (c['cur'] or 'USD') != 'USD'}, co=info, skip=skip, now=now, seasons=sorted(seasons, reverse=True), total=len(every), rate=tn, first=big[0] if big else '', score=scorecard(every), score1=scorecard(apart(every)), late=late, miss=uncovered(cos, cik), home={c['t']: c['home'] for c in cos if c.get('home') and c['t'] in hist}, two=sorted(READ), ffo={t: [*FFO[t]['b'], next((e for a, e in FFO_OLD if a == t), '')] for t in fresh_ffo(now)}, chg=[base['date'], chg],
        by={k: scorecard([r for r in every if r[6] == k]) for k in 'EBCS'})) + ';\n')
    put('fin.js', 'FIN={\n' + ',\n'.join(js(t) + ':' + js(v) for t, v in sorted(fins.items()) if t in hist) + '\n};\n')
    try: funds(got, mons, spy, date)
    except Exception as e: print('  ETF 这次没算成，沿用上次的', repr(e)[:150])
    table(now, info, 'latest'); table(sorted(every, key=lambda r: (r[1], r[0]), reverse=True), info, 'history')
    tocheck(jumps, now, info, cik)
    tell('出了新财报、营运资金还没抄的信托（抄进 ffo.json，页面先用上一期的）', [f'{info[t][0]}（{t}，现在用的是 {e}）' for t, e in sorted(set(FFO_OLD))])
    # 没出新财报，每股数却变了 8% 以上（外国公司汇率会动，放宽到 8%）；每股盈利的增速和两年的每股数对不上；股数一年多了三成以上
    tell('没出新财报，每股数却变了，要人看', [f'{r[0]}（{B[r[0]][3]} {B[r[0]][5]} → {r[6]} {r[15]}）' for r in now if r[0] in B and B[r[0]][0] == r[2] and r[15] and B[r[0]][5] and abs(r[15] - B[r[0]][5]) > .08 * abs(B[r[0]][5])])
    tell('增速和两年的每股数对不上，要人看', [r[0] for r in now if (o := r[-2][9]) and len(o) > 1 and o[0][1] and o[1][1] and o[1][1] > .5 and info[r[0]][2] != '房地产信托' and r[-4][1] is not None and abs(o[0][1] / o[1][1] - 1 - r[-4][1]) > .03])
    tell('股数一年多了三成以上，看看是不是合并', [f'{r[0]}（{r[-2][10][1]:+.0%}）' for r in now if r[-2][10] and r[-2][10][1] > .3])
    odd = [r[0] for r in now if len(info[r[0]]) < 6 and r[15] and r[16] and abs(r[15]) > .5 and abs(r[15] * r[16] / r[5] - 1) > .02] + [r[0] for r in now if r[6] != 'F' and any(z[1] is None and i for i, z in enumerate(r[-2][9]))]
    twice = sorted({r[0] for t, a in hist.items() for i, r in enumerate(a) if any(z[1] == r[1] for z in a[:i])}); early = [r[0] for r in every if r[3] >= r[4] and r not in now]
    if len(twice) > 20 or early: print('同一财报季有两条、或定价日早于公布日，要人看：', ' '.join(twice), '|', ' '.join(sorted(set(early))[:30]))
    tell('每股数、倍数和股价对不上，或者往年的数被拦下，要人看', odd)
    print(date, len(now), '家', len(every), '条', scorecard(every), round(time.time() - t0), '秒')

def market(t, chart, spy, date, since=''):
    """股价的几项事实，只列出来，不影响结论：[一年波动率, 离一年最高收盘价多远, 跟标普 500 的联动, 一年分红占股价多少, 交易日数, 1＝其中有一次特别大的分红, 一年最低收盘价, 一年最高收盘价, [近一个月, 近半年, 今年以来, 近一年, 近五年的涨跌，含分红]]"""
    ch = chart['chart']['result'][0]; off = ch['meta'].get('gmtoffset', -18000); iso = lambda s: str(D.datetime.fromtimestamp(s + off, D.timezone.utc).date())
    get = lambda a: {iso(s): p for s, p in zip(ch['timestamp'], a) if p and iso(s) <= date}
    a, c = get(ch['indicators']['adjclose'][0]['adjclose']), get(ch['indicators']['quote'][0]['close'])
    dv = [(iso(v['date']), v['amount']) for v in ch.get('events', {}).get('dividends', {}).values()]
    if t in SPUN:
        d0, k = SPUN[t]; a, c = [{d: p / k if d < d0 else p for d, p in x.items()} for x in (a, c)]; dv = [(d, v / k if d < d0 else v) for d, v in dv]
    ds = sorted(a)[-253:]
    if len(ds) < 60: return None      # 上市不到三个月，算出来不可靠
    ret = lambda x, k: [math.log(x[q] / x[p]) for p, q in zip(k, k[1:])]
    vol = st.pstdev(ret(a, ds)) * 252 ** .5; both = [d for d in ds if d in spy]; x, y = ret(spy, both), ret(a, both); mx, my = st.mean(x), st.mean(y)
    beta = sum((p - mx) * (q - my) for p, q in zip(x, y)) / sum((p - mx) ** 2 for p in x) if len(both) >= 200 else None      # 不满一年的联动很不稳，不列
    dv = sorted(v for v in dv if v[0] <= date and gap(v[0], date) < 375); w = [v for v in dv if gap(v[0], date) < 365]
    if len(w) > 1 and gap(w[0][0], w[-1][0]) > 350: w = w[1:]      # 除息日每年会挪几天，去年同一次的不重复算
    elif len(w) > 1 and dv[0] not in w and gap(dv[0][0], w[-1][0]) < 300: w = dv
    last = c[max(c)]
    return [round(vol, 3), round(last / max(c[d] for d in ds if d in c) - 1, 3), None if beta is None else round(beta, 2), round(sum(v for _, v in w) / last, 4), len(ds), int(bool(w) and max(v for _, v in w) > .012 * last and (max(v for _, v in w) > 2.5 * st.median(v for _, v in w) or max(v for _, v in w) > .08 * last)),
            *(money(f(c[d] for d in ds if d in c)) for f in (min, max)), moves(a, date, since)]

def moves(a, date, since):
    """含分红的涨跌：近一个月、近半年、今年以来、近一年、近五年。那时还没上市、或者还只有韩国股价（since 以前）的给空"""
    y, m, d = map(int, date.split('-')); L = [k for k in a if k <= date]; z, first1 = a[max(L)], min(L); r = []
    for n in (1, 6, 0, 12, 60):
        q = y * 12 + m - 1 - n; b = f'{q // 12}-{q % 12 + 1:02d}-{min(d, 28 if q % 12 == 1 else 30):02d}' if n else f'{y - 1}-12-31'
        w = [k for k in L if k <= b]; r.append(round(z / a[max(w)] - 1, 3) if w and gap(max(w), b) < 12 and max(w) >= since else None)
    return r

def words(s):
    """公司名去掉“公司、控股、A 类股”这类词，只留能认出是谁的部分"""
    return [w for w in re.sub(r"[^a-z0-9& ]", ' ', html.unescape(s).lower().replace("'", '').replace('.com', '').replace('.', '')).split() if w not in 'the inc corp corporation co company companies ltd limited plc nv sa ag holdings holding group class a b c new com common stock incorporated reit trust lp llc de and & international'.split()]

def funds(got, mons, spy, date):
    """按基金向证监会申报的持仓（etf.json），把 ETF 里的公司跟本站的公司对上，写进 data/etf.js。
    持仓里只有公司名和 CUSIP，没有代码：申报日当天的收盘价对得上（差不到 0.5%）、名字也对得上的才算同一家。
    之后的股数不变，市值按现在的股价推到今天。历史市盈率也是用现在的持仓往回算"""
    E = load_json('etf.json')
    if not E: return
    names = {c['t']: c['en'] for c in csv.DictReader(open(os.path.join(HERE, 'companies.csv'), encoding='utf-8-sig')) if c['t'] in mons}
    full = {v['ticker']: v['title'] for v in cached('tickers', lambda: fetch('https://www.sec.gov/files/company_tickers.json', SEC_UA)).values()}
    C = {}
    for t in names:
        ch = got[t][0]['chart']['result'][0]; off = ch['meta'].get('gmtoffset', 0)
        C[t] = {str(D.datetime.fromtimestamp(s + off, D.timezone.utc).date()): p for s, p in zip(ch['timestamp'], ch['indicators']['quote'][0]['close']) if p}, [(str(D.datetime.fromtimestamp(v['date'] + off, D.timezone.utc).date()), v['numerator'] / v['denominator']) for v in ch.get('events', {}).get('splits', {}).values()]
    def was(t, day):      # 申报日当天的实际股价，和之后涨到了几倍
        c, sp = C[t]; d = max((z for z in c if z <= day and gap(z, day) < 7), default=None)
        if not d: return None, None
        k = 1
        for z, q in sp:
            if z > day: k *= q
        return c[d] * k, c[max(c)] / c[d]
    at = {}; out, lost = {}, {}
    for f, e in E.items():
        day = e['date']
        if day not in at: at[day] = {t: was(t, day) for t in names}
        w, rest = {}, 0
        for name, n, v in e['h']:
            p, a = v / n, words(name); best = None
            for t, (q, g) in at[day].items():
                if q and abs(p / q - 1) < .005:
                    s = max(len(set(a) & set(b)) / max(1, min(len(a), len(b))) + .5 * (a[:1] == b[:1]) for b in (words(names[t]), words(full.get(t, ''))))
                    if s >= .5 and (best is None or (s, -abs(p / q - 1)) > best[0]): best = ((s, -abs(p / q - 1)), t, g)
            if not best:      # 同一家公司的另一类股票：名字完全一样、价格差不多，归到本站那一类
                for t, (q, g) in at[day].items():
                    if q and .6 < p / q < 1.6 and a and a in (words(names[t]), words(full.get(t, ''))): best = (0, t, g)
            if best: w[best[1]] = w.get(best[1], 0) + v * best[2]
            else: rest += v; lost[name] = max(lost.get(name, 0), v / sum(z[2] for z in e['h']))
        S = sum(w.values()) + rest; k = 2 if f == 'XLRE' else 1; line = []; odd1 = []      # 房地产用每股营运资金或现金流，其他用每股盈利
        for i in range(61):
            a = [(t, v, mons[t][i]) for t, v in w.items() if mons[t][i] and mons[t][i][k] is not None]
            if i == 0: odd1 = [t for t, v, z in a if abs(z[k]) > .5 * z[0]]
            a = [(v, z) for t, v, z in a if abs(z[k]) <= .5 * z[0]]; P, X = sum(v * z[0] for v, z in a), sum(v * z[k] for v, z in a)
            line.append(sig(P / X) if X > 0 and sum(v for v, _ in a) >= .7 * S else None)
        ch = got[f][0]; q = ch['chart']['result'][0]; off = q['meta'].get('gmtoffset', 0)
        adj = {str(D.datetime.fromtimestamp(s + off, D.timezone.utc).date()): p for s, p in zip(q['timestamp'], q['indicators']['adjclose'][0]['adjclose']) if p}
        cl = {str(D.datetime.fromtimestamp(s + off, D.timezone.utc).date()): p for s, p in zip(q['timestamp'], q['indicators']['quote'][0]['close']) if p}
        ds = [d for d in sorted(adj) if d <= date]; back = lambda n: next((adj[ds[-1]] / adj[d] - 1 for d in reversed(ds) if d <= iso_ago(ds[-1], n)), None)
        out[f] = dict(zh=e['zh'], en=e['en'], kind=e['kind'], day=day, url=e['url'].replace('primary_doc.xml', 'xslFormNPORT-P_X01/primary_doc.xml'), n=len(e['h']), cov=round(1 - rest / S, 3), p=round(cl[ds[-1]], 2), y1=None if back(365) is None else round(back(365), 3), mk=market(f, ch, spy, date),
                      h=line, odd=odd1, w=[[t, round(100 * v / S, 3)] for t, v in sorted(w.items(), key=lambda z: -z[1])])
    put('etf.js', 'ETF={\n' + ',\n'.join(js(t) + ':' + js(v) for t, v in out.items()) + '\n};\n')
    print('ETF 覆盖', {t: v['cov'] for t, v in out.items()}); tell('ETF 里占比 0.5% 以上、本站没对上的公司', [f'{n}（{v:.1%}）' for n, v in sorted(lost.items(), key=lambda z: -z[1]) if v >= .005])

def rank(now, info, cik):
    """市值排名：[全站第几, 同行业第几, 同行业几家]。同一家公司的两类股票只算一次"""
    out, seen, size = {}, {}, {}
    for r in sorted((r for r in now if r[len(COLS) + 3]), key=lambda r: -r[len(COLS) + 3]):
        k = cik.get(r[0]) or r[0]; g = info[r[0]][2]
        if k not in seen: size[g] = size.get(g, 0) + 1; seen[k] = (len(seen) + 1, size[g])
        out[r[0]] = seen[k]
    return {t: [a, b, size[info[t][2]]] for t, (a, b) in out.items()}, len(seen)

if __name__ == '__main__':
    main()
