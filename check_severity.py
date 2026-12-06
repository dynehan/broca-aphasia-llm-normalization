"""
PWA 중증도 분포 확인 스크립트
- possible_pwa.tsv에서 AQ 추출
- 참여자당 첫 번째 세션만 사용 (Cinderella 있는 파일)
- 중증도 범주별 분포 출력

사용법: python check_severity_dist.py possible_pwa.tsv
"""

import re
import sys
from collections import defaultdict


# 중증도 범주 정의
SEVERITY_BINS = [
    ("SEVERE",   0,  40),
    ("MODERATE", 41, 60),
    ("MILD",     61, 100),
]


def get_severity(aq):
    for label, lo, hi in SEVERITY_BINS:
        if lo <= aq <= hi:
            return label
    return "UNKNOWN"


def extract_participant_id(filename):
    """세션 접미사 제거해 참여자 ID 추출"""
    pid = re.sub(r'[-_]\d+$', '', filename)   # -1, -2 등
    pid = re.sub(r'[a-zA-Z]$', '', pid)        # a, b, c 등
    return pid


def has_cinderella(tasks_str):
    tasks = [t.strip() for t in tasks_str.split(',')]
    return any(
        'cinderella' in t.lower()
        and 'intro' not in t.lower()
        for t in tasks
    )


def parse_pwa_tsv(filepath):
    """
    TSV 파싱 → list of (corpus, filename, aq, tasks_str)
    """
    entries = []
    current_corpus = None

    with open(filepath, encoding='utf-8') as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue

            # 과제 라인
            if stripped.startswith('→'):
                if entries:
                    c, fn, aq, _ = entries[-1]
                    tasks = stripped.replace('→', '').strip()
                    entries[-1] = (c, fn, aq, tasks)
                continue

            # 파일+AQ 라인
            m = re.match(r'(.+?)\s+\[AQ:\s*([\d.]+)\]', stripped)
            if m:
                fname = m.group(1).strip()
                aq = float(m.group(2))
                entries.append((current_corpus, fname, aq, ''))
                continue

            # 코퍼스 헤더
            current_corpus = stripped

    return entries


def select_one_per_participant(entries):
    """
    Cinderella 있는 파일 중 참여자당 첫 번째 세션 선택.
    (파일명 알파벳/숫자 오름차순 기준)
    """
    # Cinderella 있는 것만 필터
    filtered = [e for e in entries if has_cinderella(e[3])]

    # 참여자별 그룹화
    groups = defaultdict(list)
    for entry in filtered:
        corpus, fname, aq, tasks = entry
        pid = extract_participant_id(fname)
        groups[(corpus, pid)].append(entry)

    selected = []
    for (corpus, pid), group in groups.items():
        # 파일명 오름차순 첫 번째
        best = sorted(group, key=lambda x: x[1])[0]
        selected.append(best)

    return selected


def print_distribution(selected):
    # 범주별 분류
    by_severity = defaultdict(list)
    for corpus, fname, aq, tasks in selected:
        label = get_severity(aq)
        by_severity[label].append((corpus, fname, aq))

    total = len(selected)
    print(f"\n{'='*55}")
    print(f"  PWA 참여자 수 (정제 후): {total}명")
    print(f"{'='*55}")

    for label, lo, hi in SEVERITY_BINS:
        group = by_severity.get(label, [])
        count = len(group)
        pct = count / total * 100 if total else 0
        bar = '█' * count
        print(f"\n  [{label}]  AQ {lo}~{hi}  ({count}명, {pct:.1f}%)")
        print(f"  {bar}")
        for corpus, fname, aq in sorted(group, key=lambda x: x[2]):
            print(f"    {fname:25s}  AQ {aq:.1f}  ({corpus})")

    print(f"\n{'='*55}")

    # 요약 테이블
    print("\n  범주별 요약:")
    print(f"  {'범주':<12} {'AQ 범위':<10} {'인원':>5} {'비율':>7}")
    print(f"  {'-'*38}")
    for label, lo, hi in SEVERITY_BINS:
        count = len(by_severity.get(label, []))
        pct = count / total * 100 if total else 0
        print(f"  {label:<12} {lo}~{hi:<7}  {count:>5}  {pct:>6.1f}%")
    print(f"  {'합계':<12} {'':10} {total:>5}")
    print(f"{'='*55}\n")

    # 경고
    for label, lo, hi in SEVERITY_BINS:
        count = len(by_severity.get(label, []))
        if count < 3:
            print(f"  ⚠️  [{label}] 참여자 {count}명 — train/val/test 분할 시 주의 필요")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("사용법: python check_severity_dist.py possible_pwa.tsv")
        sys.exit(1)

    entries = parse_pwa_tsv(sys.argv[1])
    selected = select_one_per_participant(entries)
    print_distribution(selected)