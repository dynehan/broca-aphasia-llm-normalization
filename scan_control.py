"""
AphasiaBank Control 코퍼스 스캐너
- Control 폴더에서 Cinderella 과제 있는 파일만 필터링
- Cinderella 섹션 발화 수도 함께 출력 (발화량 확인용)
사용법: python scan_control.py <control_폴더_경로>
"""

import os
import re
import sys


def parse_control_cha(filepath):
    """
    .cha 파일에서 과제 목록과 Cinderella 발화 수 추출.
    반환: (tasks, cinderella_utterance_count)
    """
    tasks = []
    in_cinderella = False
    cinderella_utt_count = 0

    try:
        with open(filepath, encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()

                # 과제 섹션 감지
                if line.startswith("@G:"):
                    task = line.replace("@G:", "").strip()
                    if task:
                        tasks.append(task)
                    in_cinderella = "cinderella" in task.lower() and "intro" not in task.lower()

                # Cinderella 구간의 PAR 발화 수 카운트
                elif in_cinderella and line.startswith("*PAR:"):
                    cinderella_utt_count += 1

    except Exception as e:
        print(f"  [오류] {filepath}: {e}")
        return None

    return tasks, cinderella_utt_count


def has_cinderella(tasks):
    """실제 Cinderella 발화 섹션 있는지 (Intro 제외)"""
    return any(
        "cinderella" in t.lower() and "intro" not in t.lower()
        for t in tasks
    )


def scan_control_folder(folder_path):
    cha_files = sorted([
        f for f in os.listdir(folder_path)
        if f.endswith(".cha")
    ])

    if not cha_files:
        print(f"[!] .cha 파일이 없습니다: {folder_path}")
        return

    print(f"\n{'='*60}")
    print(f"폴더: {folder_path}")
    print(f"전체 .cha 파일 수: {len(cha_files)}")
    print(f"{'='*60}\n")

    passed = []
    skipped = []

    for fname in cha_files:
        fpath = os.path.join(folder_path, fname)
        result = parse_control_cha(fpath)
        if result is None:
            continue

        tasks, utt_count = result
        basename = os.path.splitext(fname)[0]

        if has_cinderella(tasks):
            passed.append((basename, utt_count, tasks))
        else:
            skipped.append((basename, tasks))

    # 통과 파일 출력
    print(f"✅ Cinderella 있음 ({len(passed)}개)")
    print("-" * 60)
    for basename, utt_count, tasks in passed:
        task_str = ", ".join(tasks)
        print(f"  {basename}  [Cinderella 발화 수: {utt_count}]")
        print(f"    → {task_str}")
    print()

    # 제외 파일 출력
    if skipped:
        print(f"❌ Cinderella 없음 ({len(skipped)}개)")
        print("-" * 60)
        for basename, tasks in skipped:
            task_str = ", ".join(tasks) if tasks else "과제 없음"
            print(f"  {basename}  → {task_str}")
        print()

    print(f"{'='*60}")
    print(f"요약: 전체 {len(cha_files)}개 → 통과 {len(passed)}개 / 제외 {len(skipped)}개")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("사용법: python scan_control.py <control_폴더_경로>")
        print("예시:   python scan_control.py ./MSU/control")
        sys.exit(1)

    folder = sys.argv[1]
    if not os.path.isdir(folder):
        print(f"[오류] 폴더를 찾을 수 없습니다: {folder}")
        sys.exit(1)

    scan_control_folder(folder)