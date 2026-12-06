"""
Control TSV 정제 스크립트
- 같은 참여자의 여러 세션 중 Cinderella 발화 수가 가장 많은 세션만 유지
- 참여자 ID 추출: 파일명 끝의 숫자(-1, -2, a, b 등) 제거

사용법: python refine_control.py possible_control.tsv
출력:   refined_control.tsv
"""

import re
import sys
from collections import defaultdict


def extract_participant_id(filename):
    """
    파일명에서 세션 접미사를 제거해 참여자 ID 추출.
    예) MSUC01a → MSUC01
        330-1   → 330
        Baycrest10306a → Baycrest10306
    """
    # 끝에 붙는 -숫자 또는 알파벳 하나 제거
    pid = re.sub(r'[-_]?\d+$', '', filename)   # -1, -2 등 제거
    pid = re.sub(r'[a-zA-Z]$', '', pid)         # 끝 알파벳(a/b/c) 제거
    return pid


def parse_tsv(filepath):
    """
    TSV 파일 파싱.
    반환: list of (corpus, filename, utt_count, tasks_str)
    """
    entries = []
    current_corpus = None

    with open(filepath, encoding="utf-8") as f:
        for line in f:
            raw = line.rstrip('\n')
            stripped = raw.strip()

            if not stripped:
                continue

            # 과제 라인
            if stripped.startswith('→'):
                if entries:
                    corpus, fname, utt, _ = entries[-1]
                    entries[-1] = (corpus, fname, utt, stripped)
                continue

            # 발화 수 있는 파일 라인
            m = re.match(r'(.+?)\s+\[Cinderella 발화 수:\s*(\d+)\]', stripped)
            if m:
                fname = m.group(1).strip()
                utt_count = int(m.group(2))
                entries.append((current_corpus, fname, utt_count, ''))
                continue

            # 코퍼스 헤더 (발화 수 없는 줄)
            current_corpus = stripped

    return entries


def refine(entries):
    """
    참여자당 발화 수 가장 많은 세션만 유지.
    동수면 알파벳/숫자 순서상 첫 번째(a 또는 -1) 선택.
    """
    # 코퍼스별, 참여자별 그룹화
    groups = defaultdict(list)  # (corpus, participant_id) → list of entries
    for entry in entries:
        corpus, fname, utt, tasks = entry
        pid = extract_participant_id(fname)
        groups[(corpus, pid)].append(entry)

    refined = []
    for (corpus, pid), group in groups.items():
        # 발화 수 내림차순, 파일명 오름차순으로 정렬 → 첫 번째 선택
        best = sorted(group, key=lambda x: (-x[2], x[1]))[0]
        refined.append(best)

    # 코퍼스 순서 유지
    corpus_order = []
    seen = set()
    for e in entries:
        if e[0] not in seen:
            corpus_order.append(e[0])
            seen.add(e[0])

    refined.sort(key=lambda x: (corpus_order.index(x[0]), x[1]))
    return refined


def write_tsv(entries, out_path):
    current_corpus = None
    corpus_counts = defaultdict(int)

    lines = []
    for corpus, fname, utt, tasks in entries:
        if corpus != current_corpus:
            if current_corpus is not None:
                lines.append('')
            lines.append(corpus)
            current_corpus = corpus
        lines.append(f'  {fname}  [Cinderella 발화 수: {utt}]')
        if tasks:
            lines.append(f'    {tasks}')
        corpus_counts[corpus] += 1

    lines.append('')
    lines.append('=== 요약 ===')
    total = 0
    for corpus in corpus_counts:
        lines.append(f'  {corpus}: {corpus_counts[corpus]}개')
        total += corpus_counts[corpus]
    lines.append(f'  전체: {total}개')

    with open(out_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    print(f"저장 완료: {out_path}")
    print(f"전체 {total}개 파일")
    for corpus, count in corpus_counts.items():
        print(f"  {corpus}: {count}개")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("사용법: python refine_control.py possible_control.tsv")
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = 'refined_control.tsv'

    entries = parse_tsv(input_path)
    print(f"원본: {len(entries)}개")

    refined = refine(entries)
    print(f"정제 후: {len(refined)}개")

    write_tsv(refined, output_path)