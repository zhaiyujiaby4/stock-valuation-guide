// 未来四个季度每股盈利的本站预测：保守、中间、乐观。end 是做预测时最新一季的截止日，之后有新财报就不再显示市盈率
const FC={"made":"2026-12-24","c":{"NVDA":{"n":"英伟达","e":"Nvidia","end":"2026-10-25","until":"","p":141.44,"past":8.273576,"eps":[12.203658,14.39009,15.450981]},
"MU":{"n":"美光","e":"Micron","end":"2026-12-03","until":"","p":800,"past":109.490415,"eps":[124.297049,175.327104,195.228747]},
"MSFT":{"n":"微软","e":"Microsoft","end":"2026-09-30","until":"","p":458.76,"past":17.4,"eps":[19.085137,20.467939,21.57902]},
"TSM":{"n":"台积电","e":"TSMC","end":"2026-09-30","until":"2027-01-13","p":358.04,"past":15.54,"eps":[19.238774,21.676101,23.825943]},
"AVGO":{"n":"博通","e":"Broadcom","end":"2026-11-01","until":"","p":399.79,"past":8.97,"eps":[14.092917,16.335955,18.030864]},
"META":{"n":"Meta","e":"Meta","end":"2026-09-30","until":"2027-01-18","p":722.49,"past":29.14,"eps":[27.084695,32.763428,36.293966]},
"AMZN":{"n":"亚马逊","e":"Amazon","end":"2026-09-30","until":"","p":269.62,"past":7.41,"eps":[8.166669,9.064871,10.047768]},
"AAPL":{"n":"苹果","e":"Apple","end":"2026-09-26","until":"","p":342.01,"past":8.98,"eps":[8.519592,9.277243,10.006138]},
"TSLA":{"n":"特斯拉","e":"Tesla","end":"2026-09-30","until":"","p":391.54,"past":1.08,"eps":[-0.544683,0.54955,1.840102]},
"AMD":{"n":"超威","e":"AMD","end":"2026-09-26","until":"","p":504.94,"past":4.22,"eps":[9.669119,12.34122,14.359142]},
"ORCL":{"n":"甲骨文","e":"Oracle","end":"2026-11-30","until":"","p":120.98,"past":5.72,"eps":[6.181877,7.462981,8.548004]},
"ASML":{"n":"阿斯麦","e":"ASML","end":"2026-09-30","until":"2027-01-26","p":1408.56,"past":36.12,"eps":[52.149935,59.325656,65.957745]},
"AMAT":{"n":"应用材料","e":"Applied Materials","end":"2026-10-25","until":"","p":317.75,"past":12.35,"eps":[16.716252,18.890856,20.697104]},
"LRCX":{"n":"泛林","e":"Lam Research","end":"2026-09-27","until":"","p":191.13,"past":6.71,"eps":[8.838243,10.185331,11.327707]},
"KLAC":{"n":"科磊","e":"KLA","end":"2026-09-30","until":"","p":147.04,"past":3.99,"eps":[5.3176,6.031704,6.693359]},
"QCOM":{"n":"高通","e":"Qualcomm","end":"2026-09-27","until":"","p":165.15,"past":6.83,"eps":[5.019605,6.369775,7.649803]},
"TXN":{"n":"德州仪器","e":"Texas Instruments","end":"2026-09-30","until":"","p":299.03,"past":7.71,"eps":[9.95576,11.270286,12.564334]},
"NFLX":{"n":"奈飞","e":"Netflix","end":"2026-09-30","until":"","p":63.07,"past":2.94,"eps":[3.350463,3.555332,3.739484]},
"NOW":{"n":"ServiceNow","e":"ServiceNow","end":"2026-09-30","until":"","p":78.59,"past":1.12,"eps":[1.264899,1.498017,1.801952]},
"ADBE":{"n":"奥多比","e":"Adobe","end":"2026-08-28,2026-11-27","until":"","p":202.61,"past":18.27,"eps":[20.061728,21.345205,22.578]},
"CRM":{"n":"赛富时","e":"Salesforce","end":"2026-10-31","until":"","p":155.35,"past":7.22,"eps":[7.274267,7.940107,8.625156]},
"PANW":{"n":"派拓网络","e":"Palo Alto Networks","end":"2026-10-31","until":"","p":493.26,"past":0.67,"eps":[0.772482,1.060723,1.359567]},
"CRWD":{"n":"CrowdStrike","e":"CrowdStrike","end":"2026-10-31","until":"","p":256.12,"past":0.08,"eps":[0.202736,0.307637,0.415836]},
"PLTR":{"n":"Palantir","e":"Palantir","end":"2026-09-30","until":"","p":207.04,"past":1.39,"eps":[2.105011,2.408388,2.691407]},
"JPM":{"n":"摩根大通","e":"JPMorgan Chase","end":"2026-09-30","until":"","p":305.93,"past":23.06,"eps":[20.086142,23.900376,26.15566]},
"BAC":{"n":"美国银行","e":"Bank of America","end":"2026-09-30","until":"","p":46.9,"past":4.38,"eps":[4.140282,5.037943,5.471429]},
"V":{"n":"Visa","e":"Visa","end":"2026-09-30","until":"","p":432.7,"past":13.18,"eps":[14.198939,14.784999,15.294484]},
"MA":{"n":"万事达","e":"Mastercard","end":"2026-09-30","until":"","p":658.99,"past":19.71,"eps":[21.061453,22.268088,23.324868]},
"AXP":{"n":"美国运通","e":"American Express","end":"2026-09-30","until":"","p":299.53,"past":17.02,"eps":[16.707733,18.840754,20.021694]},
"LLY":{"n":"礼来","e":"Eli Lilly","end":"2026-09-30","until":"","p":1314.47,"past":38.41,"eps":[41.902655,47.225364,51.043993]},
"UNH":{"n":"联合健康","e":"UnitedHealth","end":"2026-09-30","until":"","p":348.73,"past":19.16,"eps":[19.526667,22.259465,24.560335]},
"JNJ":{"n":"强生","e":"Johnson & Johnson","end":"2026-09-27","until":"","p":254.43,"past":8.95,"eps":[8.705521,9.298156,9.850924]},
"COST":{"n":"好市多","e":"Costco","end":"2026-11-22","until":"","p":1030.56,"past":21.32,"eps":[21.639807,22.53937,23.353272]},
"WMT":{"n":"沃尔玛","e":"Walmart","end":"2026-10-31","until":"","p":121.66,"past":2.86,"eps":[2.952201,3.097727,3.230633]},
"HD":{"n":"家得宝","e":"Home Depot","end":"2026-11-01","until":"","p":327.56,"past":13.87,"eps":[13.883022,15.073034,16.134462]},
"KO":{"n":"可口可乐","e":"Coca-Cola","end":"2026-10-02","until":"","p":92.78,"past":3.32,"eps":[3.263685,3.489425,3.660422]},
"CAT":{"n":"卡特彼勒","e":"Caterpillar","end":"2026-09-30","until":"","p":581.44,"past":25.21,"eps":[24.507308,28.095091,30.945096]},
"GE":{"n":"GE 航空航天","e":"GE Aerospace","end":"2026-09-30","until":"","p":349.22,"past":7.7,"eps":[8.109001,9.01418,9.782976]},
"GEV":{"n":"GE Vernova","e":"GE Vernova","end":"2026-09-30","until":"","p":822.17,"past":11.2,"eps":[14.566269,19.448134,23.418284]}}};
// 预测表里的“过去一年”和本站过去四季的数差 2% 以上时，差在哪。每周更新会列出差了又没写原因的（recon.py）
const FW={"META":["预测没算利息等其他收支（过去一年约合每股 $0.8），税率用 16%，实际约 14%。","The forecast leaves out interest and other income (about $0.8 a share over the past year) and uses a 16% tax rate; the actual rate was about 14%."],
"GE":["预测用公司自己的调整后口径，不含养老金收益和保险业务等，每股约 $0.8。","The forecast uses the company’s adjusted basis, which leaves out pension income, the insurance business and similar items, about $0.8 a share."],
"TSM":["预测把公司每季公布的美元数相加；过去四季的数，本站按最新汇率把新台币折成美元。","The forecast adds up the dollar figures the company reported each quarter. For the past four quarters we convert New Taiwan dollars at the latest rate."],
"MA":["预测去掉了诉讼和裁员费用，过去四季的数没有去掉，每股约 $0.6。","The forecast leaves out litigation and layoff costs. The past-year figure does not, a gap of about $0.6 a share."],
"CAT":["预测另外去掉了重组费用，过去四季的数没有去掉。","The forecast also leaves out restructuring costs; the past-year figure does not."],
"AVGO":["预测的税率约 15%–16%，实际约 13%；预测也没算其他收入。","The forecast uses a tax rate of about 15–16%, while the actual rate was about 13%, and leaves out other income."],
"AMD":["预测按 13% 的税率算，也没算利息；过去四季的数里，还含有三季度员工股票带来的一次性抵税，每股约 $0.46。","The forecast uses a 13% tax rate and leaves out interest. The past-year figure also includes a one-time tax benefit from employee stock in the third quarter, about $0.46 a share."],
"NOW":["预测按 25% 的税率算，利息收入的算法也不同。","The forecast uses a 25% tax rate and treats interest income differently."],
"CRM":["预测的税率和利息支出，跟过去四季实际的不同。","The forecast uses a different tax rate and interest cost from the past four quarters."],
"PANW":["每股盈利的基数很小，税率差一点，就会差几分钱。","Earnings per share are so small that a slight difference in tax rate moves them by several cents."],
"CRWD":["每股盈利只有几分钱，利息和税率差一点，比例就差很多。","Earnings are only a few cents a share, so small differences in interest and tax look large in percentage terms."],
"PLTR":["预测里的利息收入和税率，跟过去四季实际的略有不同。","Interest income and the tax rate in the forecast differ slightly from the past four quarters."],
"TSLA":["预测按营业利润加利息、21% 的税率算，没算汇兑等其他亏损，也没去掉关税退款。","The forecast is operating profit plus interest at a 21% tax rate. It leaves out currency and other losses, and does not remove the tariff refund."]};
// 按未来一年看：现价 ÷ 预测盈利，跟过去 5 年“股价 ÷ 之后一年实际盈利”的中间一半比；增长要求的算法和按过去算一样
// ex 是 now.js 每家最后那组数：[未剔除盈利, 员工股票, 倍数低, 倍数中, 倍数高, 分红, 剔除后盈利]
const need18=(p,x,d,m)=>{let a=-.5,b=1.5;for(let i=0;i<50;i++){const g=(a+b)/2,q=(1+g)/1.1;let v=x*m*q**10;for(let k=1;k<11;k++)v+=d*q**k;v<p?a=g:b=g}return a};
// 自己过去的倍数起伏太大（高低差 2 倍以上）或历史不够，就参考同行：同行业其他公司现在的倍数取中间一半，和自己过去的中间一半各占一半（几何平均）；没有自己的，只用同行的。
// 用 2013 年以来的 9,399 条旧记录试过：区间中点离一年后市场真给的倍数，典型误差 46%；原来的“每年增长 10% 到 18%”是 62%。按公司自己的增速给倍数更差（68%），所以没有用
// 先看市净率的公司（k 是 B）不这样做，利润在高点时会显得太便宜
const fback=x=>!x[2]||x[4]/x[2]>2;
const fown=x=>x[2]>0&&x[4]>0&&x[4]<=10*x[2];      // 自己过去的倍数上下差 10 倍以上，是盈利接近零的年份撑出来的，不能用，只看同行
const fmul=x=>{const c=x.sc||1,q=x.pr;return!fback(x)?[x[2]*c,x[4]*c]:q?fown(x)?[Math.sqrt(q[0]*x[2])*c,Math.sqrt(q[2]*x[4])*c]:[q[0]*c,q[2]*c]:null};
const fband=(e,x)=>{const m=fmul(x);return e>0&&m?[e*m[0],e*m[1]]:[null,null]};
// 这家用哪组预测：逐家做的还没过期就用它，否则用每周更新算的
const feps=x=>{const f=FC.c[x.t],ok=!!f&&!fcOld(x.t,x);return{ok,e:ok?f.eps:x.est&&x.est.slice(1)}};
// 给每家记下同行现在的倍数：x.ex.pr=[低四分位, 中位, 高四分位, 几家]。不含自己、亏损、100 倍以上和刚合并拆分的；不到 5 家就不算。g 是代码到行业
const fpeers=(L,g)=>{const G={},key=x=>g(x.t)+(x.k==='F'?'F':'');for(const x of L){const e=(feps(x).e||[])[1],v=x.p/e;if(e>0&&v<100&&!/^刚/.test(x.why||''))(G[key(x)]=G[key(x)]||[]).push([x.t,v])}
 for(const x of L){const a=(G[key(x)]||[]).filter(r=>r[0]!==x.t).map(r=>r[1]).sort((a,b)=>a-b),q=z=>{const k=(a.length-1)*z,i=Math.floor(k);return a[i]+(a[Math.min(i+1,a.length-1)]-a[i])*(k-i)};x.ex.pr=a.length<5?null:[q(.25),q(.5),q(.75),a.length]}};
