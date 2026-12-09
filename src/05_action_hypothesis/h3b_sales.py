"""H3-b 설명불일치 발생률이 줄어든 판매자가 판매도 덜 떨어졌는가

판매자별로 안정(2018-01~04)과 하락(2018-05~07) 구간의
설명불일치 발생률 변화(%p)와 월평균 판매 건수 변화율의 순위상관을 본다.
판매자 표본 기준(각 구간 최소 판매 건수)을 10, 20, 30건으로 바꿔 결과가 유지되는지 같이 본다.

실행: python src/05_action_hypothesis/h3b_sales.py
"""
from pathlib import Path

import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

orders = pd.read_csv(DATA / "olist_orders_dataset.csv", parse_dates=["order_purchase_timestamp"])
items = pd.read_csv(DATA / "olist_order_items_dataset.csv", usecols=["order_id", "seller_id"])
labels = pd.read_csv(ROOT / "outputs" / "labels_7006.csv", encoding="utf-8-sig")

orders = orders[orders.order_status != "created"]
df = items.drop_duplicates().merge(orders[["order_id", "order_purchase_timestamp"]], on="order_id")
df["ym"] = df.order_purchase_timestamp.dt.strftime("%Y-%m")
df["mis"] = df.order_id.isin(labels.loc[labels["유형"] == "설명불일치", "order_id"]).astype(int)
df["low"] = df.order_id.isin(labels.order_id).astype(int)

stable = ["2018-01", "2018-02", "2018-03", "2018-04"]
drop = ["2018-05", "2018-06", "2018-07"]


def per_seller(months):
    return df[df.ym.isin(months)].groupby("seller_id").agg(
        n=("order_id", "size"), mis=("mis", "sum"), low=("low", "sum"))


s = per_seller(stable).join(per_seller(drop), lsuffix="_s", rsuffix="_d", how="inner")

for min_sales in (10, 20, 30):
    d = s[(s.n_s >= min_sales) & (s.n_d >= min_sales)].copy()
    d["mis_change"] = (d.mis_d / d.n_d - d.mis_s / d.n_s) * 100
    d["low_change"] = (d.low_d / d.n_d - d.low_s / d.n_s) * 100
    d["growth"] = (d.n_d / len(drop)) / (d.n_s / len(stable))

    r1, p1 = stats.spearmanr(d.mis_change, d.growth)
    r2, p2 = stats.spearmanr(d.low_change, d.growth)
    print(f"\n각 구간 {min_sales}건 이상: 판매자 {len(d)}명")
    print(f"  설명불일치 변화 vs 판매 변화율  rho={r1:+.3f} (p={p1:.3f})")
    print(f"  저평점 전체 변화 vs 판매 변화율  rho={r2:+.3f} (p={p2:.3f})")

    if min_sales == 20:
        d["q"] = pd.qcut(d.mis_change, 4, labels=["Q1 가장 개선", "Q2", "Q3", "Q4 가장 악화"])
        print(d.groupby("q", observed=True).agg(
            n=("growth", "size"),
            mis_change=("mis_change", "median"),
            stable_monthly=("n_s", lambda x: (x / len(stable)).median()),
            drop_monthly=("n_d", lambda x: (x / len(drop)).median()),
            growth=("growth", "median"),
        ).round(3).to_string())
        print(f"  설명불일치 발생률 {d.mis_s.sum() / d.n_s.sum():.2%} -> {d.mis_d.sum() / d.n_d.sum():.2%}")
