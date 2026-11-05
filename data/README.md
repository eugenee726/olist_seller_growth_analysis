# 원본 데이터

Kaggle 의 Olist 공개 데이터셋 **두 종**을 이 폴더에 받는다. 라이선스상 원본은
저장소에 포함하지 않는다.

## 1. Brazilian E-Commerce Public Dataset by Olist

https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

```
olist_orders_dataset.csv
olist_order_items_dataset.csv
olist_order_reviews_dataset.csv
olist_customers_dataset.csv
olist_products_dataset.csv
```

주문·아이템·리뷰·고객·상품. 2~3장 지표와 5-2~5-7절에 쓴다.

## 2. Marketing Funnel by Olist

https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist

```
olist_marketing_qualified_leads_dataset.csv
olist_closed_deals_dataset.csv
```

마케팅 리드와 계약. **5-1절 판매자 획득 퍼널이 이 두 테이블에서 나온다.**
주문 데이터셋과는 `seller_id` 로 연결된다.

## 받기

```bash
pip install kaggle
# 계정 Settings 에서 API 토큰을 받아 ~/.kaggle/kaggle.json 에 둔다
kaggle datasets download -d olistbr/brazilian-ecommerce   -p . --unzip
kaggle datasets download -d olistbr/marketing-funnel-olist -p . --unzip
```

두 데이터셋에는 위 7종 외의 파일(`geolocation`, `order_payments`, `sellers`,
`product_category_name_translation`)도 들어 있다. 분석에 쓰지 않으므로 그대로 두어도
된다.
