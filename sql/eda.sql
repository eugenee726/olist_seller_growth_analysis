-- =====================================================================
-- Olist 판매자 성장 병목 분석 — 2단계 EDA
-- 엔진: DuckDB (CSV 직접 조회)      실행: python3 src/run_sql.py        
--
-- 집계 기준: order_purchase_timestamp (구매일)
--   근거 — knowledge/metric_definition.md 14행 "분석 기간 = config period
--   (order_purchase_timestamp 기준)", 121·246·280행도 동일.
--   배송 완료일 기준으로 집계하면 ① 리드타임이 줄어들 때 주문이 앞 달로 당겨
--   집계되어 월별 값이 왜곡되고 ② 배송 미완료(미도착·취소) 주문이 통째로
--   빠져 가장 심각한 실패가 지표에서 사라진다.
-- =====================================================================

CREATE OR REPLACE VIEW orders    AS SELECT * FROM read_csv_auto('data/olist_orders_dataset.csv');
CREATE OR REPLACE VIEW items     AS SELECT * FROM read_csv_auto('data/olist_order_items_dataset.csv');
CREATE OR REPLACE VIEW reviews   AS SELECT * FROM read_csv_auto('data/olist_order_reviews_dataset.csv');
CREATE OR REPLACE VIEW customers AS SELECT * FROM read_csv_auto('data/olist_customers_dataset.csv');
CREATE OR REPLACE VIEW products  AS SELECT * FROM read_csv_auto('data/olist_products_dataset.csv');


-- ── Q1. 주문 상태 분포 ────────────────────────────────────────────────
-- @name q1_order_status
SELECT order_status, COUNT(*) AS 건수,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS 비중_pct
FROM orders GROUP BY 1 ORDER BY 건수 DESC;


-- ── Q2. 핵심 필드 결측과 날짜 정합성 ──────────────────────────────────
-- @name q2_integrity
SELECT COUNT(*)                                                             AS 전체주문,
       COUNT(*) FILTER (WHERE order_status='delivered')                     AS delivered,
       COUNT(*) FILTER (WHERE order_delivered_customer_date IS NULL)        AS 배송완료일_결측,
       COUNT(*) FILTER (WHERE order_approved_at IS NULL)                    AS 승인일_결측,
       COUNT(*) FILTER (WHERE order_delivered_customer_date
                            < order_purchase_timestamp)                     AS 날짜역전,
       COUNT(*) FILTER (WHERE order_id NOT IN (SELECT order_id FROM items)) AS 아이템_미매칭
FROM orders;


-- ── Q3. 분석 단위 — 주문이 아니라 (주문, 판매자) 쌍 ──────────────────
-- @name q3_unit_definition
WITH pair AS (SELECT DISTINCT order_id, seller_id FROM items)
SELECT (SELECT COUNT(*) FROM orders)                                   AS 주문수,
       (SELECT COUNT(*) FROM pair)                                     AS 판매건수_쌍,
       ROUND((SELECT COUNT(*) FROM pair)/(SELECT COUNT(*) FROM orders)::DOUBLE,4) AS 쌍_대_주문;


-- ── Q4. 수집 경계 ① 동일 요일 대비 연속 감소 ─────────────────────────
-- 구매일 기준. 2018-08-20 부터 12일 연속 감소. 평시 최대 연속 감소는 4회.
-- config/analysis.yaml 의 observation_end: 2018-08-19 와 같은 결론.
-- @name q4_collection_boundary
WITH d AS (SELECT CAST(order_purchase_timestamp AS DATE) 일자, COUNT(*) 주문
           FROM orders GROUP BY 1),
w AS (SELECT 일자, DAYNAME(일자) 요일, 주문,
             LAG(주문) OVER (PARTITION BY DAYOFWEEK(일자) ORDER BY 일자) 전주_동일요일 FROM d)
SELECT 일자, 요일, 주문, 전주_동일요일,
       CASE WHEN 주문 < 전주_동일요일 THEN '감소' ELSE '' END AS 판정
FROM w WHERE 일자 BETWEEN DATE '2018-08-15' AND DATE '2018-08-31' ORDER BY 일자;


