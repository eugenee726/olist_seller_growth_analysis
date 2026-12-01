# -*- coding: utf-8 -*-
"""보고서 수치 재현 — 구매일(order_purchase_timestamp) 기준

실행:  python3 src/final_verify.py          (레포 루트에서)
전제:  data/ 에 Kaggle 원본 CSV 9종, outputs/labels_7006.csv
"""
import pathlib, math, sys
import pandas as pd, numpy as np, duckdb

ROOT = pathlib.Path(__file__).resolve().parents[1]
D = ROOT / 'data'
if not (D / 'olist_orders_dataset.csv').exists():
    sys.exit(f'원본 데이터 없음: {D}  (data/README.md 참고)')

con = duckdb.connect()
for n, f in [('ord', 'olist_orders_dataset'), ('it', 'olist_order_items_dataset'),
             ('rv', 'olist_order_reviews_dataset'), ('cu', 'olist_customers_dataset'),
             ('pr', 'olist_products_dataset'), ('mql', 'olist_marketing_qualified_leads_dataset'),
             ('deals', 'olist_closed_deals_dataset')]:
    con.execute(f"CREATE VIEW {n} AS SELECT * FROM read_csv_auto('{D}/{f}.csv')")

con.execute("""CREATE TABLE b AS
SELECT o.order_id, c.customer_unique_id, o.order_status,
       STRFTIME(o.order_purchase_timestamp,'%Y-%m') ym,
       DAYOFMONTH(o.order_purchase_timestamp) dom,
       CASE WHEN STRFTIME(o.order_purchase_timestamp,'%Y-%m') BETWEEN '2018-01' AND '2018-04' THEN '안정'
            WHEN STRFTIME(o.order_purchase_timestamp,'%Y-%m') BETWEEN '2018-05' AND '2018-07' THEN '하락' END 구간,
       (o.order_delivered_customer_date IS NOT NULL) 배송완료,
       DATE_DIFF('day',o.order_purchase_timestamp,o.order_delivered_customer_date) lead,
       (o.order_delivered_customer_date > o.order_estimated_delivery_date) 기한초과
FROM ord o JOIN cu c USING (customer_id)
WHERE o.order_status <> 'created'
  AND o.order_purchase_timestamp >= DATE '2017-01-01'
  AND o.order_purchase_timestamp <  DATE '2018-08-20'""")
con.execute("CREATE TABLE p AS SELECT DISTINCT i.order_id, i.seller_id, b.ym, b.dom, b.구간 FROM it i JOIN b USING(order_id)")

def hr(t): print('\n' + '=' * 72 + f'\n{t}\n' + '=' * 72)

hr('2장  모집단')
print(con.execute("""SELECT COUNT(*) 주문, COUNT(*) FILTER (WHERE 배송완료) 배송완료,
 COUNT(*) FILTER (WHERE NOT 배송완료) 미완료, (SELECT COUNT(*) FROM p) 판매건수 FROM b""").fetchdf().to_string(index=False))

hr('3장  월별 추이 · 구간 비교')
print(con.execute("""
WITH m AS (
 SELECT p.ym, COUNT(*) 판매건수, COUNT(DISTINCT p.seller_id) 활성판매자 FROM p GROUP BY 1),
o AS (SELECT ym, COUNT(*) 주문수, AVG(lead) FILTER (WHERE 배송완료) 리드타임,
        100.0*COUNT(*) FILTER (WHERE NOT 배송완료)/COUNT(*) 미완료율 FROM b GROUP BY 1),
g AS (SELECT b.ym, SUM(i.price) gmv FROM b JOIN it i USING(order_id) GROUP BY 1),
r AS (SELECT b.ym, AVG(rv.review_score) 평점,
        COUNT(*) FILTER (WHERE rv.review_score<=3 AND LENGTH(COALESCE(rv.review_comment_message,''))>=10) 저평점
      FROM b JOIN rv USING(order_id) GROUP BY 1)
SELECT m.ym, m.판매건수, m.활성판매자, ROUND(m.판매건수/m.활성판매자::DOUBLE,2) 판매자당,
 ROUND(g.gmv/o.주문수,2) 객단가, ROUND(o.리드타임,2) 리드타임, ROUND(o.미완료율,2) 미완료율,
 ROUND(r.평점,3) 평균평점, ROUND(100.0*r.저평점/m.판매건수,2) 저평점발생률
FROM m JOIN o USING(ym) JOIN g USING(ym) JOIN r USING(ym)
WHERE m.ym BETWEEN '2018-01' AND '2018-07' ORDER BY 1""").fetchdf().to_string(index=False))

