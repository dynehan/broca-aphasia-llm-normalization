"""
parse_cha.py  (v4 — 통합 버전)
================================
AphasiaBank .cha 파일 파서 + 참가자 필터링 통합.

@ID 줄에서 diagnosis / WAB AQ 를 직접 추출하므로
별도 xlsx/docx 파일(0doc) 없이 동작한다.

지원 코퍼스: Baycrest, Kempler, 기타 AphasiaBank 코퍼스

@ID 필드 구조 (0-based index):
  0=language, 1=corpus, 2=code, 3=age, 4=sex,
  5=group/diagnosis, 6=SES, 7=role, 8=education, 9=WAB_AQ

사용법:
    # PWA 파싱 (nonfluent/Broca, WAB AQ ≥ 25)
    python parse_cha.py --input_dirs ~/Downloads/Baycrest/PWA ~/Downloads/Kempler \
                        --mode pwa \
                        --output_json pwa_utterances.json

    # Control 파싱
    python parse_cha.py --input_dirs ~/Downloads/Baycrest/Control ~/Downloads/Kempler \
                        --mode control \
                        --output_json control_utterances.json
"""

import re
import json
import argparse
from pathlib import Path


# ──────────────────────────────────────────────
# @ID 파싱
# ──────────────────────────────────────────────

def parse_id_line(line: str) -> dict:
    """
    @ID: eng|Baycrest|PAR|79;09.|male|aphasia||Participant||95.8|
    → {'corpus': 'Baycrest', 'code': 'PAR', 'diagnosis': 'aphasia',
       'role': 'Participant', 'wab_aq': 95.8}
    """
    content = line[len('@ID:'):].strip()
    fields  = [f.strip() for f in content.split('|')]

    def get(i): return fields[i] if len(fields) > i else ''

    wab_aq = None
    raw_aq = get(9)
    if raw_aq:
        try:
            val = float(raw_aq)
            if 0 <= val <= 100:
                wab_aq = val
        except ValueError:
            pass

    return {
        'corpus':    get(1),
        'code':      get(2),
        'diagnosis': get(5),
        'role':      get(7),
        'wab_aq':    wab_aq,
    }


# ──────────────────────────────────────────────
# 참가자 ID — 파일 stem 사용
# ──────────────────────────────────────────────

def participant_id(filepath: Path) -> str:
    """
    파일 stem을 참가자 ID로 사용.
    'Baycrest10450a' → 'Baycrest10450a'
    'kempler03a'     → 'kempler03a'
    """
    return filepath.stem


# ──────────────────────────────────────────────
# 필터 로직
# ──────────────────────────────────────────────

_NONFLUENT_RE = re.compile(
    r'broca|non[-\s]?fluent|nonfluent|transcortical.motor', re.IGNORECASE
)
_CONTROL_RE = re.compile(r'control', re.IGNORECASE)
_EXCLUDE_RE = re.compile(
    r'\bppa\b|primary.progressive|anomic|\bmci\b|alzheimer|dementia|'
    r'conduction|wernicke|anomia',
    re.IGNORECASE
)


def is_pwa(diagnosis: str, wab_aq: float | None, min_aq: float) -> tuple[bool, str]:
    """PWA 포함 여부와 제외 사유 반환."""
    if not diagnosis:
        return False, 'diagnosis 없음'
    if _EXCLUDE_RE.search(diagnosis):
        return False, f'제외 진단: {diagnosis}'
    if not _NONFLUENT_RE.search(diagnosis):
        return False, f'nonfluent/Broca 아님: {diagnosis}'
    if wab_aq is not None and wab_aq < min_aq:
        return False, f'WAB AQ {wab_aq} < {min_aq}'
    return True, ''


def is_control(diagnosis: str) -> bool:
    return bool(_CONTROL_RE.search(diagnosis))


# ──────────────────────────────────────────────
# CHAT 발화 정리
# ──────────────────────────────────────────────

_CLEANUP = [
    (re.compile(r'\[:\s*([^\]]+)\]'), r'\1'),
    (re.compile(r'\[/{1,2}\]'),        ''),
    (re.compile(r'\[\*\]'),            ''),
    (re.compile(r'\[\+[^\]]*\]'),      ''),
    (re.compile(r'[<>]'),              ''),
    (re.compile(r'&[+\-=]\S+'),        ''),
    (re.compile(r'\(\.+\)'),           ''),
    (re.compile(r'\b0\b'),             ''),
    (re.compile(r'[.?!]\s*$'),         ''),
    (re.compile(r'\s{2,}'),            ' '),
]

