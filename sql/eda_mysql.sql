/* =====================================================================================
   Olist 판매자 성장 병목 분석 — 데이터 이해 · 정합성 검사 · EDA
   엔진   : MySQL 8.0 (DBeaver). 원본 CSV를 파일명과 같은 이름의 테이블로 적재해 실행한다.
   구성   : Step 1 테이블 확인 → Step 2 키 관계·정합성 → Step 3 탐색 → Step 4 분석 단위·구간 확정
   표기   : [보완] 이 붙은 쿼리는 2026-12-01 정리하면서 추가하거나 고친 것이다.
            주석의 수치는 MySQL 8.0.46 에서 실행한 결과다 (2026-12-01).
   주의   : DBeaver 로 CSV 를 적재하면 모든 컬럼이 VARCHAR 이고 결측은 NULL 이 아니라 빈 문자열('')이다.
            결측은 NULLIF(col, '') (비교·건수) 또는 IF(col = '', NULL, col) (날짜 계산)로 바꿔 쓴다. 그대로 비교하면 ''가 모든 날짜보다
            앞서는 것으로 계산돼 날짜 역전이 부풀려진다.
   ===================================================================================== */


/* =====================================================================================
   Step 1. 테이블 확인
   ===================================================================================== */

-- 1-1. 주문 아이템: 주문 1건에 아이템 여러 행 (order_item_id = 1, 2, 3 …)
SELECT * FROM olist_order_items_dataset LIMIT 10;

-- 1-2. 상품 · 카테고리 번역
SELECT * FROM olist_products_dataset LIMIT 10;
SELECT * FROM product_category_name_translation LIMIT 10;

-- 1-3. 주문: 시점 컬럼 순서
--      order_purchase_timestamp → order_approved_at → order_delivered_carrier_date
--      → order_delivered_customer_date  (예정일: order_estimated_delivery_date)
SELECT * FROM olist_orders_dataset LIMIT 10;

-- 1-4. 리뷰: 평점은 1~5
SELECT  DISTINCT review_score
  FROM  olist_order_reviews_dataset
 ORDER
    BY  1;

-- 1-5. 결제 금액 = 상품가 합 + 배송비 합 인지 확인
--      예) 0008288aa423d2a3f00fcb17cd7d8719 : 49.90 × 2 + 13.37 × 2 = 126.54
WITH PAY_TOTAL AS
(
SELECT  order_id
        ,SUM(payment_value) AS payment_value_total
  FROM  olist_order_payments_dataset
 GROUP
    BY  1
),
ORDER_ITEM_VALUE AS
(
SELECT  order_id
        ,SUM(IFNULL(price, 0)) + SUM(IFNULL(freight_value, 0)) AS value_total   -- NULL + 1 = NULL 이므로 0 으로 바꿔 더한다
  FROM  olist_order_items_dataset
 GROUP
    BY  1
)
SELECT  PT.order_id
        ,PT.payment_value_total
        ,OIV.value_total
  FROM  PAY_TOTAL AS PT
  LEFT
  JOIN  ORDER_ITEM_VALUE AS OIV
    ON  PT.order_id = OIV.order_id
 WHERE  ROUND(PT.payment_value_total, 0) <> ROUND(OIV.value_total, 0)   -- 대부분 일치하고, 어긋나는 주문만 표본으로 본다
 LIMIT  10;

-- 1-6. 판매자 · 고객
SELECT * FROM olist_sellers_dataset LIMIT 10;
SELECT * FROM olist_customers_dataset LIMIT 10;


/* =====================================================================================
   Step 2. 키 관계 · 정합성
   ===================================================================================== */

-- 2-1. 월별 주문 수 — 수집 구간 확인
--      2016-09~12 와 2018-09~10 은 월 0~324건으로 수집이 불완전하다 → 분석 구간에서 제외
SELECT  DATE_FORMAT(order_purchase_timestamp, '%Y-%m') AS ym
        ,COUNT(DISTINCT order_id)                     AS order_count
  FROM  olist_orders_dataset
 GROUP
    BY  1
 ORDER
    BY  1;

-- 2-2. 주문 : 아이템 = 1 : N (order_id)
--      주문 99,441건 / 아이템 112,650행 / 아이템이 있는 주문 98,666건
SELECT  COUNT(*)                 AS order_rows
        ,COUNT(DISTINCT order_id) AS order_count
  FROM  olist_orders_dataset;

SELECT  COUNT(*)                 AS item_rows
        ,COUNT(DISTINCT order_id) AS order_count
  FROM  olist_order_items_dataset;

