# -*- coding: utf-8 -*-
"""H1(공급 과잉) 강건성 점검 — 2026-10-10.

두 스킬의 산출물을 만든다.
  sensitivity_sweep  : 표본 선정 필터(판매자 최소 수)를 바꿔 기울기·신뢰구간이 어떻게 변하는지
  equivalence_test   : 무시 가능 범위 delta 에서 동등성(TOST)이 성립하는지

주의 — 이 동등성 검정의 delta 는 데이터를 본 뒤에 정했다. 사전 등록이 아니므로
결과에 post_hoc=true 로 적는다. 사전 등록 여부는 confidence 점수에 반영된다.
기존 src/ 는 건드리지 않는다.
"""
import pandas as pd, numpy as np, yaml, json, io

D = 'data'
CFG = yaml.safe_load(io.open('config/analysis.yaml', encoding='utf-8'))
MIND = CFG['thresholds']['min_denominator']
B = CFG['comparison_v2']['stable']
T = CFG['comparison_v2']['decline']
ALPHA = CFG['stats']['alpha']
REPS = CFG['stats']['bootstrap_reps']
SEED = 20261010
rng = np.random.default_rng(SEED)

def months(rng_pair):
    a, b = rng_pair
    return [str(p) for p in pd.period_range(a, b, freq='M')]

MB, MT = months(B), months(T)

o = pd.read_csv(f'{D}/olist_orders_dataset.csv', parse_dates=['order_purchase_timestamp'])
o = o[o.order_status == 'delivered']
it = pd.read_csv(f'{D}/olist_order_items_dataset.csv')
pr = pd.read_csv(f'{D}/olist_products_dataset.csv')[['product_id', 'product_category_name']]

so = it[['order_id', 'seller_id', 'product_id']].merge(
    o[['order_id', 'order_purchase_timestamp']], on='order_id')
so = so[(so.order_purchase_timestamp >= '2017-01-01') &
        (so.order_purchase_timestamp <= '2018-08-31 23:59:59')]
so['month'] = so.order_purchase_timestamp.dt.to_period('M').astype(str)
pair = so[['order_id', 'seller_id', 'month']].drop_duplicates()

cat = so.merge(pr, on='product_id', how='left')
cat['cat'] = cat.product_category_name.fillna('(미상)')
main = (cat.groupby(['seller_id', 'cat']).size().reset_index(name='n')
          .sort_values('n', ascending=False).drop_duplicates('seller_id')
          .set_index('seller_id').cat)
pc = pair.copy(); pc['cat'] = pc.seller_id.map(main)

def agg(ms):
    g = pc[pc.month.isin(ms)].groupby('cat')
    return g.seller_id.nunique(), g.size()

sB, oB = agg(MB); sT, oT = agg(MT)
base = pd.DataFrame({'sB': sB, 'oB': oB, 'sT': sT, 'oT': oT}).dropna()
CAT_TOTAL = int(pc.cat.nunique())
CAT_BOTH = int(len(base))

def wls(x, y, w):
    X = np.column_stack([np.ones_like(x), x]); W = np.diag(w)
    return np.linalg.solve(X.T @ W @ X, X.T @ W @ y)

def fit(th):
    d = base[(base.sB >= th) & (base.sT >= th) & (base.oB > 0) & (base.oT > 0)]
    x = np.log((d.sT / d.sB).values)
    y = np.log((d.oT / len(MT)) / (d.oB / len(MB))).values
    w = d.oB.values.astype(float)
    a, b = wls(x, y, w)
    boot = np.array([wls(x[i], y[i], w[i]) for i in
                     rng.integers(0, len(x), (REPS, len(x)))])
    return d, b, boot

# ── sensitivity_sweep ─────────────────────────────────────────────
THS = [1, 5, 10, 15, 20, 30]
sweep = []
for th in THS:
    d, b, boot = fit(th)
    lo, hi = np.percentile(boot[:, 1], [100 * ALPHA / 2, 100 * (1 - ALPHA / 2)])
    sweep.append(dict(
        min_sellers=th, n_cat=int(len(d)),
        order_share=round(float(d.oB.sum() / base.oB.sum() * 100), 1),
        slope=round(float(b), 3), ci=[round(float(lo), 3), round(float(hi), 3)],
        ci_width=round(float(hi - lo), 3),
        includes_null_1=bool(lo <= 1.0 <= hi),
        verdict='판단 보류' if (lo <= 1.0 <= hi) else '지지'))

