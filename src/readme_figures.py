"""README figures.

1. Share of exposure vs share of the loss proxy per risk segment: reads
   reports/segment_kpis.csv and writes assets/loss_vs_exposure_by_segment.png.
2. Cumulative share of loans in default (Kaplan-Meier) per segment: reads
   reports/survival_km.csv and writes assets/time_to_default_by_segment.png.

Both inputs are written by ``python -m src.pipeline``. Needs matplotlib, which is not in
requirements.txt because the pipeline and the tests do not use it:

    python -m pip install matplotlib
    python -m src.readme_figures
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'reports' / 'segment_kpis.csv'
OUT = ROOT / 'assets' / 'loss_vs_exposure_by_segment.png'
SURVIVAL_SOURCE = ROOT / 'reports' / 'survival_km.csv'
SURVIVAL_OUT = ROOT / 'assets' / 'time_to_default_by_segment.png'
# Same segment colors as the HTML dashboard; line style is a second cue besides color.
SEGMENT_STYLE = {
    'Prime': ('#182B42', 'solid'),
    'Near-prime': ('#316B9B', 'dashed'),
    'Subprime': ('#D38B52', 'dashdot'),
}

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


def main() -> None:
    import matplotlib

    matplotlib.use('Agg')
    loss_vs_exposure_figure()
    time_to_default_figure()


def time_to_default_figure() -> None:
    """Kaplan-Meier cumulative default share per segment, with 95% bands."""
    import matplotlib.pyplot as plt

    km = pd.read_csv(SURVIVAL_SOURCE)
    fig, ax = plt.subplots(figsize=(8.4, 4.2), dpi=200)
    for segment, (color, style) in SEGMENT_STYLE.items():
        part = km[km.segment == segment]
        # Repeat the last month so that the final step (events in December) is visible.
        part = pd.concat([part, part.iloc[[-1]].assign(month=12.5)], ignore_index=True)
        x = part.month.to_numpy()
        ax.fill_between(x, part.cum_default_ci_low * 100, part.cum_default_ci_high * 100,
                        step='post', color=color, alpha=.12, linewidth=0)
        ax.step(x, part.cum_default * 100, where='post', color=color, linestyle=style,
                linewidth=2)
        end = part.iloc[-1]
        ax.text(12.65, end.cum_default * 100,
                f'{segment} {end.cum_default * 100:.1f} %\n'
                f'({end.cum_default_ci_low * 100:.1f}–{end.cum_default_ci_high * 100:.1f})',
                va='center', fontsize=8.5, color=INK, linespacing=1.1)

    ax.set_xlim(0, 12.5)
    ax.set_ylim(0, 17)
    ax.set_xticks(range(0, 13), ['Start'] + [str(m) for m in range(1, 13)])
    ax.set_xlabel('Month-end in 2025 (1 = January)', color=MUTED, fontsize=9)
    ax.set_ylabel('Loans at 90+ DPD (%)', color=MUTED, fontsize=9)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis='y', color='#E5EAF0', linewidth=.8)
    ax.set_axisbelow(True)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    for side in ('left', 'bottom'):
        ax.spines[side].set_color('#CBD5E1')

    fig.suptitle('Subprime defaults fastest, but its gap to Near-prime is within the noise',
                 x=.02, ha='left', fontsize=12.5, fontweight='bold', color=INK)
    fig.text(.02, .895, 'Synthetic portfolio, 2025. Kaplan–Meier cumulative share of loans '
             'reaching 90+ DPD, shaded: 95% confidence band.',
             ha='left', fontsize=9, color=MUTED)
    fig.tight_layout(rect=(0, 0, .85, .93))
    SURVIVAL_OUT.parent.mkdir(exist_ok=True)
    fig.savefig(SURVIVAL_OUT, facecolor='white')
    plt.close(fig)
    print(f'Wrote {SURVIVAL_OUT}')


def loss_vs_exposure_figure() -> None:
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

    fig.suptitle('Near-prime carries the largest share of the expected loss',
                 x=.02, ha='left', fontsize=12.5, fontweight='bold', color=INK)
    fig.text(.02, .875, 'Synthetic portfolio, December 2025. Loss proxy = balance × PD × LGD.',
             ha='left', fontsize=9, color=MUTED)
    fig.tight_layout(rect=(0, 0, 1, .93))
    OUT.parent.mkdir(exist_ok=True)
    fig.savefig(OUT, facecolor='white')
    plt.close(fig)
    print(f'Wrote {OUT}')


if __name__ == '__main__':
    main()
