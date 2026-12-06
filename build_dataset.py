"""
build_dataset.py  (v2 — parse_cha v4 통합 버전)
================================================
parse_cha.py 의 parse_directory() 를 사용해
PWA + Control 발화를 파싱·필터링하고
T5 학습용 JSON Lines 데이터셋을 생성한다.

사용법:
    python build_dataset.py \
        --pwa_dirs     ~/Downloads/Baycrest/PWA ~/Downloads/Kempler \
        --control_dirs ~/Downloads/Baycrest/Control ~/Downloads/Kempler \
        --output_dir   ./dataset \
        --mode         cross

페어링 전략:
  cross      : PWA × Control 전체 조합 (데이터 증강)
  random1to1 : PWA 1명 ↔ Control 랜덤 1명
"""

import json
import random
import argparse
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent))
from parse_cha import parse_directory, DEFAULT_STIMULI


TASK_PREFIX = 'complete aphasic speech: '
SEP = ' '


# ──────────────────────────────────────────────
# 발화 → 단일 문자열
# ──────────────────────────────────────────────

def utts_to_str(utts: list[str]) -> str:
    return SEP.join(u for u in utts if u.strip())


# ──────────────────────────────────────────────
# 페어링
# ──────────────────────────────────────────────

def build_pairs(
    pwa_records:  list[dict],
    ctrl_records: list[dict],
    mode: str = 'cross',
    seed: int = 42,
) -> list[dict]:
    random.seed(seed)
    pairs = []

    if mode == 'cross':
        for pwa in pwa_records:
            pwa_text = utts_to_str(pwa['utterances'])
            if not pwa_text.strip():
                continue
            for ctrl in ctrl_records:
                ctrl_text = utts_to_str(ctrl['utterances'])
                if not ctrl_text.strip():
                    continue
                pairs.append({
                    'input':   TASK_PREFIX + pwa_text,
                    'target':  ctrl_text,
                    'pwa_id':  pwa['participant_id'],
                    'ctrl_id': ctrl['participant_id'],
                    'pwa_corpus':  pwa.get('corpus', ''),
                    'ctrl_corpus': ctrl.get('corpus', ''),
                    'pwa_diag':    pwa.get('diagnosis', ''),
                    'pwa_wab_aq':  pwa.get('wab_aq'),
                })

    elif mode == 'random1to1':
        ctrl_pool = [c for c in ctrl_records
                     if utts_to_str(c['utterances']).strip()]
        random.shuffle(ctrl_pool)
        for i, pwa in enumerate(pwa_records):
            pwa_text = utts_to_str(pwa['utterances'])
            if not pwa_text.strip():
                continue
            ctrl = ctrl_pool[i % len(ctrl_pool)]
            pairs.append({
                'input':   TASK_PREFIX + pwa_text,
                'target':  utts_to_str(ctrl['utterances']),
                'pwa_id':  pwa['participant_id'],
                'ctrl_id': ctrl['participant_id'],
                'pwa_corpus':  pwa.get('corpus', ''),
                'ctrl_corpus': ctrl.get('corpus', ''),
                'pwa_diag':    pwa.get('diagnosis', ''),
                'pwa_wab_aq':  pwa.get('wab_aq'),
            })
    else:
        raise ValueError(f"mode는 'cross' 또는 'random1to1' 이어야 합니다: {mode}")

    return pairs


# ──────────────────────────────────────────────
# Train / Val 분할
# ──────────────────────────────────────────────

def split_dataset(pairs, train_ratio=0.8, seed=42):
    random.seed(seed)
    data = pairs.copy()
    random.shuffle(data)
    n = int(len(data) * train_ratio)
    return data[:n], data[n:]


# ──────────────────────────────────────────────
# 저장
# ──────────────────────────────────────────────

def save_jsonl(records, path: Path):
    path.write_text(
        '\n'.join(json.dumps(r, ensure_ascii=False) for r in records),
        encoding='utf-8'
    )

def save_json(records, path: Path):
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')


# ──────────────────────────────────────────────
# 통계
# ──────────────────────────────────────────────