SENS = dict(
    skill='sensitivity_sweep', claim_id='H1_공급과잉', date='2026-10-10',
    premise=dict(config_key='comparison_v2', stable=B, decline=T,
                 bootstrap_reps=REPS, seed=SEED, alpha=ALPHA),
    category_total=CAT_TOTAL, category_in_both_periods=CAT_BOTH,
    adopted_filter=MIND, sweep=sweep,
    finding=('표본 필터를 1~30으로 바꿔도 모든 기준에서 귀무가설(기울기 1)이 '
             '신뢰구간에 포함된다. 구간 폭은 필터를 낮출수록 좁아지지만 하한은 '
             '나눠가짐 영역에 머문다. 판정은 어느 기준에서도 판단 보류다.'),
    conclusion_stable=all(s['verdict'] == '판단 보류' for s in sweep))

io.open('_process/analysis/HYP2/sensitivity_2026-10-10.json', 'w', encoding='utf-8').write(
    json.dumps(SENS, ensure_ascii=False, indent=1))

# ── equivalence_test (TOST) ───────────────────────────────────────
DELTAS = [0.1, 0.2, 0.3, 0.5, 0.8]
eq = []
for th in [30, 15, 1]:
    d, b, boot = fit(th)
    # TOST: 두 단측 검정이 모두 유의 == (1-2*alpha) 구간이 (1-delta, 1+delta) 안
    lo90, hi90 = np.percentile(boot[:, 1], [100 * ALPHA, 100 * (1 - ALPHA)])
    lo95, hi95 = np.percentile(boot[:, 1], [2.5, 97.5])
    row = dict(min_sellers=th, n_cat=int(len(d)), slope=round(float(b), 3),
               ci95=[round(float(lo95), 3), round(float(hi95), 3)],
               tost_interval_90=[round(float(lo90), 3), round(float(hi90), 3)],
               delta_required=round(float(max(abs(1 - lo90), abs(hi90 - 1))), 3),
               results={})
    for dl in DELTAS:
        row['results'][str(dl)] = '성립' if (lo90 > 1 - dl and hi90 < 1 + dl) else '불성립'
    eq.append(row)

EQ = dict(
    skill='equivalence_test', claim_id='H1_공급과잉', date='2026-10-10',
    post_hoc=True,
    post_hoc_note=('무시 가능 범위 delta 를 데이터를 본 뒤에 정했다. 사전 등록이 아니므로 '
                   '이 결과는 사후 탐색이며, 동등성을 "입증했다"고 쓰지 않는다. '
                   '다음 분석에서는 delta 를 분석 계획서에 먼저 등록한다.'),
    premise=dict(config_key='comparison_v2', stable=B, decline=T,
                 bootstrap_reps=REPS, seed=SEED, alpha=ALPHA,
                 null_hypothesis='기울기 = 1 (비례 성장)'),
    deltas_tested=DELTAS, by_filter=eq,
    finding=('상식적인 범위(delta 0.1~0.5)에서는 어떤 표본 기준에서도 동등성이 '
             '성립하지 않는다. 채택 기준(판매자 30명, 카테고리 17개)에서 동등성을 '
             '주장하려면 delta 가 약 1.0 이상이어야 하고, 그것은 기울기 0 부근부터 '
             '2 부근까지를 "비례 성장과 같다"고 선언하는 것이어서 의미가 없다. '
             '따라서 "공급 과잉이 없었다"는 주장은 이 데이터로 할 수 없다.'),
    equivalence_established=False)

io.open('_process/analysis/HYP2/equivalence_2026-10-10.json', 'w', encoding='utf-8').write(
    json.dumps(EQ, ensure_ascii=False, indent=1))

print(f'카테고리 전체 {CAT_TOTAL} / 두 구간 모두 등장 {CAT_BOTH} / 채택 필터 {MIND}')
print('\n[민감도]')
for s in sweep:
    print(f"  판매자 {s['min_sellers']:>2}명+ → {s['n_cat']:>2}개  판매건 {s['order_share']:>5.1f}%  "
          f"기울기 {s['slope']:>6.3f}  구간 ({s['ci'][0]:>6.3f}, {s['ci'][1]:>6.3f})  "
          f"폭 {s['ci_width']:.3f}  {s['verdict']}")
print(f"  판정 전 구간 동일: {SENS['conclusion_stable']}")
print('\n[동등성 TOST · 사후 탐색]')
for r in eq:
    res = ' '.join(f"d={k}:{v}" for k, v in r['results'].items())
    print(f"  {r['n_cat']:>2}개  90%구간 ({r['tost_interval_90'][0]:>6.3f}, {r['tost_interval_90'][1]:>6.3f})  "
          f"필요 delta {r['delta_required']:>5.2f}  {res}")
print(f"  동등성 성립: {EQ['equivalence_established']}")
