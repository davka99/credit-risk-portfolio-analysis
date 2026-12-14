"""How much do the headline results depend on the random seed?

The published figures come from one simulated portfolio (seed 990903). This script
re-runs the same simulation with other seeds and records the headline results, so the
README can separate results that hold for almost every portfolio drawn from the same
assumptions from results that are luck of one draw.

    python -m src.seed_sensitivity            # 200 seeds, about 15 seconds
    python -m src.seed_sensitivity --seeds 50

Writes reports/seed_sensitivity.csv (one row per seed) and prints a summary.
It is not part of ``src.pipeline`` or the test suite because it re-simulates the portfolio once per seed.
"""
import argparse

import pandas as pd

from src import pipeline
from src.segment_rolls import homogeneity_test, segment_roll_rates


def headline(seed):
    """Headline results for one simulated portfolio."""
    original = pipeline.SEED
    pipeline.SEED = seed
    try:
        accounts, snapshots = pipeline.generate()
    finally:
        pipeline.SEED = original
    monthly, segments, _, latest = pipeline.analyze(accounts, snapshots)
    seg = segments.set_index(segments.segment.astype(str))
    loss = seg.ecl / seg.ecl.sum() * 100
    exposure = seg.exposure / seg.exposure.sum() * 100
    delinquent = seg.delinquent_ead / seg.delinquent_ead.sum() * 100
    test = homogeneity_test(segment_roll_rates(accounts, snapshots)).set_index('from_bucket')
    return {
        'seed': seed,
        'dq30_dec_pct': monthly.dq30_pct.iloc[-1],
        'loss_share_prime': loss['Prime'],
        'loss_share_near_prime': loss['Near-prime'],
        'loss_share_subprime': loss['Subprime'],
        'exposure_share_near_prime': exposure['Near-prime'],
        'exposure_share_subprime': exposure['Subprime'],
        'dq30_share_near_prime': delinquent['Near-prime'],
        'dq30_share_subprime': delinquent['Subprime'],
        'defaulted_share_of_loss': latest.loc[latest.dpd >= 90, 'ecl_12m_illustrative'].sum()
        / latest.ecl_12m_illustrative.sum() * 100,
        'p_30_59': test.loc['30-59', 'p_value'],
        'p_60_89': test.loc['60-89', 'p_value'],
    }


def summarize(results):
    """Median, 2.5th and 97.5th percentile per result, plus shares of seeds."""
    numeric = results.drop(columns='seed')
    summary = numeric.quantile([.025, .5, .975]).T
    summary.columns = ['p2_5', 'median', 'p97_5']
    extra = pd.DataFrame({
        'share_of_seeds': [
            (results.loss_share_near_prime > results.loss_share_subprime).mean(),
            (results.dq30_share_near_prime > results.dq30_share_subprime).mean(),
            (results.p_30_59 < .05).mean(),
            (results.p_60_89 < .05).mean(),
        ]
    }, index=['near_prime_loss_share_above_subprime',
              'near_prime_dq30_share_above_subprime', 'p_30_59_below_5pct',
              'p_60_89_below_5pct'])
    return summary, extra


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--seeds', type=int, default=200)
    args = parser.parse_args(argv)
    results = pd.DataFrame([headline(seed) for seed in range(1, args.seeds + 1)])
    results.to_csv(pipeline.REPORTS / 'seed_sensitivity.csv', index=False)
    summary, extra = summarize(results)
    with pd.option_context('display.float_format', '{:.3f}'.format):
        print(summary)
        print(extra)
    published = headline(pipeline.SEED)
    print('Published seed', pipeline.SEED, {k: round(v, 3) for k, v in published.items()
                                            if k != 'seed'})
    return results


if __name__ == '__main__':
    main()