const fv1=(p,e,x,k)=>{const mid=x[3];if(!(e>0))return'偏贵';const h=need18(p,e,x[5],mid?Math.min(18,mid):18)>.18;if(fback(x)&&(k==='B'||!fmul(x)))return h?'偏贵':'看不清';const[lo,hi]=fband(e,x);return p<lo?(h?'中间':'便宜'):p>hi||h?'偏贵':'中间'};
// 现价不到区间下限的 65%，说明市场给的倍数早就变了，改用往现价靠一半的折中区间。理由见 update.py 里的 FAR
const fcV=(e,p,x,k)=>{const w=fback(x)&&k==='B'?null:fmul(x);if(w&&e[1]>0&&p/e[1]<=100&&p<.65*e[1]*w[0]){const y=[...x];y.pr=x.pr;y.sc=Math.sqrt(p/(e[1]*w[0]));return{...fcU(e,p,y,k),lo5:e[1]*w[0],hi5:e[1]*w[1]}}return fcU(e,p,x,k)};
const fcU=(e,p,x,k)=>{const v=fv1(p,e[1],x,k);let cut=0,to='';if(v==='便宜'||v==='中间')for(cut=1;cut<95;cut++){to=fv1(p,e[1]*(1-cut/100),x,k);if(to!==v)break}const[a,b]=p/e[1]>100||fback(x)&&k==='B'?[null,null]:fband(e[1],x);return{v,low:fv1(p,e[0],x,k),cut,to,lo:a,hi:b,lo5:null,hi5:null,pe:e[1]>0?p/e[1]:null,back:fback(x),mul:k==='B'&&fback(x)?null:fmul(x)}};
// 新财报、拆股或股价跳变之后，旧预测不能再用
const fcOld=(t,x)=>{const f=FC.c[t];return !f.end.includes(x.end)||f.until&&x.date>f.until||x.p<f.p*.6||x.p>f.p*1.6};
// 本站模型用在 2023 年以后记录上的误差中位数，按行业
const MERR={"互联网":0.216,"传媒娱乐":0.276,"保险":0.139,"公用事业":0.107,"化工材料":0.179,"医疗":0.141,"医药":0.235,"商业服务":0.082,"工业设备":0.119,"房地产":0.264,"房地产信托":0.219,"支付":0.109,"新能源":0.438,"汽车":0.161,"消费品":0.176,"物流运输":0.216,"电信":0.104,"科技硬件":0.203,"能源":0.342,"航空军工":0.19,"航空旅游":0.205,"芯片":0.295,"软件":0.175,"金融服务":0.132,"钢铁有色":0.377,"银行":0.143,"零售":0.113,"食品饮料":0.127,"餐饮":0.107};
