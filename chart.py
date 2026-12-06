"""
PWA 참여자 언어적 패턴 시각화 스크립트
- 성별 분포 (중증도별)
- 중증도별 평균 어절 수
- 중증도별 MATTR (Moving Average TTR, 발화 길이 통제)
- 중증도별 발화 길이 Box plot

사용법:
    python plot_linguistic_stats.py --pwa_dir pwa_files --output_dir ./charts
"""

import os
import re
import argparse
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np
from collections import defaultdict


# ── 한글 폰트 설정 ────────────────────────────────────────────────
def set_korean_font():
    candidates = ['AppleGothic', 'Apple SD Gothic Neo', 'NanumGothic', 'Malgun Gothic']
    available = {f.name for f in fm.fontManager.ttflist}
    for name in candidates:
        if name in available:
            plt.rcParams['font.family'] = name
            break
    plt.rcParams['axes.unicode_minus'] = False

set_korean_font()


# ── 색상 ─────────────────────────────────────────────────────────
SEV_COLORS = {"SEVERE": "#E05C5C", "MODERATE": "#F5A623", "MILD": "#4CAF82"}
SEV_ORDER  = ["SEVERE", "MODERATE", "MILD"]


# ── CHAT 정제 ────────────────────────────────────────────────────
def clean_chat(u):
    u = re.sub(r'&=[^\s]+', '', u)
    u = re.sub(r'(\w+)\((\w+)\)', r'\1\2', u)
    u = re.sub(r'\+[/.]+', '', u)
    u = re.sub(r'&[+\-][^\s]*', '', u)
    u = re.sub(r'\[/+\]', '', u)
    u = re.sub(r'\[\*[^\]]*\]', '', u)
    u = re.sub(r'\w+\s*\[:\s*([^\]]+)\]', r'\1', u)
    u = re.sub(r'\bxxx\b|\byyy\b', '', u)
    u = re.sub(r'\+"[/.]?|\+\^', '', u)
    u = re.sub(r'@[a-z]+', '', u)
    u = re.sub(r'<([^>]+)>\s*\[[<>]\d*\]', r'\1', u)
    u = re.sub(r'<([^>]+)>', r'\1', u)
    u = re.sub(r'\[[^\]]*\]', '', u)
    u = re.sub(r'\d+_\d+', '', u)
    u = re.sub(r'&\*[A-Z]+:[^\s]*', '', u)
    u = re.sub(r'[.?!]$', '', u)
    u = re.sub(r'\s+', ' ', u).strip()
    return u


