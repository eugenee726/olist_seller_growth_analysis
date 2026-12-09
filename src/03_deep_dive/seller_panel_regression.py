"""판매자당 판매 건수 하락이 판매자 구성 변화 때문인지 확인하는 회귀

단위: 판매자-월 (2018-01 ~ 2018-07, 판매 실적이 있는 달만)
종속변수: log(월 판매 건수)
관심 계수: 하락 구간(2018-05~07) 더미
통제: 입점 경력, 신규/기존, 주 카테고리, 판매자 소재 주
표준오차: 판매자 단위 군집

실행: python src/03_deep_dive/seller_panel_regression.py
"""
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

DATA = Path(__file__).resolve().parents[2] / "data"

orders = pd.read_csv(DATA / "olist_orders_dataset.csv", parse_dates=["order_purchase_timestamp"])
items = pd.read_csv(DATA / "olist_order_items_dataset.csv")
products = pd.read_csv(DATA / "olist_products_dataset.csv", usecols=["product_id", "product_category_name"])
sellers = pd.read_csv(DATA / "olist_sellers_dataset.csv", usecols=["seller_id", "seller_state"])

orders = orders[
    (orders.order_status != "created")
    & (orders.order_purchase_timestamp >= "2017-01-01")
    & (orders.order_purchase_timestamp < "2018-08-20")
]

df = items.merge(orders[["order_id", "order_purchase_timestamp"]], on="order_id")
df = df.merge(products, on="product_id", how="left")
df["ym"] = df.order_purchase_timestamp.dt.to_period("M")

# 판매 건수 = (주문, 판매자) 쌍
sales = df.drop_duplicates(["order_id", "seller_id", "ym"])

first_month = sales.groupby("seller_id").ym.min().rename("first_ym")

# 판매자의 주 카테고리 = 아이템 수가 가장 많은 카테고리
main_cat = (
    df.groupby(["seller_id", "product_category_name"]).size()
    .reset_index(name="n")
    .sort_values("n", ascending=False)
    .drop_duplicates("seller_id")
    .set_index("seller_id")["product_category_name"]
    .rename("cat")
)

panel = sales.groupby(["seller_id", "ym"]).size().rename("sales").reset_index()
panel = panel.join(first_month, on="seller_id").join(main_cat, on="seller_id")
panel = panel.merge(sellers, on="seller_id", how="left")
panel = panel[(panel.ym >= pd.Period("2018-01")) & (panel.ym <= pd.Period("2018-07"))].copy()

panel["tenure"] = (panel.ym - panel.first_ym).apply(lambda x: x.n)
panel["drop_period"] = (panel.ym >= pd.Period("2018-05")).astype(int)
panel["cohort"] = np.where(panel.first_ym >= pd.Period("2018-01"), "신규", "기존")
panel["ten_b"] = pd.cut(panel.tenure, [-1, 2, 5, 11, 100], labels=["0-2", "3-5", "6-11", "12+"]).astype(str)

# 작은 범주는 묶는다
panel["cat"] = panel.cat.fillna("unknown")
top_cat = panel.cat.value_counts().head(20).index
panel["cat"] = np.where(panel.cat.isin(top_cat), panel.cat, "other")
panel["seller_state"] = panel.seller_state.fillna("NA")
top_state = panel.seller_state.value_counts().head(8).index
panel["st"] = np.where(panel.seller_state.isin(top_state), panel.seller_state, "other")

panel["y"] = np.log(panel.sales)

print(f"관측 {len(panel):,}건 (판매자-월), 판매자 {panel.seller_id.nunique():,}명")
raw = panel.groupby("drop_period").sales.mean()
print(f"보정 전 판매자-월 평균 판매 건수 {raw[0]:.3f} -> {raw[1]:.3f} ({raw[1] / raw[0] - 1:+.2%})\n")


def fit(data, formula):
    return smf.ols(formula, data=data).fit(cov_type="cluster", cov_kwds={"groups": data.seller_id})


def pct(b):
    return (np.exp(b) - 1) * 100


def show(name, res):
    b = res.params["drop_period"]
    lo, hi = res.conf_int().loc["drop_period"]
    print(f"{name:<28} {pct(b):+6.2f}%  [{pct(lo):+.2f}, {pct(hi):+.2f}]  "
          f"p={res.pvalues['drop_period']:.2g}  n={int(res.nobs)}  R2={res.rsquared:.3f}")


models = {
    "M0 통제 없음": "y ~ drop_period",
    "M1 + 경력": "y ~ drop_period + C(ten_b)",
    "M2 + 신규/기존": "y ~ drop_period + C(ten_b) + C(cohort)",
    "M3 + 카테고리, 소재 주": "y ~ drop_period + C(ten_b) + C(cohort) + C(cat) + C(st)",
}

print("하락 구간 계수 (월 판매 건수 변화율)")
for name, formula in models.items():
    show(name, fit(panel, formula))

m3 = models["M3 + 카테고리, 소재 주"]
show("M3, 2018-05 제외", fit(panel[panel.ym != pd.Period("2018-05")], m3))
show("M3, 기존 판매자만", fit(panel[panel.cohort == "기존"], m3))

print("\nM3 경력·코호트 계수")
res = fit(panel, m3)
for k in res.params.index:
    if k.startswith("C(ten_b)") or k.startswith("C(cohort)"):
        lo, hi = res.conf_int().loc[k]
        print(f"  {k:<22} {pct(res.params[k]):+6.2f}%  [{pct(lo):+.2f}, {pct(hi):+.2f}]  p={res.pvalues[k]:.2g}")
