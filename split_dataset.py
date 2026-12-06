"""
데이터셋 분할 스크립트 — 참여자 단위 Stratified Split
입력: annotation JSON (id/participant/severity/pwa_clean/restored/status 구조)
출력: train.json / val.json / test.json

사용법:
    python split_dataset.py --input groundtruth.json
    python split_dataset.py --input groundtruth.json --train 70 --val 15 --test 15 --seed 42
"""

import json
import argparse
import random
from collections import defaultdict


def load_data(path: str) -> list:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    # status == "ok"인 항목만 사용
    filtered = [d for d in data if d.get("status") == "ok"]
    print(f"전체: {len(data)}개  →  status=ok: {len(filtered)}개")
    return filtered


def split_by_participant(data: list, train_ratio: float, val_ratio: float, seed: int):
    """
    참여자 단위로 train/val/test 분할.
    각 severity 그룹 내에서 독립적으로 분할해 클래스 분포를 보존.
    """
    # severity별로 참여자 묶기
    sev_to_participants = defaultdict(set)
    participant_data = defaultdict(list)

    for item in data:
        pid = item["participant"]
        sev = item["severity"]
        sev_to_participants[sev].add(pid)
        participant_data[pid].append(item)

    train_ids, val_ids, test_ids = [], [], []

    rng = random.Random(seed)

    for sev, pids in sev_to_participants.items():
        pids = sorted(pids)
        rng.shuffle(pids)

        n = len(pids)
        n_train = round(n * train_ratio)
        n_val   = round(n * val_ratio)

        train_ids += pids[:n_train]
        val_ids   += pids[n_train:n_train + n_val]
        test_ids  += pids[n_train + n_val:]

        print(f"  [{sev}] 참여자 {n}명 → train {n_train} / val {n_val} / test {n - n_train - n_val}")

    # 참여자 id → 발화 데이터로 변환
    def collect(ids):
        result = []
        for pid in ids:
            result.extend(participant_data[pid])
        return result

    train = collect(train_ids)
    val   = collect(val_ids)
    test  = collect(test_ids)

    return train, val, test


def save(data: list, path: str):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  저장: {path}  ({len(data)}개)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input",  default="groundtruth.json", help="입력 JSON 파일")
    parser.add_argument("--train",  type=float, default=70, help="train 비율 (기본 70)")
    parser.add_argument("--val",    type=float, default=15, help="val 비율 (기본 15)")
    parser.add_argument("--test",   type=float, default=15, help="test 비율 (기본 15)")
    parser.add_argument("--seed",   type=int,   default=42, help="랜덤 시드")
    parser.add_argument("--outdir", default=".",            help="출력 디렉토리")
    args = parser.parse_args()

    # 비율 정규화
    total = args.train + args.val + args.test
    train_r = args.train / total
    val_r   = args.val   / total

    data = load_data(args.input)

    print("\n참여자 단위 Stratified Split:")
    train, val, test = split_by_participant(data, train_r, val_r, args.seed)

    import os
    print("\n출력:")
    save(train, os.path.join(args.outdir, "train.json"))
    save(val,   os.path.join(args.outdir, "val.json"))
    save(test,  os.path.join(args.outdir, "test.json"))

    print(f"\n완료! 총 {len(train)+len(val)+len(test)}개 / 원본 {len(data)}개")
    print(f"  train {len(train)} ({len(train)/len(data)*100:.1f}%)")
    print(f"  val   {len(val)}   ({len(val)/len(data)*100:.1f}%)")
    print(f"  test  {len(test)}  ({len(test)/len(data)*100:.1f}%)")


if __name__ == "__main__":
    main()