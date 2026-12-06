"""
PWA 중증도 분포 시각화 스크립트
- pwa_files 폴더를 재귀 탐색하여 .cha 파일에서 AQ 추출
- 참여자당 첫 번째 세션만 사용
- SEVERE / MODERATE / MILD 분포 차트 생성 (발표용)

사용법:
    python plot_severity_dist.py --pwa_dir pwa_files --output severity_dist.png
"""

import os
import re
import argparse
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.font_manager as fm
from collections import defaultdict

# ─── 한글 폰트 설정 (macOS) ──────────────────────────────────────────
def set_korean_font():
    candidates = [
        'AppleGothic',
        'Apple SD Gothic Neo',
        'NanumGothic',
        'Malgun Gothic',
    ]
    available = {f.name for f in fm.fontManager.ttflist}
    for name in candidates:
        if name in available:
            plt.rcParams['font.family'] = name
            break
    else:
        # 시스템 폰트에서 직접 탐색
        for f in fm.fontManager.ttflist:
            if any(k in f.name for k in ['Gothic', 'Nanum', 'Malgun']):
                plt.rcParams['font.family'] = f.name
                break
    plt.rcParams['axes.unicode_minus'] = False

set_korean_font()


# ─── 설정 ────────────────────────────────────────────────────────────

SEVERITY_BINS = [
    ("SEVERE",   0,  40,  "#E05C5C"),
    ("MODERATE", 41, 60,  "#F5A623"),
    ("MILD",     61, 100, "#4CAF82"),
]

def get_severity(aq):
    for label, lo, hi, _ in SEVERITY_BINS:
        if lo <= aq <= hi:
            return label
    return "UNKNOWN"


# ─── AQ 추출 ─────────────────────────────────────────────────────────

def extract_aq(filepath):
    """@ID 라인에서 PAR의 AQ 추출"""
    with open(filepath, encoding='utf-8', errors='ignore') as f:
        for line in f:
            stripped = line.strip()
            if stripped.startswith('@ID:') and '|PAR|' in stripped:
                parts = stripped.split('|')
                if len(parts) >= 10:
                    try:
                        return float(parts[9].strip())
                    except ValueError:
                        pass
    return None


def extract_participant_id(filename):
    """세션 접미사 제거 → 참여자 ID"""
    pid = re.sub(r'[-_]\d+$', '', filename)
    pid = re.sub(r'[a-zA-Z]$', '', pid)
    return pid


# ─── 폴더 스캔 ────────────────────────────────────────────────────────

def scan_and_select(pwa_dir):
    """
    pwa_dir 재귀 탐색 → 참여자당 AQ 있는 첫 번째 파일 선택
    반환: [(participant_id, aq, corpus), ...]
    """
    # 모든 .cha 파일 수집
    all_files = []
    for root, _, files in os.walk(pwa_dir):
        corpus = os.path.basename(root) if root != pwa_dir else ''
        for fname in sorted(files):
            if fname.endswith('.cha'):
                fpath = os.path.join(root, fname)
                stem = os.path.splitext(fname)[0]
                pid = extract_participant_id(stem)
                aq = extract_aq(fpath)
                if aq is not None:
                    all_files.append((pid, aq, corpus, stem))

    # 참여자당 첫 번째 파일만
    seen = {}
    for pid, aq, corpus, stem in all_files:
        if pid not in seen:
            seen[pid] = (aq, corpus)

    return [(pid, aq, corpus) for pid, (aq, corpus) in seen.items()]


# ─── 시각화 ──────────────────────────────────────────────────────────