def clean_utt(raw: str) -> str:
    t = raw.strip()
    for pat, rep in _CLEANUP:
        t = pat.sub(rep, t)
    return t.strip()


# ──────────────────────────────────────────────
# 단일 .cha 파일 파서
# ──────────────────────────────────────────────

DEFAULT_STIMULI = ['Cinderella', 'Cinderella_Pictures']

def parse_cha_file(filepath: Path, target_stimuli: list[str]) -> dict | None:
    """
    .cha 파일을 파싱해 아래 딕셔너리를 반환.
    발화가 없으면 None.

    {
        'file':             str,
        'participant_id':   str,   # 파일 stem
        'corpus':           str,
        'diagnosis':        str,
        'wab_aq':           float | None,
        'sections_found':   [str],
        'utterances':       [str],
        'raw_utterances':   [str],
    }
    """
    try:
        text = filepath.read_text(encoding='utf-8', errors='replace')
    except Exception as e:
        print(f"[WARN] 읽기 실패: {filepath} — {e}")
        return None

    lines        = text.splitlines()
    pid          = participant_id(filepath)
    targets_low  = {s.lower() for s in target_stimuli}

    # @ID 파싱 (PAR 역할만)
    corpus, diagnosis, wab_aq = '', '', None
    for line in lines:
        if not line.startswith('@ID:'):
            continue
        info = parse_id_line(line)
        if info['role'] in ('Participant',) or info['code'] == 'PAR':
            corpus    = info['corpus']
            diagnosis = info['diagnosis']
            wab_aq    = info['wab_aq']
            break

    # 섹션 + 발화 추출
    in_target      = False
    sections_found: list[str] = []
    cur_buf:        list[str] = []
    raw_utts:       list[str] = []
    is_dep          = False

    def flush(buf):
        if not buf: return None
        j = ' '.join(buf)
        return re.sub(r'^\*PAR:\s*', '', j)

    for line in lines:
        s = line.strip()

        if re.match(r'@(G|Bg):', s, re.IGNORECASE):
            g = s.split(':', 1)[-1].strip()
            utt = flush(cur_buf)
            if utt and in_target: raw_utts.append(utt)
            cur_buf, is_dep = [], False
            if g.lower() in targets_low:
                in_target = True
                if g not in sections_found: sections_found.append(g)
            else:
                in_target = False
            continue

        if s.startswith('@Eg') or s.startswith('@End'):
            utt = flush(cur_buf)
            if utt and in_target: raw_utts.append(utt)
            cur_buf, in_target, is_dep = [], False, False
            continue

        if not in_target: continue

        if s.startswith('%'):
            is_dep = True
            continue

        if s.startswith('*PAR:'):
            utt = flush(cur_buf)
            if utt: raw_utts.append(utt)
            cur_buf, is_dep = [s], False
            continue

        if re.match(r'^\*[A-Z]+:', s):
            utt = flush(cur_buf)
            if utt: raw_utts.append(utt)
            cur_buf, is_dep = [], False
            continue

        if line.startswith('\t') and cur_buf and not is_dep:
            cur_buf.append(s)

    utt = flush(cur_buf)
    if utt and in_target: raw_utts.append(utt)

    if not raw_utts:
        return None

    cleaned = [clean_utt(u) for u in raw_utts]
    pairs   = [(r, c) for r, c in zip(raw_utts, cleaned) if c.strip()]
    if not pairs: return None

    raw_only, clean_only = zip(*pairs)
    return {
        'file':           filepath.name,
        'participant_id': pid,
        'corpus':         corpus,
        'diagnosis':      diagnosis,
        'wab_aq':         wab_aq,
        'sections_found': sections_found,
        'utterances':     list(clean_only),
        'raw_utterances': list(raw_only),
    }


# ──────────────────────────────────────────────
# 디렉터리 일괄 파싱 + 필터링
# ──────────────────────────────────────────────

def _id_in_allowlist(participant_id: str, allowlist: set[str]) -> bool:
    """
    allowlist 의 ID 문자열이 participant_id 에 포함되는지 확인.
    예: allowlist={'9336'}, participant_id='Baycrest9336a' → True
    """
    pid_lower = participant_id.lower()
    return any(a.lower() in pid_lower for a in allowlist)


