# -*- coding: utf-8 -*-
"""H1 구매자 감소 검정 — 안정 2018-01~04 vs 하락 2018-05~07
귀무가설: 두 구간의 일별 고유 구매자 수에 차이가 없다 (맨-휘트니 U, 양측)
같이 확인: 구매자당 주문 수가 두 구간에서 다른지
실행: python src/02_hypothesis/h1_buyers.py
"""
import os, pathlib, json
import pandas as pd, numpy as np
from scipy import stats

os.chdir(pathlib.Path(__file__).resolve().parents[2])

D='data'
o=pd.read_csv(f'{D}/olist_orders_dataset.csv',parse_dates=['order_purchase_timestamp'])
o=o[o.order_status=='delivered']
cu=pd.read_csv(f'{D}/olist_customers_dataset.csv')[['customer_id','customer_unique_id']]
o=o.merge(cu,on='customer_id',how='left')
it=pd.read_csv(f'{D}/olist_order_items_dataset.csv')
pair=it[['order_id','seller_id']].drop_duplicates().merge(
      o[['order_id','order_purchase_timestamp','customer_unique_id']],on='order_id')

B=('2018-01-01','2018-04-30'); T=('2018-05-01','2018-07-31')
o['d']=o.order_purchase_timestamp.dt.normalize()
def daily(a,b):
    m=o[(o.d>=a)&(o.d<=b)]
    g=m.groupby('d').customer_unique_id.nunique()
    idx=pd.date_range(a,b,freq='D')
    return g.reindex(idx,fill_value=0)
dB,dT=daily(*B),daily(*T)
u=stats.mannwhitneyu(dB.values,dT.values,alternative='two-sided')
rng=np.random.default_rng(20261009)
diff=np.array([np.median(rng.choice(dT.values,len(dT)))-np.median(rng.choice(dB.values,len(dB)))
               for _ in range(2000)])
OUT={'H2_구매자': dict(
    n_days_B=int(len(dB)), n_days_T=int(len(dT)),
    median_B=float(np.median(dB)), median_T=float(np.median(dT)),
    mean_B=float(dB.mean()), mean_T=float(dT.mean()),
    median_diff=float(np.median(dT)-np.median(dB)),
    diff_ci=[float(np.percentile(diff,2.5)),float(np.percentile(diff,97.5))],
    pct_change=float(100*(np.median(dT)/np.median(dB)-1)),
    U=float(u.statistic), p=float(u.pvalue),
    verdict='지지(구매자 감소)' if (u.pvalue<.05 and np.median(dT)<np.median(dB))
            else ('기각(차이 확인 못함)' if u.pvalue>=.05 else '지지(구매자 증가)'))}

# 요일 보정 — 같은 요일끼리 비교
dow=pd.DataFrame({'v':pd.concat([dB,dT]),
                  'g':['B']*len(dB)+['T']*len(dT)})
dow['dow']=dow.index.dayofweek
ps={}
for w,gp in dow.groupby('dow'):
    a=gp[gp.g=='B'].v.values; b=gp[gp.g=='T'].v.values
    ps[int(w)]=float(stats.mannwhitneyu(a,b,alternative='two-sided').pvalue)
OUT['H2_요일별_p']=ps

# 배제 확인 — 구매자당 주문 수
pair['d']=pair.order_purchase_timestamp.dt.normalize()
def opb(a,b):
    m=pair[(pair.d>=a)&(pair.d<=b)]
    g=m.groupby('d').agg(n=('order_id','size'), bu=('customer_unique_id','nunique'))
    return (g.n/g.bu)
rB,rT=opb(*B),opb(*T)
ur=stats.mannwhitneyu(rB.values,rT.values,alternative='two-sided')
OUT['배제확인_구매자당_주문수']=dict(
    median_B=float(np.median(rB)), median_T=float(np.median(rT)),
    p=float(ur.pvalue),
    verdict='차이 확인 못함 → 반복 구매는 개선 대상 아님' if ur.pvalue>=.05 else '차이 있음')
print(json.dumps(OUT,ensure_ascii=False,indent=1))
os.makedirs('outputs/hypothesis', exist_ok=True)
json.dump(OUT,open('outputs/hypothesis/h1_buyers.json','w',encoding='utf-8'),
          ensure_ascii=False,indent=1)
