"""
Label Studio Annotation 전처리 스크립트
- PWA .cha 파일에서 Cinderella 구간 PAR 발화 추출
- CHAT 코드 정제 (정제본 + 원문 둘 다 유지)
- Control 참고 발화 랜덤 샘플링 후 첨부
- Label Studio 임포트용 JSON 생성

사용법:
    python prepare_annotation.py \
        --pwa_dir   ./pwa_selected \
        --ctrl_dir  ./control_selected \
        --pwa_list  refined_pwa.tsv \
        --output    annotation_tasks.json \
        --ctrl_sample 3
"""

import os
import re
import json
import random
import argparse
from collections import defaultdict


# ─── CHAT 코드 정제 ────────────────────────────────────────────────

def clean_chat(utterance: str) -> str:
    """
    CHAT 형식 발화에서 노이즈 코드를 제거하고 읽기 쉬운 텍스트 반환.
    원문은 따로 보존되므로 여기선 최대한 깨끗하게 정제.
    """
    u = utterance

    # 1. 비언어적 행동 제거: &=laughs, &=points 등
    u = re.sub(r'&=[^\s]+', '', u)

    # 2. 불완전 단어 복원: doin(g) → doing, goin(g) → going
    u = re.sub(r'(\w+)\((\w+)\)', r'\1\2', u)

    # 3. 발화 중단 마커 제거: +..., +/., +//.
    u = re.sub(r'\+[/.]+', '', u)
    u = re.sub(r'\+\.+', '', u)

    # 4. false start 제거: &+word, &-um, &-uh 등
    u = re.sub(r'&[+\-][^\s]*', '', u)

    # 5. 재추적(retrace) 마커 제거: [/], [//], [///]
    u = re.sub(r'\[/+\]', '', u)

    # 6. 오류 마커 제거: [* m:+s], [* s:uk] 등 (단어는 유지)
    u = re.sub(r'\[\*[^\]]*\]', '', u)

    # 7. 수정 발화 처리: word [: correction] → correction
    u = re.sub(r'\w+\s*\[:\s*([^\]]+)\]', r'\1', u)

    # 8. 불명료 발화: xxx → [?], yyy → [?]
    u = re.sub(r'\bxxx\b', '[?]', u)
    u = re.sub(r'\byyy\b', '[?]', u)

    # 9. 발화 중단 표시 제거: +", +^, +"/.
    u = re.sub(r'\+"[/.]?', '', u)
    u = re.sub(r'\+\^', '', u)

    # 10. 특수 형태소 태그 제거: word@u, word@si 등
    u = re.sub(r'@[a-z]+', '', u)

    # 11. 겹침 표시 제거: <text> [>], <text> [<]
    u = re.sub(r'<([^>]+)>\s*\[[<>]\d*\]', r'\1', u)
    u = re.sub(r'<([^>]+)>', r'\1', u)

    # 12. 나머지 대괄호 주석 제거: [+ gram], [=! laughs] 등
    u = re.sub(r'\[[^\]]*\]', '', u)

    # 13. 타임스탬프 제거: 123_456
    u = re.sub(r'\d+_\d+', '', u)

    # 14. 화자 참조 제거: &*INV:word
    u = re.sub(r'&\*[A-Z]+:[^\s]*', '', u)

    # 15. 연속 공백 정리
    u = re.sub(r'\s+', ' ', u).strip()

    # 16. 끝의 문장부호 정리
    u = re.sub(r'\s+([.,?!])', r'\1', u)

    return u


# ─── .cha 파싱 ─────────────────────────────────────────────────────

def get_aq_severity(aq: float) -> str:
    if aq <= 40:
        return "SEVERE"
    elif aq <= 60:
        return "MODERATE"
    else:
        return "MILD"


