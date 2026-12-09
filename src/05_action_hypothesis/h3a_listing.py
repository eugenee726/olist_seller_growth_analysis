"""H3-a 리스팅 품질과 설명불일치 발생률

리스팅 품질 대리지표: 설명 길이(product_description_lenght), 사진 수(product_photos_qty)
단일 상품 주문만 사용 (리뷰 라벨이 어느 상품 것인지 분명하도록)
검정: 분위별 카이제곱, Cochran-Armitage 추세검정, 카테고리 보정 오즈비(Mantel-Haenszel, 최고 vs 최저 분위)

실행: python src/05_action_hypothesis/h3a_listing.py
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

orders = pd.read_csv(DATA / "olist_orders_dataset.csv", parse_dates=["order_purchase_timestamp"])
items = pd.read_csv(DATA / "olist_order_items_dataset.csv")
products = pd.read_csv(DATA / "olist_products_dataset.csv")
labels = pd.read_csv(ROOT / "outputs" / "labels_7006.csv", encoding="utf-8-sig")

orders = orders[
    (orders.order_status != "created")
    & (orders.order_purchase_timestamp >= "2017-01-01")
    & (orders.order_purchase_timestamp < "2018-08-20")
]
print(f"모집단 주문 {len(orders):,}건")

df = items.merge(orders[["order_id"]], on="order_id")
n_products = df.groupby("order_id").product_id.nunique()
single = n_products[n_products == 1].index
df = df[df.order_id.isin(single)].drop_duplicates(["order_id", "product_id"])

mismatch = set(labels.loc[labels["유형"] == "설명불일치", "order_id"])
low = set(labels.order_id)

df = df.merge(products[["product_id", "product_category_name",
                        "product_description_lenght", "product_photos_qty"]], on="product_id", how="left")
df = df.dropna(subset=["product_description_lenght", "product_photos_qty"])
df["mis"] = df.order_id.isin(mismatch).astype(int)
df["low"] = df.order_id.isin(low).astype(int)
print(f"단일 상품 판매 {len(df):,}건, 설명불일치 {df.mis.sum():,}건, 저평점 {df.low.sum():,}건")


def trend_test(n, x):
    """Cochran-Armitage 추세검정"""
    k = np.arange(len(n))
    N, X = n.sum(), x.sum()
    kbar = (n * k).sum() / N
    num = (x * (k - kbar)).sum()
    var = X * (N - X) / N * (n * (k - kbar) ** 2).sum() / N
    z = num / np.sqrt(var)
    return z, 2 * (1 - stats.norm.cdf(abs(z)))


def mh_odds_ratio(data, lo, hi):
    """카테고리 층별 Mantel-Haenszel 오즈비 (hi 분위 / lo 분위)"""
    num = den = 0.0
    for _, g in data[data.bin.isin([lo, hi])].groupby("product_category_name"):
        a = ((g.bin == hi) & (g.mis == 1)).sum()
        b = ((g.bin == hi) & (g.mis == 0)).sum()
        c = ((g.bin == lo) & (g.mis == 1)).sum()
        d = ((g.bin == lo) & (g.mis == 0)).sum()
        t = a + b + c + d
        if t:
            num += a * d / t
            den += b * c / t
    return num / den


def by_bins(col, title):
    df["bin"] = pd.qcut(df[col], 5, duplicates="drop")
    g = df.groupby("bin", observed=True).agg(
        n=("mis", "size"), median=(col, "median"), mis=("mis", "sum"), low=("low", "sum"))
    g["설명불일치%"] = (g.mis / g.n * 100).round(2)
    g["저평점%"] = (g.low / g.n * 100).round(2)

    print(f"\n{title}")
    print(g[["n", "median", "mis", "설명불일치%", "저평점%"]].to_string())

    chi2, p, _, _ = stats.chi2_contingency(np.array([g.mis, g.n - g.mis]))
    z, pz = trend_test(g.n.values, g.mis.values)
    odds = mh_odds_ratio(df, g.index[0], g.index[-1])
    print(f"카이제곱 {chi2:.2f} (p={p:.3f}), 추세 z={z:.3f} (p={pz:.3f}), 카테고리 보정 OR {odds:.3f}")


by_bins("product_description_lenght", "설명 길이 분위")
by_bins("product_photos_qty", "사진 수 분위")
