"""2018-05 트럭운전사 파업(05-21 ~ 06-01)이 하락 구간 결론을 바꾸는지 확인

1. 파업 전후 일별 판매 건수
2. 비교 구간을 바꿨을 때 판매 건수, 활성 판매자, 판매자당 판매 건수 변화
   (판매자당은 README와 같게 월별 비율의 평균)

실행: python src/03_deep_dive/strike_check.py
"""
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parents[2] / "data"

orders = pd.read_csv(DATA / "olist_orders_dataset.csv", parse_dates=["order_purchase_timestamp"])
items = pd.read_csv(DATA / "olist_order_items_dataset.csv", usecols=["order_id", "seller_id"])
orders = orders[
    (orders.order_status != "created")
    & (orders.order_purchase_timestamp >= "2017-01-01")
    & (orders.order_purchase_timestamp < "2018-08-20")
]

sales = items.drop_duplicates().merge(orders[["order_id", "order_purchase_timestamp"]], on="order_id")
sales["date"] = sales.order_purchase_timestamp.dt.date
sales["ym"] = sales.order_purchase_timestamp.dt.strftime("%Y-%m")

daily = sales.groupby("date").size()
print("일별 판매 건수 (2018-05-14 ~ 06-06)")
print(daily.loc[pd.Timestamp("2018-05-14").date():pd.Timestamp("2018-06-06").date()].to_string())

monthly = sales.groupby("ym").agg(sales=("order_id", "size"), sellers=("seller_id", "nunique"))
monthly["per_seller"] = monthly.sales / monthly.sellers


def months(a, b):
    return [f"2018-{m:02d}" for m in range(a, b + 1)]


def compare(name, stable, drop):
    s, d = monthly.loc[stable].mean(), monthly.loc[drop].mean()
    print(f"{name:<22} 판매 건수 {d.sales / s.sales - 1:+.1%}  "
          f"활성 판매자 {d.sellers / s.sellers - 1:+.1%}  판매자당 {d.per_seller / s.per_seller - 1:+.1%}")


print("\n비교 구간별 변화")
compare("1~4월 vs 5~7월 (본문)", months(1, 4), months(5, 7))
compare("1~4월 vs 6~7월", months(1, 4), months(6, 7))
compare("2~4월 vs 6~7월", months(2, 4), months(6, 7))