-- ── Q5. 수집 경계 ② 하위 레코드 보존율 ───────────────────────────────
-- @name q5_retention
SELECT CAST(order_purchase_timestamp AS DATE) AS 구매일, COUNT(*) AS 주문,
       ROUND(100.0*COUNT(*) FILTER (WHERE order_approved_at IS NOT NULL)/COUNT(*),1) AS 승인_보존율,
       ROUND(100.0*COUNT(*) FILTER (WHERE order_id IN (SELECT order_id FROM items))/COUNT(*),1) AS 아이템_보존율
FROM orders WHERE order_purchase_timestamp >= DATE '2018-08-24'
GROUP BY 1 ORDER BY 1;


-- ── Q6. 데이터 함정 ① 상품 카탈로그 생존 편향 ────────────────────────
-- @name q6_survivorship
SELECT COUNT(*) AS 전체_상품,
       COUNT(*) FILTER (WHERE product_id NOT IN
         (SELECT product_id FROM items WHERE product_id IS NOT NULL)) AS 미판매_상품
FROM products;


-- ── Q7. 데이터 함정 ② customer_id 는 사람이 아니라 주문 단위 키 ──────
-- @name q7_customer_key
SELECT COUNT(*) AS customers_행, COUNT(DISTINCT customer_id) AS customer_id_고유,
       COUNT(DISTINCT customer_unique_id) AS customer_unique_id_고유
FROM customers;


-- ── Q8. 분석 모집단 — 구매일 기준, 전체 상태 ─────────────────────────
-- 배송 미완료(미도착·취소)도 포함한다. 주문했는데 받지 못한 것은 고객에게
-- 가장 심각한 실패이고, 이를 빼면 품질 개선이 실제보다 크게 보인다.
-- @name q8_base_population
CREATE OR REPLACE TABLE base_orders AS
SELECT o.order_id, c.customer_unique_id, o.order_status,
       o.order_purchase_timestamp                          AS 구매일시,
       o.order_delivered_customer_date                     AS 배송완료일시,
       STRFTIME(o.order_purchase_timestamp, '%Y-%m')       AS 구매월,
       (o.order_delivered_customer_date IS NOT NULL)       AS 배송완료,
       DATE_DIFF('day', o.order_purchase_timestamp,
                        o.order_delivered_customer_date)   AS 리드타임,
       (o.order_delivered_customer_date > o.order_estimated_delivery_date) AS 기한초과
FROM orders o JOIN customers c USING (customer_id)
WHERE o.order_purchase_timestamp >= DATE '2017-01-01'
  AND o.order_purchase_timestamp <  DATE '2018-08-20'   -- config observation_end
  AND o.order_status <> 'created';

CREATE OR REPLACE TABLE base_pairs AS
SELECT DISTINCT i.order_id, i.seller_id, b.구매월, b.배송완료
FROM items i JOIN base_orders b USING (order_id);

SELECT COUNT(*) AS 모집단_주문,
       COUNT(*) FILTER (WHERE 배송완료) AS 배송완료,
       COUNT(*) FILTER (WHERE NOT 배송완료) AS 미완료,
       (SELECT COUNT(*) FROM base_pairs) AS 판매건수_쌍
FROM base_orders;


-- ── Q9. mart_monthly — 구매월 기준 지표 트리 ─────────────────────────
-- 리드타임과 지연률만 배송 완료 건에서 계산한다 (미완료는 값이 없다).
-- 제외 건수를 함께 보고한다 (metric_definition Q2 제외 조건).
-- @name q9_mart_monthly
CREATE OR REPLACE TABLE mart_monthly AS
WITH p AS (
  SELECT 구매월 AS ym, COUNT(*) AS 판매건수, COUNT(DISTINCT seller_id) AS 활성판매자
  FROM base_pairs GROUP BY 1),