def plot_distribution(participants, output_path):
    # 범주별 분류
    groups = defaultdict(list)
    for pid, aq, corpus in participants:
        label = get_severity(aq)
        groups[label].append(aq)

    total = len(participants)
    labels  = [b[0] for b in SEVERITY_BINS]
    counts  = [len(groups.get(l, [])) for l in labels]
    colors  = [b[3] for b in SEVERITY_BINS]
    ranges  = [f"AQ {b[1]}–{b[2]}" for b in SEVERITY_BINS]

    fig, axes = plt.subplots(1, 2, figsize=(12, 5.5))
    fig.patch.set_facecolor('#FAFAFA')

    # ── 왼쪽: 막대그래프 ──────────────────────────────────────────────
    ax1 = axes[0]
    ax1.set_facecolor('#FAFAFA')

    bars = ax1.bar(labels, counts, color=colors, width=0.5,
                   edgecolor='white', linewidth=1.5)

    # 막대 위 숫자
    for bar, count in zip(bars, counts):
        pct = count / total * 100 if total else 0
        ax1.text(bar.get_x() + bar.get_width() / 2,
                 bar.get_height() + 0.4,
                 f"{count}명\n({pct:.1f}%)",
                 ha='center', va='bottom',
                 fontsize=11, fontweight='bold', color='#333333')

    ax1.set_ylim(0, max(counts) * 1.3)
    ax1.set_ylabel("참여자 수 (명)", fontsize=11, color='#555')
    ax1.set_title("중증도 범주별 참여자 분포", fontsize=13,
                  fontweight='bold', pad=14)
    ax1.tick_params(axis='x', labelsize=12)
    ax1.tick_params(axis='y', labelsize=10)
    ax1.spines[['top', 'right']].set_visible(False)
    ax1.spines[['left', 'bottom']].set_color('#CCCCCC')
    ax1.yaxis.grid(True, color='#EEEEEE', linewidth=0.8)
    ax1.set_axisbelow(True)

    # AQ 범위 표시 (x축 아래)
    for i, (label, rng) in enumerate(zip(labels, ranges)):
        ax1.text(i, -max(counts) * 0.10, rng,
                 ha='center', va='top', fontsize=9, color='#888888')

    # ── 오른쪽: AQ 분포 dot plot ──────────────────────────────────────
    ax2 = axes[1]
    ax2.set_facecolor('#FAFAFA')

    for i, (label, lo, hi, color) in enumerate(SEVERITY_BINS):
        aqs = sorted(groups.get(label, []))
        jitter_x = [i + (j % 5 - 2) * 0.07 for j, _ in enumerate(aqs)]
        ax2.scatter(jitter_x, aqs, color=color, alpha=0.75,
                    s=45, edgecolors='white', linewidths=0.5, zorder=3)

    # 범주 경계선
    ax2.axhline(40.5, color='#BBBBBB', linewidth=1, linestyle='--', zorder=1)
    ax2.axhline(60.5, color='#BBBBBB', linewidth=1, linestyle='--', zorder=1)

    ax2.set_xticks(range(len(labels)))
    ax2.set_xticklabels(labels, fontsize=12)
    ax2.set_ylabel("WAB AQ", fontsize=11, color='#555')
    ax2.set_ylim(-5, 105)
    ax2.set_title("참여자별 WAB AQ 분포", fontsize=13,
                  fontweight='bold', pad=14)
    ax2.tick_params(axis='y', labelsize=10)
    ax2.spines[['top', 'right']].set_visible(False)
    ax2.spines[['left', 'bottom']].set_color('#CCCCCC')
    ax2.yaxis.grid(True, color='#EEEEEE', linewidth=0.8)
    ax2.set_axisbelow(True)

    # ── 공통 타이틀 ───────────────────────────────────────────────────
    fig.suptitle(f"PWA 참여자 중증도 분포  (총 {total}명)",
                 fontsize=15, fontweight='bold', y=1.01, color='#222222')

    # 조작적 정의 주석
    note = ("본 연구의 조작적 정의: SEVERE AQ 0–40 / MODERATE AQ 41–60 / MILD AQ 61–100\n"
            "(WAB AQ 기반, 데이터 분포 균형을 고려한 3분할)")
    fig.text(0.5, -0.04, note, ha='center', fontsize=9,
             color='#888888', style='italic')

    plt.tight_layout()
    plt.savefig(output_path, dpi=180, bbox_inches='tight',
                facecolor='#FAFAFA')
    print(f"저장 완료: {output_path}")
    print(f"\n범주별 요약:")
    for label, count in zip(labels, counts):
        pct = count / total * 100 if total else 0
        print(f"  {label:10s}: {count:3d}명 ({pct:.1f}%)")
    print(f"  {'합계':10s}: {total:3d}명")


# ─── 메인 ────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pwa_dir', required=True, help='PWA .cha 파일 루트 폴더')
    parser.add_argument('--output',  default='severity_dist.png')
    args = parser.parse_args()

    print(f"스캔 중: {args.pwa_dir}")
    participants = scan_and_select(args.pwa_dir)
    print(f"참여자 수 (AQ 있는 파일): {len(participants)}명")

    if not participants:
        print("오류: AQ 정보가 있는 .cha 파일을 찾지 못했습니다.")
        return

    plot_distribution(participants, args.output)


if __name__ == '__main__':
    main()