def parse_pwa_cha(filepath: str):
    """
    PWA .cha 파일에서 AQ와 Cinderella 구간 PAR 발화 추출.
    반환: (aq, [(raw_utt, clean_utt), ...])
    """
    aq = None
    utterances = []
    in_cinderella = False

    with open(filepath, encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()

    i = 0
    current_utt = ''

    while i < len(lines):
        line = lines[i].rstrip('\n')
        stripped = line.strip()

        # AQ 추출
        if stripped.startswith('@ID:') and '|PAR|' in stripped:
            parts = stripped.split('|')
            if len(parts) >= 10:
                try:
                    aq = float(parts[9].strip())
                except ValueError:
                    pass

        # Cinderella 구간 감지
        if stripped.startswith('@G:'):
            task = stripped.replace('@G:', '').strip().lower()
            in_cinderella = ('cinderella' in task and 'intro' not in task)

        # PAR 발화 수집 (continuation line 포함)
        if in_cinderella:
            if stripped.startswith('*PAR:'):
                current_utt = re.sub(r'^\*PAR:\s*', '', stripped)
                # continuation lines
                while i + 1 < len(lines) and lines[i+1].startswith('\t'):
                    i += 1
                    current_utt += ' ' + lines[i].strip()
                # %mor, %gra 등 tier 제거
                utt_clean = clean_chat(current_utt)
                if utt_clean and utt_clean not in ['.', '?', '!']:
                    utterances.append((current_utt, utt_clean))

        i += 1

    return aq, utterances


def parse_control_cha(filepath: str, max_utts: int = 30):
    """
    Control .cha 파일에서 Cinderella 구간 PAR 발화 추출 (참고용).
    """
    utterances = []
    in_cinderella = False

    with open(filepath, encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()

    i = 0
    while i < len(lines):
        line = lines[i].rstrip('\n')
        stripped = line.strip()

        if stripped.startswith('@G:'):
            task = stripped.replace('@G:', '').strip().lower()
            in_cinderella = ('cinderella' in task and 'intro' not in task)

        if in_cinderella and stripped.startswith('*PAR:'):
            utt = re.sub(r'^\*PAR:\s*', '', stripped)
            while i + 1 < len(lines) and lines[i+1].startswith('\t'):
                i += 1
                utt += ' ' + lines[i].strip()
            cleaned = clean_chat(utt)
            if cleaned and len(cleaned) > 5:
                utterances.append(cleaned)
            if len(utterances) >= max_utts:
                break

        i += 1

    return utterances


# ─── 메인 처리 ─────────────────────────────────────────────────────

def scan_pwa_dir(pwa_dir: str):
    """
    pwa_dir 폴더를 재귀 탐색해서 .cha 파일 목록 반환.
    반환: [(corpus(상위폴더명), filepath), ...]
    """
    results = []
    for root, dirs, files in os.walk(pwa_dir):
        for fname in sorted(files):
            if fname.endswith('.cha'):
                corpus = os.path.basename(root) if root != pwa_dir else ''
                results.append((corpus, os.path.join(root, fname)))
    return results


def build_tasks(pwa_dir, ctrl_dir, ctrl_sample=3):
    """
    Label Studio JSON task 목록 생성.
    pwa_dir 폴더를 직접 스캔 — TSV 불필요.
    """
    # Control 발화 미리 로딩 (하위 폴더 재귀 탐색)
    ctrl_utterances = []
    if ctrl_dir and os.path.isdir(ctrl_dir):
        for root, dirs, files in os.walk(ctrl_dir):
            for fname in files:
                if fname.endswith('.cha'):
                    utts = parse_control_cha(os.path.join(root, fname))
                    ctrl_utterances.extend(utts)
    random.shuffle(ctrl_utterances)
    print(f"  control 발화 풀: {len(ctrl_utterances)}개")

    # PWA 파일 스캔
    pwa_files = scan_pwa_dir(pwa_dir)
    print(f"  PWA 파일: {len(pwa_files)}개")

    tasks = []
    skipped = []

    for corpus, cha_path in pwa_files:
        fname = os.path.splitext(os.path.basename(cha_path))[0]

        aq, utterances = parse_pwa_cha(cha_path)
        if not utterances:
            skipped.append(fname + ' (Cinderella 발화 없음)')
            continue

        severity = get_aq_severity(aq) if aq else 'UNKNOWN'

        # Control 참고 발화 랜덤 샘플링
        ctrl_sample_utts = random.sample(
            ctrl_utterances,
            min(ctrl_sample, len(ctrl_utterances))
        ) if ctrl_utterances else []
        ctrl_ref = '\n'.join(
            f"{i+1}. {u}" for i, u in enumerate(ctrl_sample_utts)
        ) if ctrl_sample_utts else '(참고 발화 없음)'

        for idx, (raw_utt, clean_utt) in enumerate(utterances):
            tasks.append({
                "data": {
                    "participant_info": f"{fname}  |  AQ: {aq}  |  [{severity}]  |  {corpus}",
                    "utt_index": f"{idx + 1} / {len(utterances)}",
                    "pwa_clean": clean_utt,
                    "pwa_raw": raw_utt,
                    "control_ref": ctrl_ref,
                    "_meta": {
                        "participant": fname,
                        "corpus": corpus,
                        "aq": aq,
                        "severity": severity,
                        "utt_index": idx
                    }
                }
            })

    return tasks, skipped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pwa_dir',    required=True, help='PWA .cha 파일 루트 폴더')
    parser.add_argument('--ctrl_dir',   default=None,  help='Control .cha 파일 폴더')
    parser.add_argument('--output',     default='annotation_tasks.json')
    parser.add_argument('--ctrl_sample',type=int, default=3, help='참고 발화 개수')
    parser.add_argument('--seed',       type=int, default=42)
    args = parser.parse_args()

    random.seed(args.seed)

    print("task 생성 중...")
    tasks, skipped = build_tasks(
        args.pwa_dir,
        args.ctrl_dir,
        args.ctrl_sample
    )

    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(tasks, f, ensure_ascii=False, indent=2)

    print(f"\n완료: {len(tasks)}개 task → {args.output}")
    if skipped:
        print(f"건너뜀 ({len(skipped)}개): {', '.join(skipped)}")

    # 중증도별 통계
    from collections import Counter
    sev_counts = Counter(t['data']['_meta']['severity'] for t in tasks)
    print("\n중증도별 task 수:")
    for sev in ['SEVERE', 'MODERATE', 'MILD']:
        print(f"  [{sev}]: {sev_counts.get(sev, 0)}개")


if __name__ == '__main__':
    main()