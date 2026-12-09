# -*- coding: utf-8 -*-
"""H2 희석 검정 — 늘어난 판매자가 같은 수요를 나눠 가졌는가
카테고리별 판매자 증가율과 판매 증가율의 기울기를 가중최소제곱으로 추정 (귀무: 기울기 = 1)
신뢰구간은 카테고리 부트스트랩. README의 H2 결과는 출력의 'H4' 항목이다.

'H1'~'H3' 항목은 1차 분석 때 같이 돌린 보조 검정이고 결론에는 쓰지 않는다.
같은 난수를 순서대로 쓰기 때문에 지우면 H4 신뢰구간이 달라져서 그대로 둔다.
실행: python src/02_hypothesis/h2_dilution.py
"""
import os, pathlib, json
import pandas as pd, numpy as np, yaml
from scipy import stats

os.chdir(pathlib.Path(__file__).resolve().parents[2])

D = 'data'
CFG = yaml.safe_load(open('config/analysis.yaml', encoding='utf-8'))
MIND = CFG['thresholds']['min_denominator']
rng = np.random.default_rng(20261009)
B = ['2018-01','2018-02','2018-03','2018-04']     # 안정
T = ['2018-05','2018-06','2018-07']               # 하락
REF_B = ['2017-09','2017-10','2017-11','2017-12'] # H3 참조: 직전 동일 길이
REF_T = B

o = pd.read_csv(f'{D}/olist_orders_dataset.csv', parse_dates=['order_purchase_timestamp'])
o = o[o.order_status == 'delivered']
it = pd.read_csv(f'{D}/olist_order_items_dataset.csv')
pr = pd.read_csv(f'{D}/olist_products_dataset.csv')[['product_id','product_category_name']]

so = (it[['order_id','seller_id','product_id']]
      .merge(o[['order_id','order_purchase_timestamp']], on='order_id'))
so = so[(so.order_purchase_timestamp >= '2017-01-01') &
        (so.order_purchase_timestamp <= '2018-08-31 23:59:59')]
so['month'] = so.order_purchase_timestamp.dt.to_period('M').astype(str)
pair = so[['order_id','seller_id','month']].drop_duplicates()        # 판매자-주문 쌍
first_m = pair.groupby('seller_id').month.min()

def cnt(months):
    g = pair[pair.month.isin(months)].groupby('seller_id').size()
    return g.reindex(first_m.index, fill_value=0)

nB, nT = cnt(B), cnt(T)
existing = first_m[first_m < '2018-01'].index          # 기존 판매자
act_B = nB[nB > 0].index                                # 안정 구간 활동
base = existing.intersection(act_B)
OUT = {}

# ── H1 ─────────────────────────────────────────────────────────────
both = [s for s in base if nT[s] > 0]
r = np.log((nT[both].values / len(T)) / (nB[both].values / len(B)))
w = stats.wilcoxon(r, alternative='two-sided', zero_method='wilcox')
med = float(np.median(r))
bs = np.median(rng.choice(r, (2000, len(r)), replace=True), axis=1)
OUT['H1'] = dict(n=len(both), median_log=med, median_ratio=float(np.exp(med)),
                 ci=[float(np.exp(np.percentile(bs, 2.5))), float(np.exp(np.percentile(bs, 97.5)))],
                 stat=float(w.statistic), p=float(w.pvalue),
                 verdict='지지' if (w.pvalue < .05 and med < 0) else '기각')

# ── H2 ─────────────────────────────────────────────────────────────
def k1_and_mix(sellers_B, sellers_T):
    """(관측 K1_B, 관측 K1_T, 구성 고정 반사실 K1_T)"""
    def split(idx, months, n):
        new = np.array([first_m[s] >= '2018-01' for s in idx])
        c = n[idx].values / len(months)
        return new, c
    nb_new, cb = split(sellers_B, B, nB)
    nt_new, ct = split(sellers_T, T, nT)
    k1B, k1T = cb.mean(), ct.mean()
    # 안정 구간의 신규 비중으로 고정한 반사실
    pB = nb_new.mean()
    mT_new = ct[nt_new].mean() if nt_new.any() else 0.0
    mT_old = ct[~nt_new].mean()
    k1T_std = pB * mT_new + (1 - pB) * mT_old
    return k1B, k1T, k1T_std

aB = nB[nB > 0].index; aT = nT[nT > 0].index
k1B, k1T, k1Ts = k1_and_mix(aB, aT)
drop_obs, drop_std = k1T - k1B, k1Ts - k1B
mix = drop_obs - drop_std
share = mix / drop_obs
mb = []
for _ in range(2000):
    sb = rng.choice(aB, len(aB), replace=True); st = rng.choice(aT, len(aT), replace=True)
    b1, t1, t2 = k1_and_mix(pd.Index(sb), pd.Index(st))
    d = t1 - b1
    mb.append((d - (t2 - b1)) / d if d != 0 else np.nan)