# ── .cha 파싱 ────────────────────────────────────────────────────
def parse_cha(filepath):
    """
    반환: {
        'aq': float | None,
        'gender': 'male' | 'female' | 'unknown',
        'utterances': [cleaned_utt, ...]  (Cinderella 구간 PAR)
    }
    """
    aq = None
    gender = 'unknown'
    utterances = []
    in_cinderella = False

    with open(filepath, encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()

    i = 0
    while i < len(lines):
        line = lines[i].rstrip('\n')
        stripped = line.strip()

        # AQ + 성별 추출
        if stripped.startswith('@ID:') and '|PAR|' in stripped:
            parts = stripped.split('|')
            # 성별: index 4
            if len(parts) > 4:
                g = parts[4].strip().lower()
                if g in ('male', 'female'):
                    gender = g
            # AQ: index 9
            if len(parts) >= 10:
                try:
                    aq = float(parts[9].strip())
                except ValueError:
                    pass

        # Cinderella 구간
        if stripped.startswith('@G:'):
            task = stripped.replace('@G:', '').strip().lower()
            in_cinderella = ('cinderella' in task and 'intro' not in task)

        # PAR 발화
        if in_cinderella and stripped.startswith('*PAR:'):
            utt = re.sub(r'^\*PAR:\s*', '', stripped)
            while i + 1 < len(lines) and lines[i+1].startswith('\t'):
                i += 1
                utt += ' ' + lines[i].strip()
            cleaned = clean_chat(utt)
            if cleaned and len(cleaned.split()) >= 1:
                utterances.append(cleaned)

        i += 1

    return {'aq': aq, 'gender': gender, 'utterances': utterances}


def get_severity(aq):
    if aq is None:
        return 'UNKNOWN'
    if aq <= 40:
        return 'SEVERE'
    elif aq <= 60:
        return 'MODERATE'
    else:
        return 'MILD'


def mattr(utterances, window=10):
    """
    Moving Average TTR (MATTR) — 발화 길이 편향 보정.
    window 크기의 슬라이딩 윈도우로 TTR을 계산하여 평균.
    발화 수가 window보다 적으면 일반 TTR로 대체.
    """
    words = ' '.join(utterances).lower().split()
    if len(words) < window:
        # 발화가 너무 짧으면 일반 TTR
        return len(set(words)) / len(words) if words else 0.0
    ttrs = []
    for i in range(len(words) - window + 1):
        w = words[i:i + window]
        ttrs.append(len(set(w)) / window)
    return float(np.mean(ttrs))


# ── 데이터 수집 ──────────────────────────────────────────────────
def collect_data(pwa_dir):
    seen = {}
    for root, _, files in os.walk(pwa_dir):
        corpus = os.path.basename(root)
        for fname in sorted(files):
            if not fname.endswith('.cha'):
                continue
            stem = os.path.splitext(fname)[0]
            pid  = re.sub(r'[-_]\d+$', '', stem)
            pid  = re.sub(r'[a-zA-Z]$', '', pid)
            if pid in seen:
                continue
            data = parse_cha(os.path.join(root, fname))
            if data['aq'] is None or not data['utterances']:
                continue
            sev = get_severity(data['aq'])
            if sev == 'UNKNOWN':
                continue
            seen[pid] = {
                'severity': sev,
                'gender':   data['gender'],
                'utterances': data['utterances'],
                'n_utts':  len(data['utterances']),
                'avg_words': np.mean([len(u.split()) for u in data['utterances']]),
                'mattr':   mattr(data['utterances']),
            }
    return list(seen.values())


# ── 차트 1: 성별 분포 (중증도별) ─────────────────────────────────
def plot_gender(data, output_dir):
    counts = {s: {'male': 0, 'female': 0, 'unknown': 0} for s in SEV_ORDER}
    for d in data:
        counts[d['severity']][d['gender']] += 1

    male_c   = [counts[s]['male']   for s in SEV_ORDER]
    female_c = [counts[s]['female'] for s in SEV_ORDER]
    x = np.arange(len(SEV_ORDER))
    w = 0.35

    fig, ax = plt.subplots(figsize=(8.5, 6))
    fig.patch.set_facecolor('#FAFAFA')
    ax.set_facecolor('#FAFAFA')

    b1 = ax.bar(x - w/2, male_c,   w, label='남성', color='#5B8FD6', edgecolor='white')
    b2 = ax.bar(x + w/2, female_c, w, label='여성', color='#E8839C', edgecolor='white')

    for bar in list(b1) + list(b2):
        if bar.get_height() > 0:
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.2,
                    str(int(bar.get_height())), ha='center', va='bottom', fontsize=13, fontweight='bold')

    ax.tick_params(axis='y', labelsize=13)
    ax.set_xticks(x)
    ax.set_xticklabels(SEV_ORDER, fontsize=15)
    ax.set_ylabel('참여자 수 (명)', fontsize=15)
    ax.set_title('중증도별 성별 분포', fontsize=18, fontweight='bold', pad=12)
    ax.legend(fontsize=13)
    ax.spines[['top', 'right']].set_visible(False)
    ax.yaxis.grid(True, color='#EEEEEE', linewidth=0.8)
    ax.set_axisbelow(True)

    plt.tight_layout()
    path = os.path.join(output_dir, 'chart1_gender.png')
    plt.savefig(path, dpi=180, bbox_inches='tight', facecolor='#FAFAFA')
    plt.close()
    print(f"저장: {path}")


