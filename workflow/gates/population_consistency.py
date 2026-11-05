# -*- coding: utf-8 -*-
"""population_consistency — 모집단 일관성

비율 지표의 분자와 분모가 같은 필터에서 나왔는지 declarations.yaml 로 대조한다.
다르면 BLOCK. 단, exception 에 사유가 적혀 있으면 WARN 으로 낮춘다.
선언이 없는 비율은 BLOCK — 적지 않고 쓰는 것을 막는다.

역산한 사고: 2026-11-04. 저평점 표본 600건은 배송 미완료 주문을 포함한 틀에서
뽑았는데, 그 비율을 배송 완료 기준 모집단에 곱해 유형별 건수를 추정했다.
배송지연 유형이 실측보다 13% 높게 나왔다.
"""
import sys, json, pathlib, yaml

HERE = pathlib.Path(__file__).resolve().parent
DECL = HERE.parent / 'declarations.yaml'
KEYS = ('status', 'window', 'extra', 'unit')

def norm(d):
    return {k: str(d.get(k, '')).strip() for k in KEYS}

def main():
    if not DECL.exists():
        print(f'[BLOCK] 선언 파일 없음: {DECL}', file=sys.stderr); return 1
    decl = yaml.safe_load(DECL.read_text(encoding='utf-8'))
    out = []
    for r in decl.get('ratios', []):
        n, d = norm(r.get('numerator', {})), norm(r.get('denominator', {}))
        diff = {k: (n[k], d[k]) for k in KEYS
                if n[k] and d[k] and n[k] != d[k] and k != 'extra'}
        # extra 는 분자가 더 좁은 것이 정상. 분모에만 조건이 붙으면 문제다
        denom_only = bool(d['extra']) and d['extra'] != n['extra']
        if not diff and not denom_only:
            res = 'PASS'; why = '분자·분모 필터 일치'
        elif r.get('exception'):
            res = 'WARN'; why = f"예외 선언됨 — {r['exception']}"
        else:
            res = 'BLOCK'
            why = (f'분모에만 조건 {d["extra"]!r}' if denom_only
                   else f'필터 불일치 {diff}')
        out.append({'id': r['id'], 'result': res, 'why': why})
    worst = 'BLOCK' if any(o['result'] == 'BLOCK' for o in out) else (
            'WARN' if any(o['result'] == 'WARN' for o in out) else 'PASS')
    print(json.dumps({'gate': 'population_consistency',
                      'checked': len(out), 'items': out, 'result': worst},
                     ensure_ascii=False, indent=2))
    return 1 if worst == 'BLOCK' else 0

if __name__ == '__main__':
    sys.exit(main())
