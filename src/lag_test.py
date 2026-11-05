# -*- coding: utf-8 -*-
"""5-7절 판매자 단위 시차 검정
배송 리드타임을 많이 줄인 판매자가 2018-08 에 더 회복했는가.
실행: python3 src/lag_test.py   (레포 루트에서)
"""
import duckdb, pandas as pd
from scipy import stats

con = duckdb.connect()
for n, f in [('ord', 'olist_orders_dataset'), ('it', 'olist_order_items_dataset')]:
    con.execute(f"CREATE VIEW {n} AS SELECT * FROM read_csv_auto('data/{f}.csv')")

con.execute("""CREATE TABLE p AS
SELECT DISTINCT i.seller_id, i.order_id,
  STRFTIME(o.order_purchase_timestamp,'%Y-%m')  AS ym,
  DAYOFMONTH(o.order_purchase_timestamp)        AS dom,
  DATE_DIFF('day', o.order_purchase_timestamp,
                   o.order_delivered_customer_date) AS lead
FROM it i JOIN ord o USING (order_id) WHERE o.order_status <> 'created'""")

lt = con.execute("""
SELECT seller_id,
  AVG(lead) FILTER (WHERE ym IN ('2018-02','2018-03') AND lead IS NOT NULL) lead_before,
  COUNT(*)  FILTER (WHERE ym IN ('2018-02','2018-03') AND lead IS NOT NULL) n_before,
  AVG(lead) FILTER (WHERE ym IN ('2018-05','2018-06') AND lead IS NOT NULL) lead_after,
  COUNT(*)  FILTER (WHERE ym IN ('2018-05','2018-06') AND lead IS NOT NULL) n_after
FROM p GROUP BY 1""").fetchdf()

vol = con.execute("""
SELECT seller_id,
  COUNT(*) FILTER (WHERE ym='2018-07' AND dom<=19) jul,
  COUNT(*) FILTER (WHERE ym='2018-08' AND dom<=19) aug
FROM p GROUP BY 1""").fetchdf()

d = lt.merge(vol, on='seller_id')
d = d[(d.n_before >= 5) & (d.n_after >= 5) & (d.jul >= 3)].copy()
d['개선일수'] = d.lead_before - d.lead_after      # + 면 빨라짐
d['회복률']  = d.aug / d.jul

print(f'대상 판매자 {len(d)}명')
print(f'리드타임 개선 중앙값 {d.개선일수.median():.2f}일 | 회복률 중앙값 {d.회복률.median():.2f}\n')

r, pv = stats.spearmanr(d.개선일수, d.회복률)
print(f'개선일수 vs 회복률  Spearman rho={r:.3f}  p={pv:.4f}\n')

d['분위'] = pd.qcut(d.개선일수, 4, labels=['Q1 악화/정체', 'Q2', 'Q3', 'Q4 가장 개선'])
print(d.groupby('분위', observed=True).agg(
    n=('seller_id', 'size'), 개선일수중앙=('개선일수', 'median'),
    jul중앙=('jul', 'median'), aug중앙=('aug', 'median'),
    회복률중앙=('회복률', 'median')).round(2).to_string())

print('\n평균회귀 통제 — 7월 판매량 분위 고정')
d['규모'] = pd.qcut(d.jul, 3, labels=['소', '중', '대'], duplicates='drop')
for s_ in d.규모.cat.categories:
    sub = d[d.규모 == s_]
    if len(sub) > 20:
        r2, p2 = stats.spearmanr(sub.개선일수, sub.회복률)
        print(f'  {s_} (n={len(sub)}): rho={r2:.3f} p={p2:.4f}')

print('\n교란 점검')
for lab, a, b in [('7월 판매량 vs 회복률', d.jul, d.회복률),
                  ('개선 전 리드타임 vs 개선일수', d.lead_before, d.개선일수)]:
    r3, p3 = stats.spearmanr(a, b)
    print(f'  {lab}: rho={r3:.3f} p={p3:.4f}')