def parse_directory(
    input_dirs: list[str | Path],
    mode: str = 'pwa',          # 'pwa' | 'control' | 'all'
    target_stimuli: list[str] | None = None,
    min_aq: float = 25.0,
    skip_duplicates: bool = True,
    pwa_allowlist: set[str] | None = None,
) -> list[dict]:
    """
    복수 디렉터리를 순회하며 .cha 파일을 파싱 + 필터링.

    mode='pwa'     : nonfluent/Broca + WAB AQ ≥ min_aq
    mode='control' : diagnosis에 'control' 포함
    mode='all'     : 필터 없이 전부

    pwa_allowlist  : 진단 필터를 우회할 participant ID 집합.
                     Baycrest처럼 @ID에 세부 진단이 없는 코퍼스에 사용.
                     ID가 파일명에 포함되면 허용 (예: '9336' → 'Baycrest9336a').
    """
    if target_stimuli is None:
        target_stimuli = DEFAULT_STIMULI

    seen_ids: set[str] = set()
    results:  list[dict] = []

    for d in input_dirs:
        d = Path(d).expanduser()
        cha_files = sorted(d.rglob('*.cha'))
        print(f"[INFO] {d}: {len(cha_files)}개 .cha 파일")

        for fp in cha_files:
            parsed = parse_cha_file(fp, target_stimuli)
            if parsed is None:
                print(f"  [SKIP] {fp.name:45s} — 대상 섹션 없음")
                continue

            pid   = parsed['participant_id']
            diag  = parsed['diagnosis']
            aq    = parsed['wab_aq']
            secs  = '+'.join(parsed['sections_found'])

            # 중복 체크
            if skip_duplicates and pid in seen_ids:
                print(f"  [DUP ] {fp.name:45s} — 중복 스킵")
                continue

            # 필터
            if mode == 'pwa':
                # allowlist에 있으면 진단 필터 우회 (WAB AQ만 체크)
                if pwa_allowlist and _id_in_allowlist(pid, pwa_allowlist):
                    if aq is not None and aq < min_aq:
                        reason = f'WAB AQ {aq} < {min_aq}'
                        print(f"  [EXCL] {fp.name:45s} | allowlist hit | AQ={aq} → {reason}")
                        continue
                    # allowlist 통과
                else:
                    ok, reason = is_pwa(diag, aq, min_aq)
                    if not ok:
                        print(f"  [EXCL] {fp.name:45s} | diag={diag:20s} | AQ={aq} → {reason}")
                        continue
            elif mode == 'control':
                if not is_control(diag):
                    print(f"  [EXCL] {fp.name:45s} | diag={diag:20s} — control 아님")
                    continue

            seen_ids.add(pid)
            results.append(parsed)
            aq_str = f'{aq:.1f}' if aq is not None else '—'
            print(f"  [OK  ] {fp.name:45s} | diag={diag:20s} | AQ={aq_str:5s} "
                  f"| sections={secs:35s} | utts={len(parsed['utterances'])}")

    print(f"[INFO] 최종 {len(results)}명 파싱 완료\n")
    return results


# ──────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description='AphasiaBank .cha 통합 파서')
    parser.add_argument('--input_dirs', nargs='+', required=True,
                        help='.cha 파일이 있는 디렉터리 (복수 지정 가능)')
    parser.add_argument('--mode', choices=['pwa', 'control', 'all'],
                        default='pwa')
    parser.add_argument('--output_json', default='utterances.json')
    parser.add_argument('--stimuli', default='Cinderella,Cinderella_Pictures')
    parser.add_argument('--min_aq', type=float, default=25.0)
    parser.add_argument('--pwa_allowlist', default=None,
                        help='filtered_ids.json 경로. 해당 ID는 진단 필터 우회.')
    args = parser.parse_args()

    stimuli = [s.strip() for s in args.stimuli.split(',')]

    allowlist = None
    if args.pwa_allowlist:
        import json as _json
        data = _json.loads(Path(args.pwa_allowlist).read_text(encoding='utf-8'))
        allowlist = set(data.get('included', []))

    results = parse_directory(args.input_dirs, args.mode, stimuli, args.min_aq,
                               pwa_allowlist=allowlist)

    out = Path(args.output_json)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'[DONE] {out} 저장 ({len(results)}명)')


if __name__ == '__main__':
    main()