-- 2-3. 주문 ↔ 아이템 미매칭 — 아이템이 없는 주문 775건 (unavailable 603 · canceled 164 · created 5 · 기타 3)
--      [보완] 기존 주석의 755건을 775건으로 정정
SELECT  COUNT(DISTINCT o.order_id)                                       AS order_count
        ,COUNT(DISTINCT CASE WHEN oi.order_id IS NULL THEN o.order_id END) AS not_matched
  FROM  olist_orders_dataset AS o
  LEFT
  JOIN  olist_order_items_dataset AS oi
    ON  o.order_id = oi.order_id;

SELECT  o.order_status
        ,COUNT(*) AS not_matched
  FROM  olist_orders_dataset AS o
  LEFT
  JOIN  olist_order_items_dataset AS oi
    ON  o.order_id = oi.order_id
 WHERE  oi.order_id IS NULL
 GROUP
    BY  1
 ORDER
    BY  2 DESC;

-- 2-4. [보완] 주문 상태 분포 — created 5건은 결제 전 상태라 모집단에서 제외
SELECT  order_status
        ,COUNT(*)                                          AS order_count
        ,ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct
  FROM  olist_orders_dataset
 GROUP
    BY  1
 ORDER
    BY  2 DESC;

-- 2-5. 시점 컬럼 결측 — 단계별로 값이 채워진 주문 수
--      [보완] 세미콜론 누락과 남아 있던 쿼리 조각을 정리
--      [보완] 빈 문자열 결측을 NULLIF 로 처리. 승인 99,281 / 택배 인계 97,658 / 고객 수령 96,476
SELECT  COUNT(DISTINCT order_id)                                                                            AS total_orders
        ,COUNT(DISTINCT CASE WHEN order_status = 'delivered'                        THEN order_id END)        AS delivered_orders
        ,COUNT(DISTINCT CASE WHEN NULLIF(order_approved_at, '') IS NOT NULL             THEN order_id END)    AS approved_orders
        ,COUNT(DISTINCT CASE WHEN NULLIF(order_delivered_carrier_date, '') IS NOT NULL  THEN order_id END)    AS carrier_orders
        ,COUNT(DISTINCT CASE WHEN NULLIF(order_delivered_customer_date, '') IS NOT NULL THEN order_id END)    AS customer_orders
        ,COUNT(DISTINCT CASE WHEN order_status = 'delivered'
                              AND NULLIF(order_delivered_customer_date, '') IS NULL     THEN order_id END)    AS delivered_without_date  -- 8건
  FROM  olist_orders_dataset;

-- 2-6. [보완] 날짜 역전 — 뒤 단계가 앞 단계보다 이른 주문
--      승인 < 구매 0건 / 택배 인계 < 승인 1,359건 / 택배 인계 < 구매 166건 / 고객 수령 < 택배 인계 23건
--      → 리드타임은 구매일 → 고객 수령일로만 계산한다 (고객 수령 < 구매 0건)
--      결측(빈 문자열)은 비교에서 빼야 하므로 NULLIF 로 NULL 로 바꾼다 (NULL 비교 결과는 NULL → SUM 에서 제외)
SELECT  SUM(NULLIF(order_approved_at, '')             < order_purchase_timestamp)                          AS approved_before_purchase
        ,SUM(NULLIF(order_delivered_carrier_date, '')  < NULLIF(order_approved_at, ''))                    AS carrier_before_approved
        ,SUM(NULLIF(order_delivered_carrier_date, '')  < order_purchase_timestamp)                          AS carrier_before_purchase
        ,SUM(NULLIF(order_delivered_customer_date, '') < NULLIF(order_delivered_carrier_date, ''))          AS customer_before_carrier
        ,SUM(NULLIF(order_delivered_customer_date, '') < order_purchase_timestamp)                          AS customer_before_purchase
  FROM  olist_orders_dataset;

-- 2-7. customer_id vs customer_unique_id
--      customer_id 는 주문마다 새로 발급된다 (99,441개 = 주문 수). 실제 고객은 customer_unique_id (96,096명)
--      예) c2551ea089b7ebbc67a2ea8757152514 → customer_id 2개
--          (569cf68214806a39acc0f39344aea67f, c9f8da8278a23eb777ede2591b9ad3ee)
--      → 구매자 수는 customer_unique_id 로 센다
SELECT  COUNT(*)                            AS customer_rows
        ,COUNT(DISTINCT customer_id)        AS customer_id_count
        ,COUNT(DISTINCT customer_unique_id) AS customer_unique_count
  FROM  olist_customers_dataset;