o AS (
  SELECT 구매월 AS ym, COUNT(*) AS 주문수,
         COUNT(DISTINCT customer_unique_id)                AS 구매자수,
         COUNT(*) FILTER (WHERE NOT 배송완료)               AS 미완료주문,
         AVG(리드타임) FILTER (WHERE 배송완료)              AS 평균리드타임,
         AVG(CASE WHEN 기한초과 THEN 1.0 ELSE 0.0 END)
             FILTER (WHERE 배송완료)                        AS 지연률
  FROM base_orders GROUP BY 1),
g AS (
  SELECT b.구매월 AS ym, SUM(i.price) AS gmv
  FROM base_orders b JOIN items i USING (order_id) GROUP BY 1),
r AS (
  SELECT b.구매월 AS ym, AVG(rv.review_score) AS 평균평점,
         COUNT(*) FILTER (WHERE rv.review_score <= 3
                            AND LENGTH(COALESCE(rv.review_comment_message,'')) >= 10) AS 저평점_본문
  FROM base_orders b JOIN reviews rv USING (order_id) GROUP BY 1)
SELECT p.ym, p.판매건수, p.활성판매자,
       p.판매건수 / p.활성판매자::DOUBLE     AS 판매자당,
       o.구매자수 / p.활성판매자::DOUBLE     AS 판매자당_구매자,
       o.주문수   / o.구매자수::DOUBLE       AS 구매자당_주문,
       o.주문수, o.미완료주문,
       ROUND(100.0*o.미완료주문/o.주문수, 2) AS 미완료율_pct,
       ROUND(g.gmv, 0) AS gmv,
       ROUND(g.gmv / o.주문수, 2)            AS 객단가,
       ROUND(o.평균리드타임, 2)               AS 평균리드타임,
       ROUND(100*o.지연률, 2)                AS 지연률_pct,
       ROUND(r.평균평점, 3)                  AS 평균평점,
       r.저평점_본문,
       ROUND(100.0*r.저평점_본문 / p.판매건수, 2) AS 저평점_발생률_pct
FROM p JOIN o USING (ym) JOIN g USING (ym) JOIN r USING (ym)
ORDER BY p.ym;

SELECT ym, 판매건수, 활성판매자, ROUND(판매자당,3) 판매자당, 주문수, 미완료율_pct,
       객단가, 평균리드타임, 지연률_pct, 평균평점, 저평점_본문, 저평점_발생률_pct
FROM mart_monthly WHERE ym >= '2017-12';


-- ── Q10. 분해 항등식 검증 ─────────────────────────────────────────────
-- @name q10_identity
SELECT MAX(ABS(판매자당_구매자*구매자당_주문 - 주문수/활성판매자::DOUBLE)) AS 주문기준_최대오차,
       ROUND(AVG(판매건수/주문수::DOUBLE), 4)                             AS 평균_쌍_대_주문
FROM mart_monthly;


-- ── Q11. 비교 구간 요약 (풀링) ───────────────────────────────────────
-- 구간 정의는 config/analysis.yaml comparison_v2
-- @name q11_window_compare
WITH w AS (
  SELECT CASE WHEN ym BETWEEN '2018-01' AND '2018-04' THEN '안정 2018-01~04'
              WHEN ym BETWEEN '2018-05' AND '2018-07' THEN '하락 2018-05~07' END AS 구간, *
  FROM mart_monthly WHERE ym BETWEEN '2018-01' AND '2018-07')
SELECT 구간,
       SUM(판매건수) AS 판매건수_합, ROUND(AVG(판매건수),0) AS 판매건수_월평균,
       ROUND(AVG(활성판매자),0) AS 활성판매자_월평균, ROUND(AVG(판매자당),2) AS 판매자당_월평균,
       SUM(주문수) AS 주문수_합, ROUND(100.0*SUM(미완료주문)/SUM(주문수),2) AS 미완료율_pct,
       ROUND(SUM(gmv)/SUM(주문수),2) AS 객단가,
       ROUND(AVG(평균리드타임),2) AS 평균리드타임,
       SUM(저평점_본문) AS 저평점_합,
       ROUND(100.0*SUM(저평점_본문)/SUM(판매건수),2) AS 저평점_발생률_pct
FROM w GROUP BY 1 ORDER BY 1;
