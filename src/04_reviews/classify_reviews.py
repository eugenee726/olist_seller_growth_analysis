# -*- coding: utf-8 -*-
"""저평점 리뷰 유형 전수 분류 — Anthropic API

주: SDK 2.x 의 messages.create 에는 temperature 파라미터가 없다(API에서 제거).
    재현성은 모델명·프롬프트·배치 크기를 고정하고 라벨 CSV 를 산출물로 남겨 확보한다.

사용:
  python src/04_reviews/classify_reviews.py --limit 50      # 파일럿
  python src/04_reviews/classify_reviews.py                 # 전수

키는 프로젝트 루트 .env 의 ANTHROPIC_API_KEY 에서 읽는다 (.gitignore 처리됨).
전수 결과는 outputs/labels_7006.csv 에 이어서 저장하므로 중단 후 재실행 가능.
--limit 파일럿 결과는 outputs/labels_pilot.csv 에 따로 저장한다.
"""
import os, sys, json, time, argparse, pathlib
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT  = ROOT / 'outputs' / 'labels_7006.csv'
PILOT = ROOT / 'outputs' / 'labels_pilot.csv'   # --limit 는 전수 결과를 덮지 않는다
MODEL = os.environ.get('CLASSIFY_MODEL', 'claude-haiku-4-5')
BATCH = 25

