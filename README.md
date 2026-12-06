# Broca's Aphasia Utterance Restoration with T5 Fine-tuning

**LLM 파인튜닝을 통한 브로카 실어증 발화 복원: 범용 LLM과의 비교 연구**

2026 한국언어학회 학술대회 포스터 발표 · 포스터: [`docs/poster.pdf`](docs/poster.pdf)

## 개요

브로카 실어증 환자의 전보체(telegraphic) 발화를 문법적으로 완전한 문장으로 복원하는 과제를 다룬다. AphasiaBank의 신데렐라 이야기 과제 발화를 대상으로 복원 정답(ground truth)을 직접 구축하고, T5-base 파인튜닝 모델과 범용 LLM(Gemma2 2B)을 비교했다.

- **RQ1.** 중증도 조건화(severity conditioning)는 복원 성능을 높이는가?
- **RQ2.** 도메인 특화 파인튜닝과 범용 LLM의 성능 차이는 어떠한가?

## 데이터

| 항목 | 내용 |
|---|---|
| 출처 | AphasiaBank (브로카 실어증 진단, WAB AQ 존재, 신데렐라 과제 포함 조건, 참여자별 첫 세션) |
| 규모 | 참여자 84명, 코퍼스 14개, 전체 발화 2,580개, 학습 사용 2,303개 (불확실·빈 발화 277개 제외) |
| 중증도 (WAB AQ) | SEVERE 0–40: 18명 (21.4%) / MODERATE 41–60: 36명 (42.9%) / MILD 61–100: 30명 (35.7%) |
| 분할 | 참여자 단위 stratified split. Train 1,704 / Val 335 / Test 264 |
| 정답 구축 | Label Studio에서 언어학 전문가 1인이 수동 복원 |

복원 원칙은 네 가지다: ① 내용 중심 복원(있는 내용만 복원, 없는 의미 추가 금지), ② 재주저(`[//]`) 처리(이전 발화 폐기, 이후 기준 복원), ③ 표기 통일(문장 첫 글자 대문자, 마침표 필수), ④ 확신도 3단계(확실 / 보통 / 불확실·빈 발화는 학습 제외).

> **데이터는 이 저장소에 포함되어 있지 않다.** AphasiaBank 이용 조건상 코퍼스 원본과 파생 데이터(`.cha`, 정답·분할 JSON, 예측 결과)를 재배포하지 않는다. 재현하려면 AphasiaBank에서 직접 데이터를 받아야 한다.

## 실험 설정

| 시스템 | 모델 | 입력 |
|---|---|---|
| S1 | T5-base 파인튜닝 (조건화 없음) | `restore: {pwa_clean}` |
| S2 | T5-base 파인튜닝 (중증도 조건) | `restore: [SEVERITY] {pwa_clean}` |
| S3 | Gemma2 2B zero-shot (Ollama) | 시스템 프롬프트 + 발화 |
| S4 | Gemma2 2B few-shot (Ollama) | 동일 중증도 train 발화 3개 + 발화 |

- T5-base(`google-t5/t5-base`, 약 250M 파라미터) 학습: AdamW (lr 1e-4), early stopping (patience 3), best checkpoint 저장, 추론은 beam search (num_beams=4)
- 평가 지표: ChrF (문자 n-gram 일치), ROUGE-L (어순·구조 유사), BERTScore (의미 유사)

## 결과 (Test set, n=264)

| 시스템 | ChrF | ROUGE-L | BERTScore |
|---|---|---|---|
| S1 T5 (조건화 없음) | 51.13 | 69.06 | 94.43 |
| S2 T5 (중증도 조건) | **51.84** | **69.39** | 94.35 |
| S3 Gemma2 2B zero-shot | 39.95 | 59.54 | 92.43 |
| S4 Gemma2 2B few-shot | 40.20 | 60.93 | 93.02 |

![system comparison](chart_results.png)

