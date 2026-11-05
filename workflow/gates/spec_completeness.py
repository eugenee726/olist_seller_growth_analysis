# -*- coding: utf-8 -*-
"""spec_completeness — 사양 공백 탐지

지표 정의서의 각 지표 표에 필수 항목이 채워져 있는지 본다.
하나라도 비면 BLOCK — 생성 단계를 시작하지 않는다.

역산한 사고: 2026-11-04. N1(월 판매자 판매 건수) 표에 '집계 조건'은 있었으나
시간 축(구매일/배송완료일)이 명시되지 않았고, 그 빈 칸을 사람이 임의로
'배송 완료월'로 메웠다. 정의서 다른 항목은 모두 order_purchase_timestamp
기준이었으므로, 이 한 칸 때문에 NSM 하락폭이 -2.4% 로 과소 보고됐다
(올바른 값 -8.0%).
"""
import re, sys, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = ROOT / 'knowledge' / 'metric_definition.md'

REQUIRED = ['정의', '계산식', '집계 조건']          # 모든 지표가 가져야 할 항목

# 시간 축 점검은 "기간 단위로 집계하는 지표"에만 건다.
# 코호트·판매자 단위 지표는 자기 기준 시점(첫 판매월 등)을 따로 갖는다.
PERIOD_MARK = ['월 단위', '일 단위', '주 단위']
TIME_KEYS = ['order_purchase_timestamp', 'order_delivered_customer_date',
             'order_approved_at', '구매일', '구매월',
             '배송 완료일', '배송완료월', '시간:']


def parse_metrics(text):
    """### <ID>. <이름> 아래의 표를 지표 하나로 읽는다."""
    out = []
    blocks = re.split(r'\n### ', text)
    for b in blocks[1:]:
        head = b.split('\n', 1)[0].strip()
        if '→' in head:                              # 다른 항목으로 이동된 지표
            continue
        rows = dict(re.findall(r'^\|\s*([^|]+?)\s*\|\s*(.+?)\s*\|\s*$', b, re.M))
        rows.pop('항목', None)
        if rows:
            out.append((head, rows))
    return out


def main():
    if not SPEC.exists():
        print(f'[BLOCK] 사양 파일 없음: {SPEC}'); return 1
    metrics = parse_metrics(SPEC.read_text(encoding='utf-8'))
    issues = []
    for name, rows in metrics:
        for key in REQUIRED:
            if key not in rows or not rows[key].strip() or rows[key].strip() in ('—', '-'):
                issues.append({'metric': name, 'missing': key})
        agg = rows.get('집계 조건', '')
        is_period = any(m in agg for m in PERIOD_MARK)
        if is_period and not any(k in agg for k in TIME_KEYS):
            issues.append({'metric': name, 'missing': '집계 조건의 시간 축',
                           'reason': '기간 단위로 집계하는데 어느 타임스탬프로 기간을 나누는지 없다',
                           'found': agg[:70]})
    res = {'gate': 'spec_completeness', 'spec': str(SPEC.relative_to(ROOT)),
           'metrics_checked': len(metrics), 'issues': issues,
           'result': 'BLOCK' if issues else 'PASS'}
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if issues:
        print(f'\n[BLOCK] 지표 {len(metrics)}개 중 {len(issues)}건의 공백. '
              f'사람이 사양을 채우기 전에는 생성을 시작하지 않는다.', file=sys.stderr)
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())
