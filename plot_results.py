"""
S1 / S2 / S4 비교 결과 시각화
- y축 범위를 최솟값 근처부터 시작해 작은 차이도 잘 보이게 설정
- 출력: chart_results.png  (포스터 삽입용, 고해상도)
"""

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
from matplotlib import font_manager as fm

# ── 한글 폰트 ──────────────────────────────────────────────────────
def set_korean_font():
    candidates = ['AppleGothic', 'Apple SD Gothic Neo', 'NanumGothic', 'Malgun Gothic']
    available = {f.name for f in fm.fontManager.ttflist}
    for name in candidates:
        if name in available:
            plt.rcParams['font.family'] = name
            break
    plt.rcParams['axes.unicode_minus'] = False

set_korean_font()

# ── 데이터 ─────────────────────────────────────────────────────────
systems = ['S1\nT5 uncond.', 'S2\nT5 severity★', 'S4\nGemma few-shot']
chrf      = [51.13, 51.84, 40.20]
rouge_l   = [69.06, 69.39, 60.93]
bertscore = [94.43, 94.35, 93.02]

metrics = [
    ('ChrF',      chrf,      (38, 56),  '#2E86AB'),
    ('ROUGE-L',   rouge_l,   (58, 73),  '#A23B72'),
    ('BERTScore', bertscore, (91, 96),  '#F18F01'),
]

# ── 색상 ───────────────────────────────────────────────────────────
COLORS = ['#5B9BD5', '#C0392B', '#95A5A6']   # S1: blue, S2: red, S4: gray
EDGE   = ['#2E75B6', '#922B21', '#7F8C8D']

# ── 그래프 ─────────────────────────────────────────────────────────
fig, axes = plt.subplots(1, 3, figsize=(16, 7))
fig.patch.set_facecolor('white')

x      = np.arange(len(systems))
width  = 0.55

for ax, (label, scores, (ymin, ymax), accent) in zip(axes, metrics):
    bars = ax.bar(x, scores, width=width,
                  color=COLORS, edgecolor=EDGE, linewidth=0.8, zorder=3)

    # 값 레이블
    for bar, score in zip(bars, scores):
        ax.text(bar.get_x() + bar.get_width() / 2,
                bar.get_height() + (ymax - ymin) * 0.012,
                f'{score:.2f}',
                ha='center', va='bottom', fontsize=14, fontweight='bold',
                color='#222222')

    # y축 범위 — 작은 차이가 잘 보이도록 최솟값 근처에서 시작
    ax.set_ylim(ymin, ymax)
    ax.yaxis.set_tick_params(labelsize=13)

    # 격자
    ax.yaxis.grid(True, linestyle='--', linewidth=0.6, alpha=0.7, zorder=0)
    ax.set_axisbelow(True)

    # 축 스타일
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['left'].set_color('#CCCCCC')
    ax.spines['bottom'].set_color('#CCCCCC')

    ax.set_xticks(x)
    ax.set_xticklabels(systems, fontsize=15)
    ax.set_title(label, fontsize=18, fontweight='bold', pad=12, color='#1a1a1a')

    # y축 절단 표시 (물결 기호 느낌으로 왼쪽 아래에 표기)
    ax.annotate('※ y축 절단', xy=(0.01, 0.01), xycoords='axes fraction',
                fontsize=11, color='#999999')

# ── 범례 ──────────────────────────────────────────────────────────
patches = [
    mpatches.Patch(color=COLORS[0], label='S1  T5 unconditioned'),
    mpatches.Patch(color=COLORS[1], label='S2  T5 severity-conditioned ★'),
    mpatches.Patch(color=COLORS[2], label='S4  Gemma 2B few-shot'),
]
fig.legend(handles=patches, loc='lower center', ncol=3,
           fontsize=14, frameon=True, framealpha=0.9,
           edgecolor='#CCCCCC', bbox_to_anchor=(0.5, -0.02))

fig.suptitle('시스템별 발화 복원 성능 비교  (Test set, n=264)',
             fontsize=20, fontweight='bold', y=1.03, color='#1a1a1a')

plt.tight_layout(rect=[0, 0.09, 1, 0.95])
plt.savefig('chart_results.png', dpi=200, bbox_inches='tight',
            facecolor='white', edgecolor='none')
print('저장 완료: chart_results.png')