- **RQ2.** 파인튜닝한 T5(S2)가 Gemma2 few-shot(S4)보다 ChrF +11.6, ROUGE-L +8.5, BERTScore +1.3 높았다. 소규모 도메인 특화 파인튜닝이 대규모 범용 LLM의 few-shot보다 이 과제에 더 적합했다.
- **RQ1.** S2가 S1보다 ChrF +0.71, ROUGE-L +0.33 높았지만 BERTScore는 0.08 낮았다. 차이가 작아 소폭 개선 또는 동등 수준으로 해석하는 것이 적절하며, 신뢰구간이나 유의성 검정은 수행하지 않았다.
- 중증도별 점수는 `evaluation_results.json`에 있으나, Test의 SEVERE 발화는 6개뿐이라 참고용으로만 볼 수 있다.

> 포스터에서는 Gemma few-shot 시스템이 방법·표에서 S3로, 그래프·본문에서 S4로 표기되어 있다. 이 저장소의 코드와 결과 파일은 S3 = zero-shot, S4 = few-shot 기준이다.

## 저장소 구성

**데이터 준비**

| 파일 | 역할 |
|---|---|
| `parse_cha.py` | AphasiaBank `.cha` 파서와 참가자 필터링 (`@ID`에서 진단·WAB AQ 추출) |
| `filter_participants.py` | demographics 기준 참가자 필터링 |
| `scan_corpus.py`, `scan_control.py` | PWA·Control 코퍼스 스캔 (신데렐라 과제 보유 파일 선별) |
| `refine_pwa.py`, `refine_control.py` | 참여자당 신데렐라 발화가 가장 많은 세션만 유지 |
| `annotation.py` | Label Studio 임포트용 JSON 생성 (발화 추출, CHAT 코드 정제) |
| `build_dataset.py` | PWA–Control 쌍 기반 T5 학습용 JSONL 생성 |
| `split_dataset.py` | 참여자 단위 stratified 분할 |
| `dataset_stats.py`, `check_severity.py` | 중증도·코퍼스별 통계 |

**모델링**

| 파일 | 역할 |
|---|---|
| `finetune_t5_colab.ipynb` | T5-base 파인튜닝 Colab 노트북 (PWA–Control 쌍 입력 기반) |
| `gemma_inference.py` | Gemma2 2B zero-shot / few-shot 추론 (Ollama) |
| `generate_llm.py` | Groq API로 복원 초안을 자동 생성하는 스크립트 |

**평가·시각화**

| 파일 | 역할 |
|---|---|
| `evaluate.py` | ChrF / ROUGE-L / BERTScore 평가, `evaluation_results.json` 출력 |
| `plot_results.py` | 시스템 비교 그래프 (`chart_results.png`) |
| `chart.py`, `plot_severity_dist.py` | 참여자 언어 패턴·중증도 분포 시각화 (`charts/`, `severity_dist.png`) |

## 한계와 향후 과제

- 발화 단위 복원이라 대화 맥락을 반영하지 못한다.
- 신데렐라 과제 데이터 한정이며, 정답은 주석자 1인이 구축했다.
- 점수는 단일 평가 결과이고, SEVERE 구간은 Test 표본이 작다.
- 향후 다양한 과제·유형으로 일반화를 검증하고, 환자 개인의 발화 패턴을 반영하는 적응형·개인화 모델을 탐색할 계획이다.

## 참고문헌

- van Vaals, L., et al. (2023). Restoring Broca's Aphasia Utterances Using T5. EACL.
- MacWhinney, B. (2000). The CHILDES Project. Lawrence Erlbaum Associates.
- Popović, M. (2015). chrF: character n-gram F-score for automatic MT evaluation. WMT.
- Zhang, T., et al. (2020). BERTScore: Evaluating Text Generation with BERT. ICLR.
- Lin, C.-Y. (2004). ROUGE: A Package for Automatic Evaluation of Summaries. ACL Workshop.