# ── 차트 2: 중증도별 평균 어절 수 ────────────────────────────────
def plot_avg_words(data, output_dir):
    by_sev = defaultdict(list)
    for d in data:
        by_sev[d['severity']].append(d['avg_words'])

    means = [np.mean(by_sev[s]) for s in SEV_ORDER]
    sems  = [np.std(by_sev[s]) / np.sqrt(len(by_sev[s])) for s in SEV_ORDER]

    fig, ax = plt.subplots(figsize=(8.5, 6))
    fig.patch.set_facecolor('#FAFAFA')
    ax.set_facecolor('#FAFAFA')

    bars = ax.bar(SEV_ORDER, means, color=[SEV_COLORS[s] for s in SEV_ORDER],
                  width=0.5, edgecolor='white', yerr=sems, capsize=5,
                  error_kw={'ecolor': '#888', 'linewidth': 1.2})

    for bar, mean in zip(bars, means):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1,
                f'{mean:.1f}', ha='center', va='bottom', fontsize=14, fontweight='bold')

    ax.tick_params(axis='x', labelsize=15)
    ax.tick_params(axis='y', labelsize=13)
    ax.set_ylabel('평균 어절 수 (words/utterance)', fontsize=15)
    ax.set_title('중증도별 평균 발화 어절 수', fontsize=18, fontweight='bold', pad=12)
    ax.spines[['top', 'right']].set_visible(False)
    ax.yaxis.grid(True, color='#EEEEEE', linewidth=0.8)
    ax.set_axisbelow(True)

    plt.tight_layout()
    path = os.path.join(output_dir, 'chart2_avg_words.png')
    plt.savefig(path, dpi=180, bbox_inches='tight', facecolor='#FAFAFA')
    plt.close()
    print(f"저장: {path}")


# ── 차트 3: 중증도별 MATTR ───────────────────────────────────────
def plot_mattr(data, output_dir):
    by_sev = defaultdict(list)
    for d in data:
        by_sev[d['severity']].append(d['mattr'])

    means = [np.mean(by_sev[s]) for s in SEV_ORDER]
    sems  = [np.std(by_sev[s]) / np.sqrt(len(by_sev[s])) for s in SEV_ORDER]

    fig, ax = plt.subplots(figsize=(8.5, 6))
    fig.patch.set_facecolor('#FAFAFA')
    ax.set_facecolor('#FAFAFA')

    bars = ax.bar(SEV_ORDER, means, color=[SEV_COLORS[s] for s in SEV_ORDER],
                  width=0.5, edgecolor='white', yerr=sems, capsize=5,
                  error_kw={'ecolor': '#888', 'linewidth': 1.2})

    for bar, mean in zip(bars, means):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.005,
                f'{mean:.3f}', ha='center', va='bottom', fontsize=14, fontweight='bold')

    ax.tick_params(axis='x', labelsize=15)
    ax.tick_params(axis='y', labelsize=13)
    ax.set_ylabel('MATTR (Moving Average TTR)', fontsize=15)
    ax.set_title('중증도별 어휘 다양성 (MATTR, window=10)', fontsize=18, fontweight='bold', pad=12)
    ax.spines[['top', 'right']].set_visible(False)
    ax.yaxis.grid(True, color='#EEEEEE', linewidth=0.8)
    ax.set_axisbelow(True)

    note = "MATTR = 슬라이딩 윈도우(10) TTR 평균  — 발화 길이 편향 보정"
    fig.text(0.5, -0.04, note, ha='center', fontsize=11, color='#888', style='italic')

    plt.tight_layout()
    path = os.path.join(output_dir, 'chart3_mattr.png')
    plt.savefig(path, dpi=180, bbox_inches='tight', facecolor='#FAFAFA')
    plt.close()
    print(f"저장: {path}")


