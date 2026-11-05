# -*- coding: utf-8 -*-
"""metric_identity — 분해 항등식

K1-a(판매자당 구매자 수) x K1-b(구매자당 주문 수) = 판매자당 주문 수 가 성립하는가.
어긋나면 분모 기준이 틀린 것이고, 그 위의 모든 분석이 무효다.

주의: NSM 은 (주문, 판매자) 쌍이므로 주문 수와 다르다. 항등식은 주문 기준에서만
성립하며, 쌍/주문 비율만큼 차이가 난다. 그 차이도 함께 보고한다.
"""
import sys, json, pathlib
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]
MART = ROOT / 'outputs' / 'mart_monthly.csv'
TOL = 1e-9

def main():
    if not MART.exists():
        print(json.dumps({'gate': 'metric_identity', 'result': 'SKIP',
                          'note': f'{MART} 없음'}, ensure_ascii=False)); return 0
    m = pd.read_csv(MART)
    need = ['판매자당_구매자', '구매자당_주문', '주문수', '활성판매자']
    miss = [c for c in need if c not in m.columns]
    if miss:
        print(json.dumps({'gate': 'metric_identity', 'result': 'SKIP',
                          'note': f'컬럼 없음 {miss}'}, ensure_ascii=False)); return 0
    lhs = m['판매자당_구매자'] * m['구매자당_주문']
    rhs = m['주문수'] / m['활성판매자']
    err = (lhs - rhs).abs().max()
    pair_ratio = (m['판매건수'] / m['주문수']).mean() if '판매건수' in m else None
    res = {'gate': 'metric_identity', 'months': len(m),
           '주문기준_최대오차': float(err),
           '평균_쌍_대_주문': None if pair_ratio is None else round(float(pair_ratio), 4),
           'result': 'PASS' if err < TOL else 'BLOCK'}
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if err < TOL else 1

if __name__ == '__main__':
    sys.exit(main())