print()
print(con.execute("""
WITH m AS (SELECT ym, 구간, COUNT(*) c, COUNT(DISTINCT seller_id) s FROM p WHERE 구간 IS NOT NULL GROUP BY 1,2)
SELECT 구간, ROUND(AVG(c),0) 판매건수_월평균, ROUND(AVG(s),0) 활성판매자_월평균,
 ROUND(AVG(c/s::DOUBLE),2) 판매자당 FROM m GROUP BY 1 ORDER BY 1""").fetchdf().to_string(index=False))

hr('3-5장  K1 2차 분해 — 구매자 감소 대 판매자 증가')
d = con.execute("""
WITH m AS (
  SELECT b.ym, b.구간,
         COUNT(DISTINCT b.customer_unique_id) 구매자,
         COUNT(DISTINCT b.order_id) 주문,
         (SELECT COUNT(DISTINCT seller_id) FROM p WHERE p.ym = b.ym) 판매자
  FROM b WHERE b.구간 IS NOT NULL GROUP BY 1,2)
SELECT 구간, ROUND(AVG(구매자),0) 구매자_월평균, ROUND(AVG(판매자),0) 판매자_월평균,
 ROUND(AVG(구매자/판매자::DOUBLE),3) "K1-a_판매자당구매자",
 ROUND(AVG(주문/구매자::DOUBLE),4) "K1-b_구매자당주문"
FROM m GROUP BY 1 ORDER BY 1""").fetchdf()
print(d.to_string(index=False))
B, T = d[d.구간=='안정'].iloc[0], d[d.구간=='하락'].iloc[0]
for k in ['K1-a_판매자당구매자', 'K1-b_구매자당주문']:
    print(f'  {k}: {B[k]} → {T[k]}  ({(T[k]/B[k]-1)*100:+.1f}%)')
lb = abs(math.log(T.구매자_월평균 / B.구매자_월평균))
ls = abs(math.log(T.판매자_월평균 / B.판매자_월평균))
print(f'\nK1-a 하락 기여  구매자 감소 {lb/(lb+ls)*100:.0f}%  /  판매자 증가 {ls/(lb+ls)*100:.0f}%')

hr('5-1장  경력을 맞춘 비교 — 하락 구간')
print(con.execute("""
WITH fs AS (SELECT seller_id, MIN(ym) f FROM p GROUP BY 1),
 x AS (SELECT p.seller_id, p.ym,
        (CAST(SUBSTR(p.ym,1,4) AS INT)*12 + CAST(SUBSTR(p.ym,6,2) AS INT))
       -(CAST(SUBSTR(fs.f,1,4) AS INT)*12 + CAST(SUBSTR(fs.f,6,2) AS INT)) tenure,
        CASE WHEN p.seller_id IN (SELECT seller_id FROM deals) THEN '획득 코호트'
             ELSE '경로 미상' END grp
       FROM p JOIN fs USING(seller_id) WHERE p.구간 = '하락'),
 g AS (SELECT grp, CASE WHEN tenure<=2 THEN '0~2개월' WHEN tenure<=5 THEN '3~5개월'
                        WHEN tenure<=11 THEN '6~11개월' ELSE '12개월+' END 경력,
        ym, seller_id, COUNT(*) c FROM x GROUP BY 1,2,3,4)
SELECT 경력, grp 집단, COUNT(DISTINCT seller_id) 판매자, ROUND(AVG(c),2) 판매자당
FROM g GROUP BY 1,2 ORDER BY 1,2""").fetchdf().to_string(index=False))

hr('5-1장  경력대별 변화 — 안정 대 하락')
print(con.execute("""
WITH fs AS (SELECT seller_id, MIN(ym) f FROM p GROUP BY 1),
 x AS (SELECT p.seller_id, p.ym, p.구간,
        (CAST(SUBSTR(p.ym,1,4) AS INT)*12 + CAST(SUBSTR(p.ym,6,2) AS INT))
       -(CAST(SUBSTR(fs.f,1,4) AS INT)*12 + CAST(SUBSTR(fs.f,6,2) AS INT)) tenure
       FROM p JOIN fs USING(seller_id) WHERE p.구간 IS NOT NULL),
 g AS (SELECT 구간, CASE WHEN tenure<=2 THEN '0~2개월' WHEN tenure<=5 THEN '3~5개월'
                         WHEN tenure<=11 THEN '6~11개월' ELSE '12개월+' END 경력,
        ym, seller_id, COUNT(*) c FROM x GROUP BY 1,2,3,4),
 a AS (SELECT 경력, 구간, AVG(c) v FROM g GROUP BY 1,2)
SELECT 경력,
 ROUND(MAX(v) FILTER (WHERE 구간='안정'),2) 안정,
 ROUND(MAX(v) FILTER (WHERE 구간='하락'),2) 하락,
 ROUND(100.0*(MAX(v) FILTER (WHERE 구간='하락')/MAX(v) FILTER (WHERE 구간='안정')-1),0) "변화%"
FROM a GROUP BY 1 ORDER BY 1""").fetchdf().to_string(index=False))