# ── .env 로드 (값은 출력하지 않는다) ──────────────────────────────────
env = ROOT / '.env'                       # 없으면 환경변수를 그대로 쓴다
if env.exists():
    for line in env.read_text(encoding='utf-8').splitlines():
        if '=' in line and not line.strip().startswith('#'):
            k, v = line.split('=', 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"\''))
if not os.environ.get('ANTHROPIC_API_KEY'):
    sys.exit('ANTHROPIC_API_KEY 가 없다. .env 를 만들거나(.env.example 참고) '
             '환경변수로 넣어라:  export ANTHROPIC_API_KEY=sk-ant-...')

TYPES = ['배송지연·미도착', '수량부족·일부누락', '설명불일치', '파손·불량', '판매자응대', '기타·불명']
CODE  = dict(zip('DQMBSO', TYPES))

SYSTEM = """브라질 이커머스 플랫폼의 저평점(1~3점) 리뷰를 유형 하나로 분류한다.
포르투갈어 본문만 보고 판단하며, 주문 기록은 주어지지 않는다.

유형 (반드시 아래 코드 하나만 고른다):
D = 배송지연·미도착   배송이 늦었거나 끝내 받지 못했다
Q = 수량부족·일부누락  주문한 것 중 일부만 왔다, 개수가 모자란다
M = 설명불일치        받은 물건이 설명·사진과 다르다, 다른 물건이 왔다, 품질이 기대에 못 미친다
B = 파손·불량         물리적으로 깨졌거나 작동하지 않는다
S = 판매자응대        문의·취소·반품 요청에 응답이 없다
O = 기타·불명         위에 해당하지 않거나 내용만으로 판단할 수 없다

규칙:
- 불만이 여러 개면 가장 먼저·강하게 언급된 것 하나를 고른다.
- 물건을 받지 못한 것(D)과 일부만 받은 것(Q)을 구분한다.
- 다른 물건이 왔거나 설명과 다른 것(M)과 깨진 것(B)을 구분한다.
- 내용이 없거나 칭찬만 있으면 O 로 둔다.

출력은 JSON 배열 하나만. 설명하지 않는다.
형식: [{"no": 1, "code": "D"}, {"no": 2, "code": "M"}]"""


def load_population():
    import duckdb
    con = duckdb.connect()
    con.execute(f"SET home_directory='{ROOT}'")
    q = f"""
    -- 구매일 기준. 지표 정의서 전 항목의 기준이며 배송 미완료 주문도 모집단에 둔다.
    -- 배송완료월로 집계하면 리드타임이 줄 때 주문이 앞 달로 당겨지고 미완료가 통째로 빠진다.
    WITH o AS (
      SELECT order_id, STRFTIME(order_purchase_timestamp,'%Y-%m') ym
      FROM read_csv_auto('{ROOT}/data/olist_orders_dataset.csv')
      WHERE order_status <> 'created'
        AND order_purchase_timestamp >= DATE '2017-01-01'
        AND order_purchase_timestamp <  DATE '2018-08-20'
    )
    SELECT r.review_id, r.order_id, o.ym,
           CASE WHEN o.ym BETWEEN '2018-01' AND '2018-04' THEN '안정'
                WHEN o.ym BETWEEN '2018-05' AND '2018-07' THEN '하락' END AS 구간,
           r.review_score, r.review_comment_message AS 본문
    FROM read_csv_auto('{ROOT}/data/olist_order_reviews_dataset.csv') r
    JOIN o USING (order_id)
    WHERE r.review_score <= 3
      AND LENGTH(COALESCE(r.review_comment_message,'')) >= 10
      AND o.ym BETWEEN '2018-01' AND '2018-07'
    ORDER BY r.review_id"""
    df = con.execute(q).fetchdf()
    df.insert(0, 'no', range(1, len(df) + 1))
    return df


def classify(client, rows):
    payload = '\n'.join(
        f"{r.no}|{str(r.본문)[:600].replace(chr(10),' ')}" for r in rows.itertuples())
    msg = client.messages.create(
        model=MODEL, max_tokens=2000, system=SYSTEM,
        messages=[{'role': 'user', 'content': payload}])
    txt = msg.content[0].text.strip()
    txt = txt[txt.index('['):txt.rindex(']') + 1]
    return {int(d['no']): d['code'] for d in json.loads(txt)}, msg.usage


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0, help='파일럿용 건수 제한')
    a = ap.parse_args()

    import anthropic
    client = anthropic.Anthropic()
    df = load_population()
    print(f'모집단 {len(df)}건  (안정 {(df.구간=="안정").sum()} / 하락 {(df.구간=="하락").sum()})')

    done = {}
    if OUT.exists() and not a.limit:
        prev = pd.read_csv(OUT)
        done = dict(zip(prev.no, prev.code))
        print(f'  기존 결과 {len(done)}건 이어받음')

    todo = df[~df.no.isin(done)]
    if a.limit:
        todo = todo.head(a.limit)

    tin = tout = 0
    t0 = time.time()
    for i in range(0, len(todo), BATCH):
        chunk = todo.iloc[i:i + BATCH]
        for attempt in range(3):
            try:
                got, usage = classify(client, chunk)
                break
            except Exception as e:
                if attempt == 2:
                    print(f'  [실패] {chunk.no.min()}~{chunk.no.max()}: {e}', file=sys.stderr)
                    got, usage = {}, None
                else:
                    time.sleep(2 ** attempt)
        done.update(got)
        if usage:
            tin += usage.input_tokens; tout += usage.output_tokens
        pct = min(i + BATCH, len(todo)) / len(todo) * 100
        print(f'\r  {min(i+BATCH,len(todo))}/{len(todo)} ({pct:.0f}%) '
              f'in {tin:,} out {tout:,} tok  {time.time()-t0:.0f}s', end='', flush=True)
    print()

    res = df[df.no.isin(done)].copy()
    res['code'] = res.no.map(done)
    res['유형'] = res.code.map(CODE)
    dest = PILOT if a.limit else OUT      # 파일럿 결과를 전수 라벨과 섞지 않는다
    res.to_csv(dest, index=False, encoding='utf-8-sig')
    print(f'저장: {dest}  ({len(res)}건)')
    print(f'토큰: 입력 {tin:,} / 출력 {tout:,}  (이번 실행분)')
    if a.limit:
        per = (tin + tout) / max(len(todo), 1)
        print(f'건당 평균 {per:.0f} 토큰 → 전수 {len(df)}건 예상 '
              f'입력 {tin/len(todo)*len(df):,.0f} / 출력 {tout/len(todo)*len(df):,.0f} 토큰')


if __name__ == '__main__':
    main()
