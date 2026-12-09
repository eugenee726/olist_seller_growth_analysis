/* =====================================================================================
   Olist 주별 지표 — 구매일 기준 (MySQL 8.0 · DBeaver)
   모집단 : order_status <> 'created' · 구매일 2017-01-01 ~ 2018-08-19
   단위   : 판매 건수 = (주문, 판매자) 고유 쌍. 주문 수와 다르다.
   분모   : 객단가 = 주문 수 / 저평점률 = 판매 건수 / 리드타임·지연률 = 배송 완료 건
   주의   : 컬럼이 전부 VARCHAR 이고 결측은 '' 이다. CAST(... AS DATETIME) 을 쓰면 행마다
            암묵 변환 경고가 쏟아지므로, 날짜는 ISO 문자열 그대로 비교하고 결측은 LENGTH() 로
            거른다. 숫자는 + 0 으로 변환한다.
   참고   : 주 단위에서는 2차 분해(판매자당 구매자 수 x 구매자당 주문 수)가 의미 없다.
            한 주에 같은 구매자가 같은 판매자에게 두 번 사는 일이 드물어 1.00 에 붙는다.
            2차 분해는 월 이상에서 본다.
   ===================================================================================== */
WITH O AS
(
SELECT  o.order_id
        ,o.order_status
        ,c.customer_unique_id
        ,DATE_SUB(DATE(o.order_purchase_timestamp)
                 ,INTERVAL WEEKDAY(o.order_purchase_timestamp) DAY)              AS wk
        ,IF(o.order_status = 'delivered' AND LENGTH(o.order_delivered_customer_date) >= 10
           ,DATEDIFF(o.order_delivered_customer_date, o.order_purchase_timestamp)
           ,NULL)                                                                AS lead_days
        ,IF(o.order_status = 'delivered'
            AND LENGTH(o.order_delivered_customer_date) >= 10
            AND LENGTH(o.order_estimated_delivery_date) >= 10
            AND o.order_delivered_customer_date > o.order_estimated_delivery_date
           ,1, 0)                                                                AS is_late
  FROM  olist_orders_dataset    AS o
  JOIN  olist_customers_dataset AS c ON c.customer_id = o.customer_id
 WHERE  o.order_status <> 'created'
   AND  o.order_purchase_timestamp >= '2017-01-01'
   AND  o.order_purchase_timestamp <  '2018-08-20'
)
,I AS
(
SELECT  o.wk
        ,i.order_id
        ,i.seller_id
        ,i.price         + 0 AS price
        ,i.freight_value + 0 AS freight
  FROM  O AS o
  JOIN  olist_order_items_dataset AS i ON i.order_id = o.order_id
)
,R AS
(
SELECT  o.wk
        ,v.review_score + 0 AS score
        ,IF(v.review_score + 0 BETWEEN 1 AND 3
            AND CHAR_LENGTH(TRIM(v.review_comment_message)) >= 10, 1, 0) AS low
  FROM  O AS o
  JOIN  (SELECT  order_id, review_score, review_comment_message
                ,ROW_NUMBER() OVER (PARTITION BY order_id
                                        ORDER BY review_creation_date DESC, review_id) AS rn
           FROM  olist_order_reviews_dataset) AS v
    ON  v.order_id = o.order_id AND v.rn = 1
)
,A AS
(
SELECT  wk
        ,COUNT(*)                                                  AS orders
        ,COUNT(DISTINCT customer_unique_id)                        AS buyers
        ,SUM(order_status =  'delivered')                          AS delivered
        ,SUM(order_status <> 'delivered')                          AS undelivered
        ,AVG(lead_days)                                            AS avg_lead
        ,SUM(is_late)                                              AS late
  FROM  O
 GROUP
    BY  wk
)
,B AS
(
SELECT  wk
        ,COUNT(DISTINCT order_id, seller_id) AS sales
        ,COUNT(DISTINCT seller_id)           AS sellers
        ,SUM(price)                          AS gmv
        ,SUM(freight)                        AS freight
  FROM  I
 GROUP
    BY  wk
)
,C AS
(
SELECT  wk, COUNT(*) AS reviews, AVG(score) AS avg_score, SUM(low) AS low_reviews
  FROM  R
 GROUP
    BY  wk
)
SELECT  a.wk                                                   AS `주 시작일(월)`
        ,a.orders                                              AS `주문 수`
        ,b.sales                                               AS `판매 건수(NSM)`
        ,b.sellers                                             AS `활성 판매자 수`
        ,a.buyers                                              AS `구매자 수`
        ,ROUND(b.sales / b.sellers, 3)                         AS `판매자당 판매 건수`
        ,ROUND(b.gmv              , 2)                         AS `총 매출(상품가)`
        ,ROUND(b.freight          , 2)                         AS `배송비 합`
        ,ROUND(b.gmv + b.freight  , 2)                         AS `총 거래액`
        ,ROUND(b.gmv / a.orders   , 2)                         AS `객단가`
        ,ROUND(a.avg_lead         , 2)                         AS `평균 리드타임(일)`
        ,ROUND(100 * a.late        / NULLIF(a.delivered, 0), 2) AS `지연률(%)`
        ,ROUND(100 * a.undelivered / a.orders              , 2) AS `미완료율(%)`
        ,c.reviews                                             AS `리뷰 수`
        ,ROUND(c.avg_score, 3)                                 AS `평균 평점`
        ,ROUND(100 * c.low_reviews / b.sales, 2)               AS `저평점 발생률(%)`
  FROM  A AS a
  JOIN  B AS b ON b.wk = a.wk
  LEFT
  JOIN  C AS c ON c.wk = a.wk
 ORDER
    BY  a.wk;
