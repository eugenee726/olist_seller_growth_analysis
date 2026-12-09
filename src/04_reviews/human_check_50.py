"""리뷰 분류 사람 대조 — LLM 라벨 50건을 사람이 블라인드로 다시 분류해 비교한다.

실행: python src/04_reviews/human_check_50.py
입력: outputs/verification/human_check_50_labeling.xlsx  사람 라벨 (LLM 라벨을 보지 않고 작성)
      outputs/verification/human_check_50_llm.csv        LLM 라벨
출력: 일치율, Cohen's kappa, 혼동표, 불일치 목록
      outputs/verification/human_check_50_result.csv
"""
from pathlib import Path
import pandas as pd

DIR = Path(__file__).resolve().parents[2] / 'outputs' / 'verification'
llm = pd.read_csv(DIR / 'human_check_50_llm.csv', encoding='utf-8-sig')
human = pd.read_excel(DIR / 'human_check_50_labeling.xlsx', sheet_name='라벨링')

m = llm.merge(human[['no', '내_라벨', '메모']], on='no').rename(columns={'내_라벨': '사람_분류'})
blank = m['사람_분류'].isna()
if blank.any():
    raise SystemExit(f'사람 라벨이 빈 행 {blank.sum()}건: {m.loc[blank, "no"].tolist()}')

m['일치'] = m['LLM_분류'] == m['사람_분류']
n = len(m)
po = m['일치'].mean()
cats = sorted(set(m['LLM_분류']) | set(m['사람_분류']))
pe = sum((m['LLM_분류'] == c).mean() * (m['사람_분류'] == c).mean() for c in cats)
kappa = (po - pe) / (1 - pe)

print(f'n = {n}')
print(f'일치율 = {po:.1%} ({m["일치"].sum()}/{n})')
print(f"Cohen's kappa = {kappa:.3f}")
print('\n혼동표 (행 = LLM, 열 = 사람)')
print(pd.crosstab(m['LLM_분류'], m['사람_분류'], margins=True))
print('\n불일치')
print(m.loc[~m['일치'], ['no', 'LLM_분류', '사람_분류', '메모']].to_string(index=False))

m.to_csv(DIR / 'human_check_50_result.csv', index=False, encoding='utf-8-sig')
