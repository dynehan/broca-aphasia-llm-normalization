"""
annotation_tasks.json에서 데이터셋 통계 추출
- 중증도별 참여자 수 / 발화 수
- 코퍼스별 참여자 수 / 발화 수
- 전체 요약

사용법: python dataset_stats.py annotation_tasks.json
"""

import json
import sys
from collections import defaultdict


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else 'annotation_tasks.json'

    with open(path, encoding='utf-8') as f:
        tasks = json.load(f)

    print(f"총 task 수: {len(tasks)}\n")

    # 집계
    severity_participants = defaultdict(set)
    severity_utts        = defaultdict(int)
    corpus_participants  = defaultdict(set)
    corpus_utts          = defaultdict(int)
    participant_utts     = defaultdict(int)

    for t in tasks:
        m = t['data']['_meta']
        pid      = m['participant']
        corpus   = m['corpus'] or '(unknown)'
        severity = m['severity']

        severity_participants[severity].add(pid)
        severity_utts[severity]       += 1
        corpus_participants[corpus].add(pid)
        corpus_utts[corpus]           += 1
        participant_utts[pid]         += 1

    total_participants = len(participant_utts)
    total_utts         = len(tasks)

    # ── 중증도별 ────────────────────────────────────────────
    print("=" * 55)
    print("  중증도별 요약")
    print("=" * 55)
    print(f"  {'범주':<12} {'참여자':>5}  {'발화 수':>7}  {'평균 발화':>8}")
    print(f"  {'-'*45}")

    for sev in ['SEVERE', 'MODERATE', 'MILD', 'UNKNOWN']:
        p = len(severity_participants[sev])
        u = severity_utts[sev]
        if p == 0:
            continue
        avg = u / p
        print(f"  {sev:<12} {p:>5}명  {u:>7}개  {avg:>7.1f}개/명")

    print(f"  {'합계':<12} {total_participants:>5}명  {total_utts:>7}개  "
          f"{total_utts/total_participants:.1f}개/명")

    # ── 코퍼스별 ────────────────────────────────────────────
    print(f"\n{'=' * 55}")
    print("  코퍼스별 요약")
    print("=" * 55)
    print(f"  {'코퍼스':<20} {'참여자':>5}  {'발화 수':>7}")
    print(f"  {'-'*38}")

    for corpus in sorted(corpus_utts, key=lambda x: -corpus_utts[x]):
        p = len(corpus_participants[corpus])
        u = corpus_utts[corpus]
        print(f"  {corpus:<20} {p:>5}명  {u:>7}개")

    print(f"  {'합계':<20} {total_participants:>5}명  {total_utts:>7}개")

    # ── 발화 수 분포 ─────────────────────────────────────────
    utts_list = sorted(participant_utts.values())
    mn  = min(utts_list)
    mx  = max(utts_list)
    med = utts_list[len(utts_list)//2]
    avg = sum(utts_list) / len(utts_list)

    print(f"\n{'=' * 55}")
    print("  참여자당 발화 수 분포")
    print("=" * 55)
    print(f"  최소: {mn}개  /  최대: {mx}개  /  중앙값: {med}개  /  평균: {avg:.1f}개")
    print(f"{'=' * 55}\n")


if __name__ == '__main__':
    main()