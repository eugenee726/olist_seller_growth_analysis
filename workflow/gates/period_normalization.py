# -*- coding: utf-8 -*-
"""period_normalization — 기간 정규화

비교 대상의 기간 길이가 다른데 basis 가 '합계'면 BLOCK.
길이가 다르면 월평균·일평균 환산만 허용한다.

역산한 사고: 2026-11-04. 19일치 2018-08 을 30일치 달들과 비교해
"6월 저점 대비 +4.2%" 로 보고했다. 같은 19일 창으로 보면 판매자당 +27.6% 였다.
"""
import sys, json, pathlib, yaml

HERE = pathlib.Path(__file__).resolve().parent
DECL = HERE.parent / 'declarations.yaml'
OK_BASIS = ('월평균', '일평균', '일별', '정규화')

def main():
    if not DECL.exists():
        print(f'[BLOCK] 선언 파일 없음: {DECL}', file=sys.stderr); return 1
    decl = yaml.safe_load(DECL.read_text(encoding='utf-8'))
    out = []
    for c in decl.get('comparisons', []):
        da, db = c['a'].get('days'), c['b'].get('days')
        basis = str(c.get('basis', ''))
        same = (da == db)
        if same:
            res, why = 'PASS', f'기간 길이 동일 ({da}일)'
        elif any(k in basis for k in OK_BASIS):
            res, why = 'PASS', f'길이 다름 ({da} vs {db}일) — {basis} 환산'
        else:
            res, why = 'BLOCK', (f'길이 다름 ({da} vs {db}일)인데 basis={basis!r}. '
                                 f'합계 비교 금지')
        out.append({'id': c['id'], 'result': res, 'why': why})
    worst = 'BLOCK' if any(o['result'] == 'BLOCK' for o in out) else 'PASS'
    print(json.dumps({'gate': 'period_normalization',
                      'checked': len(out), 'items': out, 'result': worst},
                     ensure_ascii=False, indent=2))
    return 1 if worst == 'BLOCK' else 0

if __name__ == '__main__':
    sys.exit(main())
