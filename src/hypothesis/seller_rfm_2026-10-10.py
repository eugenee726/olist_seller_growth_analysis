# -*- coding: utf-8 -*-
"""판매자 RFM (2026-10-10). 기준일 = 관측 끝 2018-08-19 23:59:59.
R 마지막 판매 이후 경과일 / F 판매한 월 수 / M 누적 판매자 귀속 GMV(배송 완료, 배송비 제외)
구매자 재구매율이 낮아 표준 RFM이 성립하지 않으므로 적용 대상을 판매자로 전환했다.
"""
import pandas as pd, numpy as np, json
D='data'; OBS=pd.Timestamp('2018-08-19 23:59:59'); CH=90
o=pd.read_csv(f'{D}/olist_orders_dataset.csv',parse_dates=['order_purchase_timestamp'])
o=o[o.order_status=='delivered']
it=pd.read_csv(f'{D}/olist_order_items_dataset.csv')
sp=it.groupby(['order_id','seller_id'],as_index=False).price.sum()
so=sp.merge(o[['order_id','order_purchase_timestamp']],on='order_id')
so=so[(so.order_purchase_timestamp>='2017-01-01')&(so.order_purchase_timestamp<=OBS)]
so['month']=so.order_purchase_timestamp.dt.to_period('M').astype(str)

g=so.groupby('seller_id')
rfm=pd.DataFrame({
 'last': g.order_purchase_timestamp.max(),
 'first': g.order_purchase_timestamp.min(),
 'F': g.month.nunique(),
 'orders': g.size(),
 'M': g.price.sum()})
rfm['R']=(OBS-rfm['last']).dt.days
rfm['is_churned']=rfm.R>CH

def q5(s, asc):   # 5분위 점수. asc=True면 값이 클수록 높은 점수
    r=s.rank(method='first', ascending=asc)
    return pd.qcut(r,5,labels=[1,2,3,4,5]).astype(int)
rfm['Rs']=q5(rfm.R, asc=False)   # R은 작을수록(최근) 높은 점수
rfm['Fs']=q5(rfm.F, asc=True)
rfm['Ms']=q5(rfm.M, asc=True)

def seg(x):
    R,F=x.Rs,x.Fs
    if R>=4 and F>=4: return '챔피언'
    if F>=4:          return '충성 판매자'
    if R>=4 and F<=2: return '신규·유망'
    if R<=2 and F>=3: return '이탈 위험'
    if R<=2 and F<=2: return '휴면'
    return '일반'
rfm['seg']=rfm.apply(seg,axis=1)

ORDER=['챔피언','충성 판매자','신규·유망','일반','이탈 위험','휴면']
t=rfm.groupby('seg').agg(n=('R','size'), R=('R','median'), F=('F','median'),
     M=('M','median'), gmv=('M','sum'), orders=('orders','sum'),
     churn=('is_churned','mean')).reindex(ORDER)
t['n_share']=100*t.n/t.n.sum(); t['gmv_share']=100*t.gmv/t.gmv.sum()
t['churn']*=100
print(t.round(2).to_string())
print('\n전체 판매자', len(rfm), ' GMV', round(rfm.M.sum()))

# 세그먼트별 안정→하락 판매 변화
B=['2018-01','2018-02','2018-03','2018-04']; T=['2018-05','2018-06','2018-07']
so['seg']=so.seller_id.map(rfm.seg)
cb=so[so.month.isin(B)].groupby('seg').size()/len(B)
ct=so[so.month.isin(T)].groupby('seg').size()/len(T)
d=pd.DataFrame({'안정':cb,'하락':ct}).reindex(ORDER).fillna(0)
d['변화']=d.하락-d.안정; d['변화율']=100*(d.하락/d.안정-1)
d['기여비중']=100*d.변화/d.변화.sum()
print('\n세그먼트별 월평균 판매 건수'); print(d.round(1).to_string())

out={'segments':json.loads(t.reset_index().to_json(orient='records',force_ascii=False)),
     'delta':json.loads(d.reset_index().to_json(orient='records',force_ascii=False)),
     'total_sellers':int(len(rfm)),'total_gmv':float(rfm.M.sum())}
json.dump(out,open('_process/analysis/RFM/seller_rfm_2026-10-10.json','w',encoding='utf-8'),
          ensure_ascii=False,indent=1)
rfm.reset_index().to_csv('_process/analysis/RFM/seller_rfm_2026-10-10.csv',index=False)
