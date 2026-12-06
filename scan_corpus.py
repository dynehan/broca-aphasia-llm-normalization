"""
AphasiaBank 코퍼스 스캐너
- PWA 폴더에서 브로카 실어증 + WAB AQ 있는 파일만 필터링
- 각 파일의 과제(@G:) 목록 출력
사용법: python scan_corpus.py <pwa_폴더_경로>
"""

import os
import re
import sys


def parse_cha_file(filepath):
    """
    .cha 파일에서 PAR의 실어증 유형, AQ, 과제 목록을 추출.
    반환: (aphasia_type, aq_score, tasks) 또는 None
    """
    aphasia_type = None
    aq_score = None
    tasks = []

    try:
        with open(filepath, encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()

                # PAR의 @ID 라인 파싱
                # 형식: eng|Corpus|PAR|age|sex|group|SES|role|education|AQ|
                if line.startswith("@ID:") and "|PAR|" in line:
                    parts = line.split("|")
                    if len(parts) >= 7:
                        aphasia_type = parts[5].strip()   # group 필드
                    if len(parts) >= 10:
                        aq_raw = parts[9].strip()
                        try:
                            aq_score = float(aq_raw)
                        except ValueError:
                            aq_score = None

                # 과제 섹션 수집
                if line.startswith("@G:"):
                    task = line.replace("@G:", "").strip()
                    if task:
                        tasks.append(task)

    except Exception as e:
        print(f"  [오류] {filepath}: {e}")
        return None

    return aphasia_type, aq_score, tasks


def is_broca(aphasia_type):
    """브로카 실어증 여부 판단 (대소문자 무관)"""
    if not aphasia_type:
        return False
    return "broca" in aphasia_type.lower()


def scan_folder(folder_path):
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
    skipped_no_broca = []
    skipped_no_aq = []

    for fname in cha_files:
        fpath = os.path.join(folder_path, fname)
        result = parse_cha_file(fpath)
        if result is None:
            continue

        aphasia_type, aq_score, tasks = result
        basename = os.path.splitext(fname)[0]

        # 브로카 필터
        if not is_broca(aphasia_type):
            skipped_no_broca.append((basename, aphasia_type or "미표기"))
            continue

        # AQ 필터
        if aq_score is None:
            skipped_no_aq.append((basename, aphasia_type))
            continue

        passed.append((basename, aq_score, tasks))

    # 통과 파일 출력
    print(f"✅ 조건 통과 ({len(passed)}개): 브로카 + AQ 있음")
    print("-" * 60)
    for basename, aq, tasks in passed:
        task_str = ", ".join(tasks) if tasks else "과제 없음"
        print(f"  {basename}  [AQ: {aq}]")
        print(f"    → {task_str}")
    print()

    # 제외 이유 요약
    if skipped_no_broca:
        print(f"❌ 브로카 아님 ({len(skipped_no_broca)}개):")
        for basename, atype in skipped_no_broca:
            print(f"  {basename}  [{atype}]")
        print()

    if skipped_no_aq:
        print(f"❌ AQ 없음 ({len(skipped_no_aq)}개):")
        for basename, atype in skipped_no_aq:
            print(f"  {basename}  [{atype}]")
        print()

    print(f"{'='*60}")
    print(f"요약: 전체 {len(cha_files)}개 → 통과 {len(passed)}개 "
          f"(브로카 아님 {len(skipped_no_broca)}개, AQ 없음 {len(skipped_no_aq)}개)")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("사용법: python scan_corpus.py <pwa_폴더_경로>")
        print("예시:   python scan_corpus.py ./Fridriksson/pwa")
        sys.exit(1)

    folder = sys.argv[1]
    if not os.path.isdir(folder):
        print(f"[오류] 폴더를 찾을 수 없습니다: {folder}")
        sys.exit(1)

    scan_folder(folder)