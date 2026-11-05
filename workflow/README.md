# 에이전트 워크플로

분석 과정에서 **사양이 문서로 고정된 구간만** 자동화한 장치다.

## 이것은 에이전트가 아니라 워크플로다

Anthropic 은 agentic system 을 둘로 나눈다. 워크플로는 "LLM 과 도구가 **미리 정해진
코드 경로**를 통해 조율되는" 것이고, 에이전트는 "LLM 이 **스스로 자기 과정과 도구
사용을 지시하는**" 것이다. 가르는 기준은 누가 경로를 정하는가다.

여기서는 `workflow.yaml` 이 S0→S5 순서를 고정한다. LLM 이 "이번엔 감사를 건너뛸까"를
정하지 않는다. 따라서 **워크플로**이고, 패턴으로는 **evaluator-optimizer**
(생성·검정·분해를 하는 쪽과 평가해 반송하는 쪽이 갈리는 루프)에 해당한다.

## 왜 범위를 좁혔나

처음에는 가설 수립부터 제언까지 전 과정을 맡기려 했다. 그런데 도메인 이해가 쌓이면서
**분석 흐름 자체가 계속 바뀌었다.** 집계 기준이 바뀌고, 모집단 정의가 바뀌고,
저평점 범위가 바뀌었다. 바뀌는 흐름을 자동화하면 틀린 절차를 빠르게 반복할 뿐이다.

그래서 **사양이 문서로 고정된 구간**으로만 범위를 좁혔다. 지표 정의서에 계산식과
분모와 제외 조건이 적혀 있으면, 그것을 코드로 옮기고 검정하고 대조하는 일은 자동화해도
안전하다. 검증 수단(원본 재계산)도 있다. 판단이 필요한 구간은 사람이 한다.

## 흐름

```
사람   문제 정의 · 지표 정의 · 가설 수립 · 사전 판정 기준
         ↓  사양: knowledge 3종 + config/analysis.yaml
S0     사양 점검       [gate]      빈 칸 있으면 BLOCK → 사람
         ↓
S1     구축            builder     자체 수정 3회 한도
         ↓
S2     가설 검정       tester      사전 기준 승인 후에만 실행
         ↓
S3     심층 분해       analyst     검정이 가리킨 지점만
         ↓
S4     감사            auditor     LLM 독립 재산출
       └ 자동 점검     [gate]      게이트 6종이 같은 단계에서 돌아간다
         ↓  불일치 → S1(코드) / S2(검정) / S3(분해) 반송
S5     판정·결론       사람        자동 통과 없음
```

## 역할 4종

| 에이전트 | 하는 일 | 경계 |
|---|---|---|
| `builder` | 사양을 읽어 EDA 쿼리·마트·분석 코드·실험 설계서를 만들고 실행한다 | 사양에 없는 값을 스스로 정하지 않는다 · 사양을 고치지 않는다 · 자기 결과를 스스로 승인하지 않는다 |
| `tester` | 사전 등록된 가설을 검정한다 | 가설을 채택하지 않는다 · 판정 라벨을 쓰지 않고 조건 충족 여부만 보고한다 |
| `analyst` | 검정이 가리킨 지점을 집단·요인으로 분해한다 | 결론과 제언을 쓰지 않는다 · 분해 결과를 원인으로 쓰지 않는다 |
| `auditor` | 산출물을 원본에서 독립 재산출해 대조한다 | **생성 코드와 분석 코드를 읽지 않는다** · 마트를 쓰지 않는다 · 고치지 않고 반송한다 |

## 스킬 16종

`skills/` 에 각 스킬의 `SKILL.md` 가 있다. 절차와 QA 체크리스트가 문서로 고정되어 있다.

| 에이전트 | 스킬 |
|---|---|
| `builder` | `data_mart_build` `data_integrity_check` `data_mart_validation` `experiment_design` |
| `tester` | `hypothesis_test` `distribution_test` `sensitivity_sweep` `equivalence_test` |
| `analyst` | `decomposition` `segment_comparison` `rfm_segmentation` `text_classification` `external_event_check` |
| `auditor` | `independent_recalculation` `inference_review` `consistency_review` |