mb = np.array([x for x in mb if np.isfinite(x)])
lo, hi = np.percentile(mb, [2.5, 97.5])
OUT['H2'] = dict(k1_B=float(k1B), k1_T=float(k1T), k1_T_standardized=float(k1Ts),
                 drop_observed=float(drop_obs), drop_if_mix_fixed=float(drop_std),
                 mix_share=float(share), ci=[float(lo), float(hi)],
                 verdict='지지' if (lo > 0 and share >= .5) else '기각')

# ── H3 ─────────────────────────────────────────────────────────────
def stop_rate(bm, tm):
    nb_, nt_ = cnt(bm), cnt(tm)
    ex = first_m[first_m < bm[0]].index
    d = ex.intersection(nb_[nb_ > 0].index)
    return int((nt_[d] == 0).sum()), len(d)
s1, n1 = stop_rate(B, T)
s0, n0 = stop_rate(REF_B, REF_T)
p1, p0 = s1 / n1, s0 / n0
pp = (s1 + s0) / (n1 + n0)
z = (p1 - p0) / np.sqrt(pp * (1 - pp) * (1 / n1 + 1 / n0))
pz = 2 * (1 - stats.norm.cdf(abs(z)))
stopped = [s for s in base if nT[s] == 0]
contrib_stop = (nT[stopped].sum() / len(T)) - (nB[stopped].sum() / len(B))
contrib_cont = (nT[both].sum() / len(T)) - (nB[both].sum() / len(B))
OUT['H3'] = dict(stop_rate=p1, ref_stop_rate=p0, diff_pp=float(100 * (p1 - p0)),
                 n=n1, n_ref=n0, z=float(z), p=float(pz),
                 contrib_stopped=float(contrib_stop), contrib_continuing=float(contrib_cont),
                 verdict='지지' if (pz < .05 and p1 > p0 and abs(contrib_stop) > abs(contrib_cont)) else '기각')

# ── H4 ─────────────────────────────────────────────────────────────
cat = (so.merge(pr, on='product_id', how='left')
         .assign(cat=lambda d: d.product_category_name.fillna('(미상)')))
main = cat.groupby(['seller_id','cat']).size().reset_index(name='n')
main = main.sort_values('n', ascending=False).drop_duplicates('seller_id').set_index('seller_id').cat
pc = pair.copy(); pc['cat'] = pc.seller_id.map(main)
def agg(months):
    g = pc[pc.month.isin(months)].groupby('cat')
    return g.seller_id.nunique(), g.size()
sB, oB_ = agg(B); sT, oT_ = agg(T)
df = pd.DataFrame({'sB': sB, 'oB': oB_, 'sT': sT, 'oT': oT_}).dropna()
df = df[(df.sB >= MIND) & (df.sT >= MIND) & (df.oB > 0) & (df.oT > 0)]
x = np.log((df.sT / df.sB).values)
y = np.log((df.oT / len(T)) / (df.oB / len(B))).values
wt = df.oB.values.astype(float)
def wls(x, y, w):
    X = np.column_stack([np.ones_like(x), x]); W = np.diag(w)
    return np.linalg.solve(X.T @ W @ X, X.T @ W @ y)
a, b = wls(x, y, wt)
boot = np.array([wls(x[i], y[i], wt[i]) for i in
                 (rng.integers(0, len(x), (2000, len(x))))])
a_ci = np.percentile(boot[:, 0], [2.5, 97.5]); b_ci = np.percentile(boot[:, 1], [2.5, 97.5])
p_b = 2 * min((boot[:, 1] >= 1).mean(), (boot[:, 1] < 1).mean())   # 귀무 기울기=1
p_a = 2 * min((boot[:, 0] >= 0).mean(), (boot[:, 0] < 0).mean())   # 귀무 절편=0
OUT['H4'] = dict(n_cat=int(len(df)), slope=float(b), slope_ci=[float(b_ci[0]), float(b_ci[1])],
                 p_slope_vs_1=float(p_b), intercept=float(a),
                 intercept_ci=[float(a_ci[0]), float(a_ci[1])], p_intercept_vs_0=float(p_a),
                 verdict='지지' if (b_ci[1] < 1) else '기각',
                 common_decline='있음' if (a_ci[1] < 0) else '확인 안 됨')

print(json.dumps(OUT, ensure_ascii=False, indent=1))
os.makedirs('outputs/hypothesis', exist_ok=True)
json.dump(OUT, open('outputs/hypothesis/h2_dilution.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
