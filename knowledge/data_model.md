# Data Model — Olist 원본 CSV 11개 (주문 9 + 판매자 퍼널 2)

> **1단계 소유 (전제).** 사람이 작성.

> 이 문서는 분석 전 반드시 읽는 SSOT입니다. 조인 규칙과 함정을 여기서 확정합니다.

## 1. 테이블 목록

| 파일 | 행 수 | 열 수 | 성격 |
|---|---|---|---|
| olist_orders_dataset.csv | 99,441 | 8 | 주문 (기준 테이블) |
| olist_order_items_dataset.csv | 112,650 | 7 | 주문 상품 라인 |
| olist_order_payments_dataset.csv | 103,886 | 5 | 결제 |
| olist_order_reviews_dataset.csv | 99,224 | 7 | 리뷰 |
| olist_customers_dataset.csv | 99,441 | 5 | 고객 |
| olist_sellers_dataset.csv | 3,095 | 4 | 판매자 |
| olist_products_dataset.csv | 32,951 | 9 | 상품 |
| product_category_name_translation.csv | 71 | 2 | 카테고리 번역 |
| olist_geolocation_dataset.csv | 1,000,163 | 5 | 좌표 (사용 안 함) |

## 1-b. 보조 테이블 (Marketing Funnel 데이터셋)

| 파일 | 행 수 | 열 수 | 성격 |
|---|---|---|---|
| olist_marketing_qualified_leads_dataset.csv | 8,000 | 4 | 마케팅 적격 리드(MQL) |
| olist_closed_deals_dataset.csv | 842 | 14 | 계약 성사 건 |

**조인 경로** (Kaggle 공식 노트북 기준)
```
mql ──(mql_id, 1:0..1)── closed_deals ──(seller_id)── sellers / order_items
```

**주요 컬럼**
| 테이블 | 컬럼 | 설명 |
|---|---|---|
| MQL | `mql_id`, `first_contact_date`, `landing_page_id`(495종), `origin`(10종) | 리드 식별자, 첫 접촉일, 유입 랜딩페이지, 유입 채널 |
| 계약 | `mql_id`, `seller_id`, `won_date`, `business_segment`(33종), `lead_type`(8종), `lead_behaviour_profile`, `business_type`, `sdr_id`, `sr_id` | 계약일, 업종, 리드 유형(online_medium 등), 행동 성향, 영업 담당 |

**함정**
- 계약 842건 중 `sellers` 테이블·주문 데이터에 나타나는 판매자는 **380명(45.1%)**. 나머지 462명은 주문 데이터 종료(2018-08-31)까지 첫 판매가 없거나 관측 기간 밖이다
- 계약 기록은 2018-01~08 신규 판매자 1,284명 중 **380명(약 30%)만** 덮는다 → **보조 근거로만 사용** (`RECORD.md`)
- `won_date` 범위는 2017-12-05 ~ **2018-11-14**로, 주문 데이터 종료(2018-08-31)를 넘어선다
  → 계약 후 N일 지표는 **관측 가능한 계약자만** 분모에 넣는다 (`won_date` + N일 ≤ 관측 끝 `period.observation_end`, analysis_rules 8-b)
- MQL은 2017-06-14 ~ 2018-05-31, 계약은 2017-12부터. **2017년 판매자 획득 활동은 볼 수 없다**
- `origin` 결측 60건, `unknown` 1,099건(13.7%) → 채널별 서술 시 두 값을 따로 표시
- `lead_behaviour_profile` 결측 21% → 쓰면 결측을 별도 범주로 두고 명시
- `has_company`, `has_gtin`, `average_stock`, `declared_product_catalog_size`(결측 92~93%), `declared_monthly_revenue`(842건 중 45건만 0 초과)는 **사용하지 않는다**

---

## 2. ERD

```
customers ──(customer_id, 1:1)── orders ──(order_id, 1:N)── order_items
     │                              │                            ├──(product_id)── products ──(category)── translation
     │                              ├──(order_id, 1:N)── payments └──(seller_id)── sellers
     │                              └──(order_id, 1:N)── reviews
     └── customer_unique_id : 고객 실체 식별자

mql ──(mql_id, 1:0..1)── closed_deals ──(seller_id, 1:0..1)── sellers / order_items
```

## 3. 조인 키와 카디널리티

