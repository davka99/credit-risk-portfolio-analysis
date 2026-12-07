"""README figures.

1. Share of exposure vs share of the loss proxy per risk segment
   (reports/segment_kpis.csv -> assets/loss_vs_exposure_by_segment.png).
2. Vintage curves and the 12-month default rate per vintage
   (reports/vintage_curves.csv, vintage_mob12.csv, vintage_test.csv
   -> assets/vintage_curves.png).

The inputs are written by ``python -m src.pipeline``. Needs matplotlib, which is not in
requirements.txt because the pipeline and the tests do not use it:

    python -m pip install matplotlib
    python -m src.readme_figures
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'reports' / 'segment_kpis.csv'
OUT = ROOT / 'assets' / 'loss_vs_exposure_by_segment.png'
VINTAGE_SOURCE = ROOT / 'reports' / 'vintage_curves.csv'
VINTAGE_MOB12 = ROOT / 'reports' / 'vintage_mob12.csv'
VINTAGE_TEST = ROOT / 'reports' / 'vintage_test.csv'
VINTAGE_OUT = ROOT / 'assets' / 'vintage_curves.png'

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


def vintage_colors(vintages):
    """One hue from light (newest vintage) to dark (oldest), so age reads as lightness."""
    from matplotlib.colors import LinearSegmentedColormap

    ramp = LinearSegmentedColormap.from_list('age', ['#8FA3B8', '#316B9B', INK])
    ordered = sorted(vintages)
    steps = len(ordered) - 1 or 1
    return {v: ramp(1 - i / steps) for i, v in enumerate(ordered)}


def vintage_figure() -> None:
    import matplotlib.pyplot as plt

    curves = pd.read_csv(VINTAGE_SOURCE)
    mob12 = pd.read_csv(VINTAGE_MOB12)
    test = pd.read_csv(VINTAGE_TEST).iloc[0]
    colors = vintage_colors(curves.vintage.unique())
    # Direct labels for the oldest, the newest and the highest curve; the legend names all.
    last = curves.sort_values('months_on_book').groupby('vintage').last()
    labelled = {curves.vintage.min(), curves.vintage.max(), last.cum_default_rate.idxmax()}

    fig, (left, right) = plt.subplots(
        1, 2, figsize=(10.4, 4.3), dpi=200, gridspec_kw={'width_ratios': [1.55, 1]}
    )
    for vintage, frame in curves.groupby('vintage'):
        left.plot(frame.months_on_book, frame.cum_default_rate * 100, color=colors[vintage],
                  linewidth=1.8, label=vintage)
        end = frame.iloc[-1]
        if vintage in labelled:
            left.text(end.months_on_book + .6, end.cum_default_rate * 100, vintage,
                      va='center', fontsize=8.5, color=INK)
    left.set_xlabel('Months on book', color=MUTED, fontsize=9)
    left.set_ylabel('Loans that reached 90+ DPD (%)', color=MUTED, fontsize=9)
    left.set_xlim(0, curves.months_on_book.max() + 5)
    left.set_ylim(0, None)
    left.legend(title='Origination quarter', title_fontsize=8, fontsize=8, frameon=False,
                loc='upper left', ncol=2, handlelength=1.4)

    y = range(len(mob12))
    rate = mob12.cum_default_rate * 100
    right.hlines(list(y), mob12.ci95_low * 100, mob12.ci95_high * 100, color='#D5DEE8',
                 linewidth=2.4)
    right.scatter(rate, list(y), color=[colors[v] for v in mob12.vintage], s=42, zorder=3,
                  edgecolor='white', linewidth=1.5)
    right.axvline(test.pooled_rate * 100, color=MUTED, linewidth=1, linestyle='--')
    right.text(test.pooled_rate * 100 + .2, -.75,
               f'All vintages {test.pooled_rate * 100:.1f} %', fontsize=8, color=MUTED)
    right.set_yticks(list(y), mob12.vintage, fontsize=9, color=INK)
    right.set_ylim(len(mob12) - .5, -1)
    right.set_xlim(0, None)
    right.set_xlabel('Default rate at 12 months on book (%), 95% CI', color=MUTED, fontsize=9)
    right.tick_params(axis='y', length=0)

    from matplotlib.ticker import FormatStrFormatter, MultipleLocator

    left.yaxis.set_major_locator(MultipleLocator(5))
    left.yaxis.set_major_formatter(FormatStrFormatter('%.0f'))
    for ax in (left, right):
        ax.tick_params(colors=MUTED, labelsize=9)
        ax.grid(axis='x' if ax is right else 'y', color='#E5EAF0', linewidth=.8)
        ax.set_axisbelow(True)
        for side in ('top', 'right'):
            ax.spines[side].set_visible(False)
        ax.spines['left'].set_color('#CBD5E1')
        ax.spines['bottom'].set_color('#CBD5E1')
    right.spines['left'].set_visible(False)

    fig.suptitle('No origination quarter defaults more than sampling noise explains',
                 x=.02, ha='left', fontsize=12.5, fontweight='bold', color=INK)
    fig.text(.02, .885,
             'Synthetic portfolio, loans originated 2023-2024, followed to December 2025. '
             f'Test across vintages at 12 months: chi-square({int(test.df)}) = '
             f'{test.chi2:.1f}, p = {test.p_value:.2f}.',
             ha='left', fontsize=9, color=MUTED)
    fig.tight_layout(rect=(0, 0, 1, .9))
    fig.savefig(VINTAGE_OUT, facecolor='white')
    plt.close(fig)
    print(f'Wrote {VINTAGE_OUT}')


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

    fig.suptitle('Near-prime carries the largest share of the expected loss',
                 x=.02, ha='left', fontsize=12.5, fontweight='bold', color=INK)
    fig.text(.02, .875, 'Synthetic portfolio, December 2025. Loss proxy = balance × PD × LGD.',
             ha='left', fontsize=9, color=MUTED)
    fig.tight_layout(rect=(0, 0, 1, .93))
    OUT.parent.mkdir(exist_ok=True)
    fig.savefig(OUT, facecolor='white')
    plt.close(fig)
    print(f'Wrote {OUT}')
    vintage_figure()


if __name__ == '__main__':
    main()