SELECT  c.customer_unique_id
        ,o.customer_id
        ,o.order_purchase_timestamp
        ,oi.product_id
        ,s.seller_id
  FROM  olist_orders_dataset AS o
  LEFT
  JOIN  olist_customers_dataset AS c
    ON  o.customer_id = c.customer_id
  LEFT
  JOIN  olist_order_items_dataset AS oi
    ON  o.order_id = oi.order_id
  LEFT
  JOIN  olist_sellers_dataset AS s
    ON  oi.seller_id = s.seller_id
 WHERE  c.customer_unique_id IN ('2e3b427dc09d7b4f7430f92956b0f3e6', 'c2551ea089b7ebbc67a2ea8757152514')
 ORDER
    BY  1;

-- 2-8. 상품 : 아이템 = 1 : N (product_id) — 한 상품이 여러 번 주문된다
SELECT  COUNT(product_id), COUNT(DISTINCT product_id) FROM olist_products_dataset;
SELECT  COUNT(product_id), COUNT(DISTINCT product_id) FROM olist_order_items_dataset;

-- 2-9. 카테고리 번역 미매칭
--      ① 카테고리가 빈 상품 610개 (결과의 빈 행)  ② 번역표에 없는 카테고리 2개 (pc_gamer, portateis_cozinha_e_preparadores_de_alimentos)
SELECT  DISTINCT p.product_category_name
  FROM  olist_products_dataset AS p
  LEFT
  JOIN  product_category_name_translation AS pct
    ON  p.product_category_name = pct.product_category_name
 WHERE  pct.product_category_name IS NULL;


/* =====================================================================================
   Step 3. 탐색
   ===================================================================================== */

-- 3-1. 카테고리별 판매 — bed_bath_table > health_beauty > sports_leisure > computers_accessories > furniture_decor
SELECT  pct.product_category_name_english
        ,COUNT(DISTINCT oi.order_id) AS order_count
        ,SUM(oi.price)               AS price_total
        ,SUM(oi.freight_value)       AS freight_value_total
  FROM  olist_order_items_dataset AS oi
  LEFT
  JOIN  olist_products_dataset AS p
    ON  oi.product_id = p.product_id
  LEFT
  JOIN  product_category_name_translation AS pct
    ON  p.product_category_name = pct.product_category_name
 GROUP
    BY  1
 ORDER
    BY  2 DESC;

-- 3-2. 고객당 주문 수 — 2회 이상 구매한 고객은 3.12% 뿐이다 (재구매 희소)
WITH ORDER_BY_CUSTOMER AS
(
SELECT  c.customer_unique_id
        ,COUNT(DISTINCT o.order_id) AS order_count
  FROM  olist_orders_dataset AS o
  JOIN  olist_customers_dataset AS c
    ON  o.customer_id = c.customer_id
 GROUP
    BY  1
)
SELECT  CASE WHEN order_count >= 5 THEN '5+'
             ELSE CAST(order_count AS CHAR)
        END                                                 AS order_segment
        ,COUNT(*)                                           AS customer_cnt
        ,ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct
  FROM  ORDER_BY_CUSTOMER
 GROUP
    BY  1
 ORDER
    BY  1;

-- 3-3. 함께 사는 카테고리 — 가구·인테리어 계열 조합이 많다
--      [보완] 임시 테이블(CREATE TABLE ORDER_LISTS) 대신 CTE 로 바꿔 DB에 흔적을 남기지 않는다
WITH ORDER_CATES AS
(
SELECT  oi.order_id
        ,GROUP_CONCAT(DISTINCT pct.product_category_name_english
                      ORDER BY pct.product_category_name_english) AS product_cates
  FROM  olist_order_items_dataset AS oi
  LEFT
  JOIN  olist_products_dataset AS p
    ON  oi.product_id = p.product_id
  LEFT
  JOIN  product_category_name_translation AS pct
    ON  p.product_category_name = pct.product_category_name
 GROUP
    BY  1
)
SELECT  product_cates
        ,COUNT(*) AS order_count
  FROM  ORDER_CATES
 WHERE  product_cates LIKE '%,%'
 GROUP
    BY  1
 ORDER
    BY  2 DESC
 LIMIT  20;