| 조인 | 키 | 관계 | 주의 |
|---|---|---|---|
| orders → customers | customer_id | 1:1 | customer_id는 **주문마다 새로 발급** |
| orders → order_items | order_id | 1:N | 98,666건만 매칭. 775건 주문은 아이템 없음 |
| orders → payments | order_id | 1:N | 99,440건 매칭. 1건 누락. 분할결제 존재 |
| orders → reviews | order_id | 1:N | 98,673건 매칭. 한 주문에 리뷰 2건인 경우 존재 |
| order_items → sellers | seller_id | N:1 | 전체 판매자 3,095명 |
| order_items → products | product_id | N:1 | 32,951개 |
| products → translation | product_category_name | N:1 | **73개 중 2개는 번역 없음** |

## 4. 반드시 지켜야 할 함정 (위반 시 결과가 틀립니다)

### 4-1. customer_id vs customer_unique_id
`customer_id`는 99,441개로 주문 수와 같습니다. **주문 단위 식별자**입니다.
고객 단위 분석(재구매, 코호트)에는 반드시 `customer_unique_id`(96,096개)를 씁니다.

### 4-2. 주문 상태
`order_status` 8종 (아래는 전체 기간 건수). 지표별 상태 필터는 `metric_definition.md` 공통 전제를 따릅니다.
- 금액·배송(GMV·객단가·리드타임·지연율): **delivered만**
- 판매 건수·활성 판매자·판매자당 주문 수: **`created` 제외 전체** (2026-11-05 개정 — 미도착·취소도 고객이 겪은 실패이므로 모집단에 둔다. metric_definition N1 참조)
- 리뷰: **전체 상태** (미배송 고객도 리뷰를 남긴다. 미배송 주문의 저평점 비율이 매우 높으므로 delivered 기준과 함께 본다)
- 전체 주문 수, 불이행률, 첫 판매 판정: 전체 상태

| status | 건수 |
|---|---|
| delivered | 96,478 |
| shipped | 1,107 |
| canceled | 625 |
| unavailable | 609 |
| invoiced | 314 |
| processing | 301 |
| created | 5 |
| approved | 2 |

### 4-3. 결측 타임스탬프
| 컬럼 | 결측률 |
|---|---|
| order_approved_at | 0.16% |
| order_delivered_carrier_date | 1.79% |
| order_delivered_customer_date | **2.98%** |

배송일 계산 시 `order_delivered_customer_date` 결측 행은 **제외**하며, 제외 건수를 리포트에 명시합니다.

### 4-4. 분할 주문 (split order)
같은 `customer_unique_id`가 1일 이내 재주문한 597건이 확인되었습니다.
이는 재구매가 아니라 장바구니 분할입니다. 재구매 판정 시 제외합니다.
**진성 재구매 = 첫 주문의 실제 배송 완료 이후에 발생한 두 번째 주문.**

### 4-5. 리뷰 중복
`review_id` 98,410개 vs `order_id` 98,673개. 주문당 리뷰가 2건인 경우가 있습니다.
집계 시 **주문 단위로 평균**을 낸 뒤 상위 집계합니다. 리뷰 행을 그대로 세면 이중 계상됩니다.

### 4-6. 결제 분할
한 주문에 `payment_sequential` 여러 건이 존재합니다(최대 29).
바우처 부분결제가 흔하므로, 결제수단은 **has_voucher 플래그**로 다루고
주 결제수단은 바우처를 제외하고 판정합니다.

### 4-7. 카테고리 결측
`product_category_name` 결측률 1.85%. 주문에 상품이 여러 개인 경우
**최빈 카테고리, 동률이면 price 높은 쪽**으로 주문 카테고리를 확정합니다.
이 규칙은 **주문 단위**입니다. 단위가 다르면 규칙도 다릅니다.

| 단위 | 카테고리 확정 규칙 |
|---|---|
| 주문 | 최빈 카테고리, 동률이면 price **높은 쪽** |
| 판매 1건 (주문 × 판매자 쌍) | 그 판매자 상품의 최빈 카테고리, 동률이면 price **합**이 큰 쪽 |
| 판매자 주력 카테고리 | 분석기간 전체 delivered 주문에서 최다 카테고리, 동률이면 GMV 큰 쪽. **결측 카테고리는 빼고 고르고**, 결측만 판 판매자는 "(결측)" 그룹 |

판매자 주력 카테고리는 기간 전체로 고정합니다. 한계: 연도별로 주력이 바뀐 판매자의 카테고리 이동이 "카테고리 안 변화"로 잡히므로, 믹스 효과가 작게 나와도 이동이 안 보이는 것일 수 있어 해석을 단정하지 않습니다.

### 4-9. 데이터 끝 절단 (2026-09-26 추가)

