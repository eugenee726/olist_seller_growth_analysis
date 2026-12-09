"""A/B 실험 검출력 계산 — 최종안 8장.

실행: python src/06_experiment/ab_power.py
A. 미판매 판매자 활성화 (주 실험): 1차 지표 90일 내 첫 판매 개시율
B. 상품 설명 개선 (보조 실험): 1차 지표 판매자당 판매 건수
공통: α 0.05 양측, 검정력 80%, 1:1 배정
"""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import norm

D = Path(__file__).resolve().parents[2] / 'data'
Z = norm.ppf(0.975) + norm.ppf(0.80)

# ── A. 활성화 ─────────────────────────────────────────────────────────
deals = pd.read_csv(D / 'olist_closed_deals_dataset.csv')
items = pd.read_csv(D / 'olist_order_items_dataset.csv', usecols=['seller_id'])
contracted = deals['seller_id'].nunique()
started = deals['seller_id'].isin(items['seller_id']).sum()
not_started = contracted - started
p0 = started / contracted                       # 계약 판매자 개시율. 미개시자의 자연 개시율은 이보다 낮아 MDE는 보수적
n_arm = not_started // 2
mde_a = Z * np.sqrt(2 * p0 * (1 - p0) / n_arm)
print(f'[A] 계약 {contracted} · 개시 {started} ({p0:.1%}) · 미개시 {not_started}')
print(f'[A] 군당 {n_arm}명, 기준 {p0:.1%} → MDE {mde_a * 100:.1f}%p')

# ── B. 설명 개선 ──────────────────────────────────────────────────────
o = pd.read_csv(D / 'olist_orders_dataset.csv', parse_dates=['order_purchase_timestamp'])
i = pd.read_csv(D / 'olist_order_items_dataset.csv', usecols=['order_id', 'seller_id'])
o = o[o['order_status'] != 'created']
pairs = i.drop_duplicates().merge(o[['order_id', 'order_purchase_timestamp']], on='order_id')
t = pairs['order_purchase_timestamp']
post = pairs[(t >= '2018-05-01') & (t < '2018-08-01')].groupby('seller_id').size()
post = post[post >= 10]                          # 3개월 10건 이상 판매자
pre = pairs[(t >= '2018-01-01') & (t < '2018-05-01')].groupby('seller_id').size().reindex(post.index, fill_value=0)

y = np.log(post)
r = np.corrcoef(np.log1p(pre), y)[0, 1]          # 사전 구간 판매량으로 분산 보정 (CUPED)
n_arm_b = len(post) // 2
mde_b = np.exp(Z * y.std() * np.sqrt(1 - r ** 2) * np.sqrt(2 / n_arm_b)) - 1
print(f'[B] 판매자 {len(post)}명 (군당 {n_arm_b}), 3개월 판매 평균 {post.mean():.1f}건 · 중앙값 {post.median():.0f}건')
print(f'[B] 사전 구간 상관 {r:.2f} → 판매자당 판매 MDE 상대 {mde_b:.1%}')
