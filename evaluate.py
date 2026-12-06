"""
복원 성능 평가 스크립트 — ChrF / ROUGE-L / BERTScore
입력: predictions_S1.json, predictions_S2.json (또는 S3, S4)
출력: 콘솔 표 + evaluation_results.json

사용법:
    pip install sacrebleu rouge-score bert-score

    # 단일 파일
    python evaluate.py --input output/S2/predictions_S2.json

    # 여러 파일 한번에 비교
    python evaluate.py --input output/S1/predictions_S1.json output/S2/predictions_S2.json
"""

import json
import argparse
from sacrebleu.metrics import CHRF
from rouge_score import rouge_scorer
from bert_score import score as bert_score


def load_predictions(path: str):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def compute_metrics(data: list) -> dict:
    predictions = [d['prediction'] for d in data]
    references  = [d['reference']  for d in data]

    # ── ChrF ──────────────────────────────────────────────────────
    chrf = CHRF()
    chrf_score = chrf.corpus_score(predictions, [references]).score

    # ── ROUGE-L ───────────────────────────────────────────────────
    scorer = rouge_scorer.RougeScorer(['rougeL'], use_stemmer=True)
    rouge_scores = [scorer.score(ref, pred)['rougeL'].fmeasure
                    for pred, ref in zip(predictions, references)]
    rouge_l = sum(rouge_scores) / len(rouge_scores) * 100

    # ── BERTScore ─────────────────────────────────────────────────
    P, R, F = bert_score(predictions, references, lang='en', verbose=False)
    bertscore_f = F.mean().item() * 100

    return {
        'chrf':      round(chrf_score,   2),
        'rouge_l':   round(rouge_l,      2),
        'bertscore': round(bertscore_f,  2),
        'n':         len(data),
    }


def compute_by_severity(data: list) -> dict:
    from collections import defaultdict
    groups = defaultdict(list)
    for d in data:
        groups[d.get('severity', 'UNKNOWN')].append(d)
    return {sev: compute_metrics(items) for sev, items in groups.items()}


def print_table(results: list):
    """results: [{'system': 'S1', 'metrics': {...}}, ...]"""
    print(f"\n{'System':<8} {'ChrF':>8} {'ROUGE-L':>9} {'BERTScore':>11} {'N':>6}")
    print('─' * 48)
    for r in results:
        m = r['metrics']
        print(f"{r['system']:<8} {m['chrf']:>8.2f} {m['rouge_l']:>9.2f} {m['bertscore']:>11.2f} {m['n']:>6}")


def print_severity_table(system: str, by_sev: dict):
    print(f"\n[{system}] 중증도별 성능")
    print(f"  {'Severity':<12} {'ChrF':>8} {'ROUGE-L':>9} {'BERTScore':>11} {'N':>6}")
    print('  ' + '─' * 44)
    for sev in ['SEVERE', 'MODERATE', 'MILD']:
        if sev not in by_sev:
            continue
        m = by_sev[sev]
        print(f"  {sev:<12} {m['chrf']:>8.2f} {m['rouge_l']:>9.2f} {m['bertscore']:>11.2f} {m['n']:>6}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--input', nargs='+', required=True,
                   help='predictions JSON 파일 (여러 개 가능)')
    p.add_argument('--output', default='evaluation_results.json')
    p.add_argument('--severity', action='store_true',
                   help='중증도별 세부 결과 출력')
    args = p.parse_args()

    all_results = []

    for path in args.input:
        data   = load_predictions(path)
        system = data[0].get('system', path)
        print(f'\n평가 중: {system} ({len(data)}개) ...')

        metrics = compute_metrics(data)
        all_results.append({'system': system, 'metrics': metrics, 'path': path})

        if args.severity:
            by_sev = compute_by_severity(data)
            print_severity_table(system, by_sev)
            all_results[-1]['by_severity'] = by_sev

    # 전체 비교 표
    print_table(all_results)

    # 저장
    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    print(f'\n결과 저장: {args.output}')


if __name__ == '__main__':
    main()