**2018-08은 완전히 수집된 달이 아닙니다.** 분석기간 끝(2018-08-31)에 가까워질수록 주문이 급격히 줄어드는데, 이는 실제 거래 감소가 아니라 **수집이 끊긴 것**입니다.

`[사실]` 2018-08 일별 판매 건수를 직전 4주 같은 요일 평균과 비교한 비율:

| 8/19 | 8/20 | 8/21 | 8/22 | 8/23 | 8/25 | 8/27 | 8/29 | 8/30~31 |
|---|---|---|---|---|---|---|---|---|
| 96% | 82% | 77% | 65% | 50% | 35% | 22% | 4% | 0% |

- 8/23~31: 관측 511건 / 기대 2,332건 (21.9%). 2018-09 이후 주문은 20건뿐입니다.
- 매달 23일 이후 판매가 차지하는 비중: 2018-01~07은 16.5~35.9%인데 **2018-08만 7.9%**입니다.

**따라야 할 규칙**
- 비교 구간에 2018-08을 넣지 않습니다 (config `comparison.target` = 2018-06~07). 8월 포함 결과는 민감도로만 적습니다.
- "N일 안에" 판정과 이탈 경계는 **관측 끝 2018-08-19**를 기준으로 합니다 (config `period.observation_end`). 8/20부터 이미 기대의 82% 이하입니다.
- 8월 값을 단일 월로 인용하지 않습니다. 인용해야 하면 "수집 불완전"을 함께 적습니다.

### 4-8-a. 판매자 첫 판매일과 신규 판매자
- 첫 판매일은 **전체 데이터 기준**으로 구합니다. 분석기간 안에서만 구하면 2016년부터 판매한 판매자 118명이 2017-01~02 신규로 잡힙니다 (2017-01 신규 227명 → 실제 151명)
- 분석기간 판매자 3,068명 = 신규 2,950명 + 기간 이전부터 판매 118명

### 4-8-b. 여러 판매자가 함께 판 주문
- 한 주문에 판매자가 2명 이상인 주문이 전체 데이터에 **1,278건** 있습니다
- 판매자 단위로 셀 때는 `(order_id, seller_id)` 고유 쌍으로 셉니다 (판매자마다 1건)
- 판매자별 금액은 **그 판매자 상품의 `price` 합**입니다. 주문 전체 금액을 판매자에게 붙이면 중복 계상됩니다

### 4-8. geolocation 테이블
100만 행이며 zip 접두사당 좌표가 중복 다수입니다.
지도 시각화를 하지 않는 한 **사용하지 않습니다.** 지역 분석은 `customer_state`(27개)로 충분합니다.

## 5. 시간 축 기준

- 모든 월별 집계의 기준 시점은 **`order_purchase_timestamp`** 입니다.
- 배송 소요일 = `order_delivered_customer_date` − `order_purchase_timestamp`
  - **소수점 포함 실수 일수**로 계산한다 (총 초 ÷ 86400)
  - 내림(`.dt.days`)하면 21.9일이 21일이 되어 임계값 판정이 어긋난다. 사용 금지
- 배송 지연 = `order_delivered_customer_date` > `order_estimated_delivery_date`
- 분석 기간: **2017-01-01 ~ 2018-08-31** (선정 근거는 business_context.md 2장)
- 판매자 단위 경과일(첫 판매 후 N일, 계약 후 N일)도 **실수 일수**로 계산합니다
  - Kaggle 메타데이터의 Temporal Coverage 표기(2017-01-01~2018-06-01)는 업로더 수기 입력값이며
    실제 데이터 범위(2016-09-04~2018-10-17)와 불일치하므로 따르지 않는다

## 6. 금액 정의

- `price`: 상품 금액
- `freight_value`: 배송비 — **GMV에 포함하지 않습니다**
- **GMV = SUM(price)** (order_items 기준, 기간 필터 + delivered 필터 적용 후)
- `payment_value`: 실제 결제액. 분할결제 합산 필요. GMV 대신 쓰지 않습니다

### GMV에서 배송비를 빼는 이유 (2026-09-22 결정)
Olist의 고객은 판매자이고, 메트릭 계층은 판매자 관점(NSM: 월 판매자 판매 건수)이다. 판매자가 실제로 받는 것은 상품 매출이므로 GMV를 상품액 기준으로 둔다. 배송비는 배송비 비중(E2)에서 따로 본다.
배송비를 포함한 거래액이 필요하면 `metric_definition.md` G1-b를 쓴다.

**주의**: 리포트와 대시보드에 **"GMV = 상품액(배송비 제외), delivered 기준"을 반드시 병기**합니다.

산식 확정은 `metric_definition.md`를 따릅니다.
