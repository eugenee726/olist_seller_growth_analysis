"""배송 리드타임을 많이 줄인 판매자가 판매도 더 회복했는지 확인

리드타임: 2018-02~03 평균 vs 2018-05~06 평균 (배송 완료 건)
회복률: 2018-08 1~19일 판매 건수 / 2018-07 1~19일 판매 건수 (8월이 19일까지만 있어서 같은 창으로 맞춤)
대상: 두 리드타임 구간에 각각 5건 이상, 7월 창에 3건 이상 판 판매자

실행: python src/03_deep_dive/lag_test.py
"""
from pathlib import Path

import pandas as pd
from scipy import stats

DATA = Path(__file__).resolve().parents[2] / "data"

orders = pd.read_csv(
    DATA / "olist_orders_dataset.csv",
    parse_dates=["order_purchase_timestamp", "order_delivered_customer_date"],
)
items = pd.read_csv(DATA / "olist_order_items_dataset.csv", usecols=["order_id", "seller_id"])
orders = orders[orders.order_status != "created"]

df = items.drop_duplicates().merge(orders, on="order_id")
df["ym"] = df.order_purchase_timestamp.dt.strftime("%Y-%m")
df["day"] = df.order_purchase_timestamp.dt.day
df["lead"] = (df.order_delivered_customer_date.dt.normalize()
              - df.order_purchase_timestamp.dt.normalize()).dt.days

before = df[df.ym.isin(["2018-02", "2018-03"]) & df.lead.notna()].groupby("seller_id").lead.agg(["mean", "size"])
after = df[df.ym.isin(["2018-05", "2018-06"]) & df.lead.notna()].groupby("seller_id").lead.agg(["mean", "size"])
jul = df[(df.ym == "2018-07") & (df.day <= 19)].groupby("seller_id").size()
aug = df[(df.ym == "2018-08") & (df.day <= 19)].groupby("seller_id").size()

s = pd.DataFrame({
    "lead_before": before["mean"], "n_before": before["size"],
    "lead_after": after["mean"], "n_after": after["size"],
    "jul": jul, "aug": aug,
}).fillna({"jul": 0, "aug": 0})
s = s[(s.n_before >= 5) & (s.n_after >= 5) & (s.jul >= 3)].copy()

s["improve"] = s.lead_before - s.lead_after   # 양수면 빨라짐
s["recovery"] = s.aug / s.jul

print(f"판매자 {len(s)}명")
print(f"리드타임 개선 중앙값 {s.improve.median():.2f}일, 회복률 중앙값 {s.recovery.median():.2f}")

rho, p = stats.spearmanr(s.improve, s.recovery)
print(f"개선일수 vs 회복률: rho={rho:.3f}, p={p:.2f}\n")

s["q"] = pd.qcut(s.improve, 4, labels=["Q1 악화/정체", "Q2", "Q3", "Q4 가장 개선"])
print(s.groupby("q", observed=True).agg(
    n=("recovery", "size"),
    improve=("improve", "median"),
    jul=("jul", "median"),
    aug=("aug", "median"),
    recovery=("recovery", "median"),
).round(2).to_string())

# 7월 판매량이 작은 판매자는 평균으로 돌아가며 회복률이 높게 나올 수 있어 규모별로 다시 본다
print("\n7월 판매량 규모별")
s["size"] = pd.qcut(s.jul, 3, labels=["소", "중", "대"], duplicates="drop")
for name, g in s.groupby("size", observed=True):
    if len(g) > 20:
        r, pv = stats.spearmanr(g.improve, g.recovery)
        print(f"  {name} (n={len(g)}): rho={r:.3f}, p={pv:.2f}")