def print_stats(pairs, label):
    if not pairs:
        print(f'[{label}] 0쌍')
        return
    inp = [len(p['input'].split())  for p in pairs]
    tgt = [len(p['target'].split()) for p in pairs]
    print(f'[{label}] {len(pairs)}쌍 | '
          f'입력 평균 {sum(inp)/len(inp):.1f} 토큰 | '
          f'타깃 평균 {sum(tgt)/len(tgt):.1f} 토큰')


# ──────────────────────────────────────────────
# 메인
# ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description='AphasiaBank 학습 데이터셋 빌더')
    parser.add_argument('--pwa_dirs',     nargs='+', required=True,
                        help='PWA .cha 파일 디렉터리 (복수 가능)')
    parser.add_argument('--control_dirs', nargs='+', required=True,
                        help='Control .cha 파일 디렉터리 (복수 가능)')
    parser.add_argument('--output_dir',   default='./dataset')
    parser.add_argument('--mode',         choices=['cross', 'random1to1'],
                        default='cross')
    parser.add_argument('--train_ratio',  type=float, default=0.8)
    parser.add_argument('--stimuli',       default='Cinderella,Cinderella_Pictures')
    parser.add_argument('--min_aq',        type=float, default=25.0)
    parser.add_argument('--seed',          type=int,   default=42)
    parser.add_argument('--pwa_allowlist', default=None,
                        help='filtered_ids.json 경로 (Baycrest 등 진단 우회용)')
    args = parser.parse_args()

    stimuli = [s.strip() for s in args.stimuli.split(',')]

    # allowlist 로드
    allowlist = None
    if args.pwa_allowlist:
        data = json.loads(Path(args.pwa_allowlist).read_text(encoding='utf-8'))
        allowlist = set(data.get('included', []))
        print(f'[INFO] allowlist 로드: {len(allowlist)}명 → {sorted(allowlist)}')

    print('=== PWA 파싱 ===')
    pwa_records = parse_directory(
        args.pwa_dirs, mode='pwa',
        target_stimuli=stimuli, min_aq=args.min_aq,
        pwa_allowlist=allowlist,
    )

    print('=== Control 파싱 ===')
    ctrl_records = parse_directory(
        args.control_dirs, mode='control',
        target_stimuli=stimuli,
    )

    if not pwa_records:
        print('[ERROR] PWA 발화 없음. 경로/필터 조건 확인 필요.')
        return
    if not ctrl_records:
        print('[ERROR] Control 발화 없음. 경로 확인 필요.')
        return

    print(f'=== 페어링 (mode={args.mode}) ===')
    pairs = build_pairs(pwa_records, ctrl_records, args.mode, args.seed)
    print(f'[INFO] 총 {len(pairs)}개 쌍 생성')

    train, val = split_dataset(pairs, args.train_ratio, args.seed)
    print_stats(train, 'TRAIN')
    print_stats(val,   'VAL  ')

    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    save_jsonl(train, out / 'train.jsonl')
    save_jsonl(val,   out / 'val.jsonl')
    save_json(train,  out / 'train.json')
    save_json(val,    out / 'val.json')
    save_json(pwa_records,  out / 'pwa_utterances.json')
    save_json(ctrl_records, out / 'control_utterances.json')

    print(f'\n[DONE] {out}/ 저장 완료')
    print(f'  train.jsonl : {len(train)}쌍')
    print(f'  val.jsonl   : {len(val)}쌍')

    # 참가자 요약
    print('\n=== 참가자 요약 ===')
    print(f'PWA ({len(pwa_records)}명):')
    for r in pwa_records:
        aq = f'{r["wab_aq"]:.1f}' if r['wab_aq'] else '—'
        print(f'  {r["participant_id"]:25s} | {r["corpus"]:10s} | '
              f'{r["diagnosis"]:25s} | AQ={aq} | utts={len(r["utterances"])}')
    print(f'Control ({len(ctrl_records)}명):')
    for r in ctrl_records:
        print(f'  {r["participant_id"]:25s} | {r["corpus"]:10s} | utts={len(r["utterances"])}')


if __name__ == '__main__':
    main()