hr('5-1장  획득 퍼널')
print(f"MQL {con.execute('SELECT COUNT(*) FROM mql').fetchone()[0]:,} → "
      f"계약 {con.execute('SELECT COUNT(*) FROM deals').fetchone()[0]:,} → "
      f"판매개시 {con.execute('SELECT COUNT(DISTINCT seller_id) FROM deals WHERE seller_id IN (SELECT seller_id FROM it)').fetchone()[0]:,}")
print(con.execute("""SELECT 구간, COUNT(DISTINCT seller_id) 활성,
 COUNT(DISTINCT seller_id) FILTER (WHERE seller_id IN (SELECT seller_id FROM deals)) 획득,
 ROUND(100.0*COUNT(*) FILTER (WHERE seller_id IN (SELECT seller_id FROM deals))/COUNT(*),1) 건수비중
FROM p WHERE 구간 IS NOT NULL GROUP BY 1 ORDER BY 1""").fetchdf().to_string(index=False))

hr('5-1장  공급 구성 — 활성 판매자 증가분과 집단별 판매자당 판매 (월평균)')
# 획득 = closed_deals 에 있는 판매자, 기존 = 그 밖의 판매자. 판매자당 = 월평균 판매 건수 / 월평균 활성 판매자
sup = con.execute("""
WITH m AS (SELECT 구간, ym,
             CASE WHEN seller_id IN (SELECT seller_id FROM deals) THEN '획득' ELSE '기존' END 집단,
             COUNT(*) 건수, COUNT(DISTINCT seller_id) 판매자
           FROM p WHERE 구간 IS NOT NULL GROUP BY 1, 2, 3)
SELECT 구간, 집단, AVG(판매자) 판매자_월평균, AVG(건수) / AVG(판매자) 판매자당
FROM m GROUP BY 1, 2 ORDER BY 1, 2""").fetchdf()
print(sup.round(2).to_string(index=False))
s = sup.pivot(index='집단', columns='구간', values='판매자_월평균')
k = sup.pivot(index='집단', columns='구간', values='판매자당')
inc = s['하락'] - s['안정']
n_all, n_acq = round(inc.sum()), round(inc['획득'])
print(f"활성 판매자 증가 {n_all}명 = 획득 {n_acq}명 ({n_acq / n_all:.0%}) + 기존 {inc['기존']:.0f}명")
print(f"기존 판매자 판매자당 {k.loc['기존', '안정']:.2f} → {k.loc['기존', '하락']:.2f}건 "
      f"({k.loc['기존', '하락'] / k.loc['기존', '안정'] - 1:+.0%})")

hr('5-3,5-4장  저평점과 유형 분해')
SALES = dict(con.execute("SELECT 구간, COUNT(*) FROM p WHERE 구간 IS NOT NULL GROUP BY 1").fetchall())
lab = ROOT / 'outputs' / 'labels_7006.csv'
if lab.exists():
    L = pd.read_csv(lab)
    ORD = ['배송지연·미도착','수량부족·일부누락','설명불일치','파손·불량','판매자응대','기타·불명']
    rows = []
    for t in ORD:
        r = {'유형': t}
        for k in ['안정','하락']:
            d = L[L.구간 == k]; n = int((d.유형 == t).sum())
            r[k+'_건수'] = n; r[k+'_발생률%'] = n/SALES[k]*100
            r[k+'_비중'] = n/len(d)
        se = math.sqrt(r['안정_비중']*(1-r['안정_비중'])/len(L[L.구간=='안정'])
                     + r['하락_비중']*(1-r['하락_비중'])/len(L[L.구간=='하락']))
        dd = r['하락_비중'] - r['안정_비중']
        r['CI'] = f'[{(dd-1.96*se)*100:+.1f}, {(dd+1.96*se)*100:+.1f}]'
        r['발생률변화%'] = (r['하락_발생률%']/r['안정_발생률%']-1)*100
        rows.append({k: v for k, v in r.items() if not k.endswith('_비중')})
    print(pd.DataFrame(rows).round(2).to_string(index=False))
    print(f"\n저평점 발생률  안정 {len(L[L.구간=='안정'])/SALES['안정']*100:.2f}%  "
          f"하락 {len(L[L.구간=='하락'])/SALES['하락']*100:.2f}%")
else:
    print(f'라벨 없음: {lab}')