-- 3-4. 배송 리드타임 (구매일 → 고객 수령일, 일)
--      [보완] 지역별 평균은 주문 단위로 계산한다. 아이템과 조인하면 아이템이 많은 주문이 중복 가중된다.
--      [보완] 빈 문자열은 IF(col = '', NULL, col) 로 바꾼다. NULLIF 를 쓰면 MySQL 8.0 이 결과를 정수로 해석해 DATEDIFF 가 NULL 이 된다.
-- 3-4-a. 카테고리별 (주문 × 카테고리 단위)
WITH DELIVERY_BY_CATEGORY AS
(
SELECT  DISTINCT o.order_id
        ,pct.product_category_name_english
        ,DATEDIFF(IF(o.order_delivered_customer_date = '', NULL, o.order_delivered_customer_date), o.order_purchase_timestamp) AS arrived_day
  FROM  olist_orders_dataset AS o
  JOIN  olist_order_items_dataset AS oi
    ON  o.order_id = oi.order_id
  LEFT
  JOIN  olist_products_dataset AS p
    ON  oi.product_id = p.product_id
  LEFT
  JOIN  product_category_name_translation AS pct
    ON  p.product_category_name = pct.product_category_name
 WHERE  o.order_delivered_customer_date <> ''
)
SELECT  product_category_name_english
        ,COUNT(*)         AS order_count
        ,AVG(arrived_day) AS avg_arrived_day
  FROM  DELIVERY_BY_CATEGORY
 GROUP
    BY  1
 ORDER
    BY  3 DESC;

-- 3-4-b. 주(state)별 (주문 단위)
SELECT  c.customer_state
        ,COUNT(*)                                                                    AS order_count
        ,AVG(DATEDIFF(IF(o.order_delivered_customer_date = '', NULL, o.order_delivered_customer_date), o.order_purchase_timestamp)) AS avg_arrived_day
  FROM  olist_orders_dataset AS o
  JOIN  olist_customers_dataset AS c
    ON  o.customer_id = c.customer_id
 WHERE  o.order_delivered_customer_date <> ''
 GROUP
    BY  1
 ORDER
    BY  3 DESC;

-- 3-5. 주(state)별 고객 수와 판매자 수 — 판매자의 59.7%가 SP(상파울루)에 있다
WITH CUSTOMER_CNT AS
(
SELECT  customer_state, COUNT(DISTINCT customer_unique_id) AS customer_cnt
  FROM  olist_customers_dataset
 GROUP
    BY  1
),
SELLER_CNT AS
(
SELECT  seller_state, COUNT(DISTINCT seller_id) AS seller_cnt
  FROM  olist_sellers_dataset
 GROUP
    BY  1
)
SELECT  c.customer_state
        ,c.customer_cnt
        ,IFNULL(s.seller_cnt, 0) AS seller_cnt
  FROM  CUSTOMER_CNT AS c
  LEFT
  JOIN  SELLER_CNT AS s
    ON  c.customer_state = s.seller_state
 ORDER
    BY  3 DESC;


/* =====================================================================================
   Step 4. [보완] 분석 단위 · 구간 확정
   ===================================================================================== */

-- 4-1. 수집 경계 — 2018-08 말 일별 주문이 급감하고 9월 이후는 하루 0~4건
--      → 분석 구간을 구매일 2017-01-01 ~ 2018-08-19 로 둔다
SELECT  DATE(order_purchase_timestamp) AS purchase_date
        ,COUNT(*)                      AS order_count
  FROM  olist_orders_dataset
 WHERE  order_purchase_timestamp >= '2018-08-01'
 GROUP
    BY  1
 ORDER
    BY  1;

-- 4-2. 분석 모집단 — 구간 내, created 제외
--      주문 97,886건 / (주문, 판매자) 고유 쌍 = 판매 건수 98,488건
--      한 주문에 판매자가 여럿이면 판매자마다 1건으로 센다 → 판매자 단위 지표의 기본 단위
SELECT  COUNT(*) AS order_count
  FROM  olist_orders_dataset
 WHERE  order_status <> 'created'
   AND  order_purchase_timestamp >= '2017-01-01'
   AND  order_purchase_timestamp <  '2018-08-20';

SELECT  COUNT(*)                  AS sales_count      -- (주문, 판매자) 쌍
        ,COUNT(DISTINCT order_id) AS order_with_items
  FROM  (
        SELECT  DISTINCT oi.order_id, oi.seller_id
          FROM  olist_order_items_dataset AS oi
          JOIN  olist_orders_dataset AS o
            ON  oi.order_id = o.order_id
         WHERE  o.order_status <> 'created'
           AND  o.order_purchase_timestamp >= '2017-01-01'
           AND  o.order_purchase_timestamp <  '2018-08-20'
        ) AS pairs;
