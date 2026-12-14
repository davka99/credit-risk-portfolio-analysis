"""README figures.

1. Share of exposure vs share of the loss proxy per risk segment
   (reports/segment_kpis.csv -> assets/loss_vs_exposure_by_segment.png).
2. Cure and roll rates per risk segment with 95 % intervals
   (reports/segment_roll_rates.csv -> assets/roll_rates_by_segment.png).

The CSV files are written by ``python -m src.pipeline``. Needs matplotlib, which is not
in requirements.txt because the pipeline and the tests do not use it:

    python -m pip install matplotlib
    python -m src.readme_figures
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'reports' / 'segment_kpis.csv'
OUT = ROOT / 'assets' / 'loss_vs_exposure_by_segment.png'
ROLL_SOURCE = ROOT / 'reports' / 'segment_roll_rates.csv'
ROLL_OUT = ROOT / 'assets' / 'roll_rates_by_segment.png'
SEGMENT_COLORS = {'Prime': '#182B42', 'Near-prime': '#316B9B', 'Subprime': '#D38B52'}

INK = '#182B42'
MUTED = '#64748B'
EXPOSURE_COLOR = '#A9B8C8'
LOSS_COLOR = '#182B42'


def shares(segments: pd.DataFrame) -> pd.DataFrame:
    """Share of December exposure and of the illustrative loss proxy, in percent."""
    out = segments[['segment']].copy()
    out['exposure_share'] = segments.exposure / segments.exposure.sum() * 100
    out['loss_share'] = segments.ecl / segments.ecl.sum() * 100
    return out.reset_index(drop=True)


def set_rate(segment: str, bucket: str, outcome: str) -> float:
    """Probability set in the simulation for one segment, starting bucket and outcome."""
    from src.pipeline import TRANSITIONS

    t = TRANSITIONS[segment]
    roll = t['roll_30_60'] if bucket == '30-59' else t['roll_60_90']
    return {'cure': t['cure'], 'roll': roll, 'stay': 1 - t['cure'] - roll}[outcome]


def roll_figure() -> None:
    """Dot-and-interval chart: monthly cure and roll rates per segment and bucket."""
    import matplotlib

    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    rates = pd.read_csv(ROLL_SOURCE)
    segments = list(SEGMENT_COLORS)
    outcomes = [('cure', 'Cures (back to current)'), ('roll', 'Rolls one bucket worse')]
    panels = [('30-59', 'From 30–59 DPD'), ('60-89', 'From 60–89 DPD (roll = default)')]

    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.6), dpi=200, sharey=True)
    positions, labels = [], []
    y = 0
    for _, outcome_label in outcomes:
        for segment in segments:
            positions.append(y)
            labels.append(segment)
            y -= 1
        y -= .8
    for ax, (bucket, title) in zip(axes, panels):
        i = 0
        for outcome, outcome_label in outcomes:
            for segment in segments:
                row = rates[(rates.from_bucket == bucket) & (rates.segment == segment)
                            & (rates.outcome == outcome)].iloc[0]
                pos = positions[i]
                color = SEGMENT_COLORS[segment]
                ax.plot([row.ci95_low * 100, row.ci95_high * 100], [pos, pos], color=color,
                        linewidth=2, solid_capstyle='round')
                ax.plot(row.rate * 100, pos, 'o', color=color, markersize=7,
                        markeredgecolor='white', markeredgewidth=1.2)
                ax.plot(set_rate(segment, bucket, outcome) * 100, pos, 'D', markersize=6,
                        markerfacecolor='white', markeredgecolor=MUTED, markeredgewidth=1.3)
                ax.text(row.ci95_high * 100 + 1.2, pos, f'{row.rate * 100:.0f} %', va='center',
                        fontsize=8.5, color=INK)
                i += 1
        ax.set_title(title, loc='left', fontsize=10, color=INK, fontweight='bold')
        ax.set_xlim(0, 65)
        ax.set_xlabel('Share of month pairs (%)', color=MUTED, fontsize=9)
        ax.tick_params(axis='x', colors=MUTED, labelsize=9)
        ax.tick_params(axis='y', length=0)
        ax.grid(axis='x', color='#E5EAF0', linewidth=.8)
        ax.set_axisbelow(True)
        for side in ('top', 'right', 'left'):
            ax.spines[side].set_visible(False)
        ax.spines['bottom'].set_color('#CBD5E1')
    axes[0].set_yticks(positions, labels, fontsize=9.5, color=INK)
    for k, (_, outcome_label) in enumerate(outcomes):
        top = positions[k * len(segments)]
        axes[0].text(-.02, top + .9, outcome_label, transform=axes[0].get_yaxis_transform(),
                     ha='right', fontsize=9, color=MUTED, fontstyle='italic')
    handles = [
        Line2D([], [], color=INK, marker='o', linewidth=2, markersize=6,
               label='Observed rate with 95 % interval'),
        Line2D([], [], linestyle='none', marker='D', markersize=6, markerfacecolor='white',
               markeredgecolor=MUTED, label='Probability set in the simulation'),
    ]
    fig.legend(handles=handles, loc='upper left', bbox_to_anchor=(.01, .895), ncol=2,
               frameon=False, fontsize=9)
    fig.suptitle('Prime cures about twice as often from 30–59 DPD; at 60–89 the intervals are wide',
                 x=.02, ha='left', fontsize=12.5, fontweight='bold', color=INK)
    fig.text(.02, .905, 'Synthetic portfolio, monthly transitions January–December 2025, '
             'account-weighted.', ha='left', fontsize=9, color=MUTED)
    fig.subplots_adjust(left=.17, right=.98, top=.74, bottom=.12, wspace=.1)
    ROLL_OUT.parent.mkdir(exist_ok=True)
    fig.savefig(ROLL_OUT, facecolor='white')
    print(f'Wrote {ROLL_OUT}')


def main() -> None:
    import matplotlib

    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    data = shares(pd.read_csv(SOURCE))
    order = ['Subprime', 'Near-prime', 'Prime']  # top to bottom
    data = data.set_index('segment').loc[order[::-1]].reset_index()

    fig, ax = plt.subplots(figsize=(8.4, 3.9), dpi=200)
    y = range(len(data))
    height = .36
    ax.barh([i + height / 2 for i in y], data.exposure_share, height=height - .04,
            color=EXPOSURE_COLOR, label='Share of exposure')
    ax.barh([i - height / 2 for i in y], data.loss_share, height=height - .04,
            color=LOSS_COLOR, label='Share of loss proxy')
    for i, row in data.iterrows():
        ax.text(row.exposure_share + .8, i + height / 2, f'{row.exposure_share:.0f} %',
                va='center', fontsize=9, color=MUTED)
        ax.text(row.loss_share + .8, i - height / 2, f'{row.loss_share:.0f} %',
                va='center', fontsize=9, color=INK, fontweight='bold')

    ax.set_yticks(list(y), data.segment, fontsize=10, color=INK)
    ax.set_xlim(0, 60)
    ax.set_xlabel('Share of the December 2025 portfolio (%)', color=MUTED, fontsize=9)
    ax.tick_params(axis='x', colors=MUTED, labelsize=9)
    ax.tick_params(axis='y', length=0)
    ax.grid(axis='x', color='#E5EAF0', linewidth=.8)
    ax.set_axisbelow(True)
    for side in ('top', 'right', 'left'):
        ax.spines[side].set_visible(False)
    ax.spines['bottom'].set_color('#CBD5E1')
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, fontsize=9,
              borderaxespad=.2, handlelength=1.2)

    fig.suptitle('Near-prime and Subprime carry 82 % of the expected loss on half the exposure',
                 x=.02, ha='left', fontsize=12.5, fontweight='bold', color=INK)
    fig.text(.02, .875, 'Synthetic portfolio, December 2025. Loss proxy = balance × PD × LGD.',
             ha='left', fontsize=9, color=MUTED)
    fig.tight_layout(rect=(0, 0, 1, .93))
    OUT.parent.mkdir(exist_ok=True)
    fig.savefig(OUT, facecolor='white')
    print(f'Wrote {OUT}')
    roll_figure()


if __name__ == '__main__':
    main()