if lab.exists():
    con.register('L', L)

    hr('5-4장  분류 신뢰성 ① 주문 기록과의 외부 정합성')
    # 분류기에는 리뷰 본문만 주고 주문 기록을 주지 않았으므로 독립 점검이 된다.
    print(con.execute("""
    SELECT CASE WHEN NOT b.배송완료 THEN '미완료 (미도착·취소)'
                WHEN b.기한초과   THEN '기한 초과'
                ELSE '기한 내 도착' END 실제배송상태,
           COUNT(*) n,
           ROUND(100.0*COUNT(*) FILTER (WHERE L.유형 = '배송지연·미도착')/COUNT(*),1) "배송불만_분류율%"
    FROM L JOIN b USING(order_id) GROUP BY 1 ORDER BY 2 DESC""").fetchdf().to_string(index=False))

    hr('5-4장  부가 발견 — 복수 구성 주문의 유형 분포')
    print(con.execute("""
    WITH n AS (SELECT order_id, COUNT(*) items FROM it GROUP BY 1)
    SELECT CASE WHEN n.items > 1 THEN '복수' ELSE '단일' END 주문구성, COUNT(*) n,
     ROUND(100.0*COUNT(*) FILTER (WHERE L.유형='배송지연·미도착')/COUNT(*),1) "배송지연%",
     ROUND(100.0*COUNT(*) FILTER (WHERE L.유형='수량부족·일부누락')/COUNT(*),1) "수량부족%",
     ROUND(100.0*COUNT(*) FILTER (WHERE L.유형='설명불일치')/COUNT(*),1) "설명불일치%",
     ROUND(100.0*COUNT(*) FILTER (WHERE L.유형='파손·불량')/COUNT(*),1) "파손불량%"
    FROM L JOIN n USING(order_id) GROUP BY 1 ORDER BY 1""").fetchdf().to_string(index=False))

hr('5-6장  전달 경로 — 첫 주문 평점별 재구매율')
print(con.execute("""
-- 주문당 리뷰가 2건 이상인 경우(547건, 0.55%)를 주문별 평균으로 접는다 (정의서 Q4 규칙).
-- 첫 주문은 구매 시각이 같을 때 order_id 로 동률을 깨 실행마다 같은 결과가 나오게 한다.
WITH r AS (SELECT order_id, AVG(review_score) s FROM rv GROUP BY 1),
 b AS (SELECT c.customer_unique_id u, o.order_id oid, o.order_purchase_timestamp t, r.s
       FROM ord o JOIN cu c USING(customer_id) JOIN r USING(order_id)
       WHERE o.order_status='delivered'),
 f AS (SELECT u, s,
   ROW_NUMBER() OVER (PARTITION BY u ORDER BY t, oid) rn,
   COUNT(*) OVER (PARTITION BY u) n FROM b)
SELECT CAST(ROUND(s) AS INT) 첫주문평점, COUNT(*) n,
 ROUND(100.0*AVG(CASE WHEN n>1 THEN 1.0 ELSE 0 END),2) 재구매율
FROM f WHERE rn=1 GROUP BY 1 ORDER BY 1""").fetchdf().to_string(index=False))

hr('5-7장  마지막 19일 회복')
print(con.execute("""
SELECT ym, COUNT(*) 판매건수, COUNT(DISTINCT seller_id) 판매자,
 ROUND(COUNT(*)/19.0,1) 일평균, ROUND(COUNT(*)/COUNT(DISTINCT seller_id)::DOUBLE,2) 판매자당
FROM p WHERE dom<=19 AND ym BETWEEN '2018-03' AND '2018-08' GROUP BY 1 ORDER BY 1""").fetchdf().to_string(index=False))

hr('8장  A/B 검출력 (p0 = 하락 구간 설명불일치 발생률)')
if lab.exists():
    p0 = (L[L.구간=='하락'].유형 == '설명불일치').sum() / SALES['하락']
    v = con.execute("SELECT seller_id, COUNT(*) c FROM p WHERE 구간='하락' GROUP BY 1").fetchdf()
    z = 1.96 + 0.8416
    print(f'p0 = {p0*100:.2f}%  |  판매자 {len(v)}명, 중앙값 {int(v.c.median())}건')
    for t in [0, 10, 30, 50, 100]:
        s = v[v.c >= t] if t else v
        n = s.c.sum()/2; m = z*math.sqrt(2*p0*(1-p0)/n)
        print(f'  {t:>3}건+: 판매자 {len(s):>5}명  건수 {int(s.c.sum()):>6}  '
              f'군당 {n:>8,.0f}  MDE {m*100:.2f}%p (상대 {m/p0*100:.0f}%)')