`text_classification` 만 LLM 이 데이터를 직접 읽고 판단한다. 나머지 15종은 LLM 이 코드를
쓰고 실행할 뿐이고 계산은 결정적이다. 그래서 이 스킬의 산출물만 `auditor` 가 외부
정합성과 일치도로 따로 대조한다.

사람이 쓰는 스킬은 `analysis_planning` `report_writing` `visualization`
`dashboard_building` `dashboard_analysis` 다.

## 게이트 7종은 실제로 났던 오류에서 역산했다

LLM 이 아니라 규칙으로 돌아간다. 같은 입력에 항상 같은 판정이 나온다.

| 게이트 | 차단하는 것 | 역산한 오류 |
|---|---|---|
| `spec_completeness` | 정의서에 집계 기준·분모·제외 조건이 빈 지표 | N1 의 시간 축이 비어 있어 사람이 임의로 메웠다. NSM 하락폭이 −2.4% 로 과소 보고됨(실제 −8.0%) |
| `metric_identity` | K1-a × K1-b ≠ 판매자당 주문 수 | 이탈률 분모는 전체 상태, 활성 판매자 수는 배송 완료 기준 |
| `population_consistency` | 비율의 분자와 분모가 다른 필터에서 나옴 | 배송 미완료를 포함한 표본의 비율을 배송 완료 모집단에 곱했다. 배송지연 유형이 13% 과대 추정 |
| `period_normalization` | 길이가 다른 기간을 합계로 비교 | 19일치 8월을 30일치 달과 비교해 "+4.2%" 로 보고. 같은 창으로는 +27.6% |
| `verdict_evidence_limit` | 증거 점수가 허용하지 않는 판정 라벨 | H1 을 "기각"으로 적었다(증거 15/60, 신뢰구간이 귀무값 포함) |
| `premise_fingerprint` | 산출물이 어떤 전제로 만들어졌는지 알 수 없는 상태 | Tableau 가 열 42개짜리 구 스키마 마트를 잡았다 |
| `premise_staleness` | 분석 종료 후 전제가 결과와 어긋남 | 가설·구간 정의가 낡아 코드와 다른 말을 했다(8항목 정정) |

사람이 묻지 않아도 걸리게 하는 것이 목적이다. 일곱 다 사람이 질문해서 발견된 오류들이다.

앞의 네 개는 `gates/` 에 스크립트로 있다. 뒤의 세 개는 1차 체계의 판정 런타임에서
돌았고 그 기록이 `../outputs/verification/gate_report_2026-10-11.md` 에 있다.

## 회귀 테스트

```bash
python3 workflow/tests/run_tests.py
```

`tests/declarations_bad.yaml` 에 과거 오류를 그대로 적어 두었다. 게이트가 이것을
차단하지 못하면 게이트가 고장난 것이다.

```
[OK  ] 모집단 일관성: 과거 오류를 차단함
[OK  ] 기간 정규화: 과거 오류를 차단함
[OK  ] 모집단 일관성: 현행 선언 통과
[OK  ] 기간 정규화: 현행 선언 통과
[OK  ] 분해 항등식: 현행 선언 통과
```

## 워크플로가 손대지 않는 것

문제 정의, 지표 정의와 집계 기준, 모집단 경계, 가설 채택과 사전 판정 기준, 판정 라벨,
결론과 제언, 대시보드 설계와 보고서 작성. 대조할 외부 정답이 없는 것들이다.

## 현재 상태

사양 점검 게이트는 처음 돌렸을 때 **월 단위 지표 4개의 시간 축이 비어 있다**고
BLOCK 했다 — N1, A5, G5-m, E4. 사람이 네 칸을 채운 뒤 지표 33개 전부 PASS 다.
게이트가 막는 동안에는 구축 단계를 시작하지 않았다.

```bash
python3 workflow/gates/spec_completeness.py
```