# ── 차트 4: 중증도별 발화 길이 Box plot ──────────────────────────
def plot_boxplot(data, output_dir):
    by_sev = defaultdict(list)
    for d in data:
        for utt in d['utterances']:
            by_sev[d['severity']].append(len(utt.split()))

    fig, ax = plt.subplots(figsize=(8.5, 6))
    fig.patch.set_facecolor('#FAFAFA')
    ax.set_facecolor('#FAFAFA')

    box_data = [by_sev[s] for s in SEV_ORDER]
    bp = ax.boxplot(box_data, labels=SEV_ORDER, patch_artist=True,
                    medianprops=dict(color='white', linewidth=2),
                    whiskerprops=dict(color='#888'),
                    capprops=dict(color='#888'),
                    flierprops=dict(marker='o', markersize=3, alpha=0.4))

    for patch, sev in zip(bp['boxes'], SEV_ORDER):
        patch.set_facecolor(SEV_COLORS[sev])
        patch.set_alpha(0.85)

    # 개별 데이터 포인트 (jitter)
    for i, (sev, vals) in enumerate(zip(SEV_ORDER, box_data)):
        jitter = np.random.normal(0, 0.07, size=len(vals))
        ax.scatter(np.full(len(vals), i+1) + jitter, vals,
                   color=SEV_COLORS[sev], alpha=0.3, s=12, zorder=3)

    ax.tick_params(axis='x', labelsize=15)
    ax.tick_params(axis='y', labelsize=13)
    ax.set_ylabel('발화 어절 수', fontsize=15)
    ax.set_title('중증도별 발화 길이 분포', fontsize=18, fontweight='bold', pad=12)
    ax.spines[['top', 'right']].set_visible(False)
    ax.yaxis.grid(True, color='#EEEEEE', linewidth=0.8)
    ax.set_axisbelow(True)

    plt.tight_layout()
    path = os.path.join(output_dir, 'chart4_boxplot.png')
    plt.savefig(path, dpi=180, bbox_inches='tight', facecolor='#FAFAFA')
    plt.close()
    print(f"저장: {path}")


# ── 통계 요약 출력 ────────────────────────────────────────────────
def print_summary(data):
    by_sev = defaultdict(list)
    for d in data:
        by_sev[d['severity']].append(d)

    print(f"\n{'='*60}")
    print(f"  총 참여자: {len(data)}명")
    print(f"{'='*60}")
    print(f"  {'범주':<12} {'인원':>5}  {'평균어절':>8}  {'MATTR':>7}  {'총발화':>7}")
    print(f"  {'-'*50}")
    for sev in SEV_ORDER:
        group = by_sev[sev]
        if not group:
            continue
        avg_w = np.mean([d['avg_words'] for d in group])
        avg_t = np.mean([d['mattr'] for d in group])
        total_u = sum(d['n_utts'] for d in group)
        print(f"  {sev:<12} {len(group):>5}명  {avg_w:>7.2f}개  {avg_t:>6.3f}  {total_u:>7}개")
    print(f"{'='*60}\n")


# ── 메인 ─────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pwa_dir',    required=True)
    parser.add_argument('--output_dir', default='.')
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    print("데이터 수집 중...")
    data = collect_data(args.pwa_dir)
    print(f"참여자 수: {len(data)}명")

    print_summary(data)

    print("차트 생성 중...")
    plot_gender(data, args.output_dir)
    plot_avg_words(data, args.output_dir)
    plot_mattr(data, args.output_dir)
    plot_boxplot(data, args.output_dir)

    print("\n완료. 생성된 차트:")
    print("  chart1_gender.png    — 성별 분포")
    print("  chart2_avg_words.png — 평균 어절 수")
    print("  chart3_mattr.png     — MATTR 어휘 다양성 (발화 길이 보정)")
    print("  chart4_boxplot.png   — 발화 길이 분포")


if __name__ == '__main__':
    main()