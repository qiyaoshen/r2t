"""Replay saved synthetic-data experiments and attribute outputs to candidates.

Run with project Python from the project root. This archived diagnostic calls
the existing candidate mechanism; it does not query MySQL or alter R2T.
SUM values remain in the report's integer money units (divide by unit_scale).
The >100% error label is descriptive and NEVER filters the mechanism's inputs.
"""
from collections import Counter
import hashlib
import json
from math import log
from pathlib import Path
import sys

import numpy as np

study = Path(__file__).resolve().parent
root = study.parent.parent
sys.path.insert(0, str(root))
from r2t.core.mechanism import privatize_candidate


class RecordingNoise:
    """Pass through each RNG call unchanged, retaining the sampled noise."""

    def __init__(self, rng):
        self.rng = rng
        self.noise = None
        self.scale = None

    def laplace(self, loc, scale):
        self.scale = scale
        self.noise = self.rng.laplace(loc=loc, scale=scale)
        return self.noise


def replay_report(report, record):
    children = np.random.SeedSequence(report['seed_entropy']).spawn(len(report['experiments']))
    thresholds = report['thresholds_units']
    values = report['truncated_values_units']
    m = len(thresholds)
    for experiment, child in zip(report['experiments'], children, strict=True):
        assert list(child.spawn_key) == experiment['spawn_key']
        rng = RecordingNoise(np.random.default_rng(child))
        for run_index, saved in enumerate(experiment['answers_units'], 1):
            best, winner = 0.0, None
            for j, (tau, q) in enumerate(zip(thresholds, values, strict=True), 1):
                candidate = privatize_candidate(q, tau, m, experiment['epsilon'], report['beta'], rng)
                shift = rng.scale * log(m / report['beta'])
                assert candidate == float(q + rng.noise - shift)
                if candidate > best:  # Same tie rule as max(previous, candidate).
                    best = candidate
                    winner = {'j': j, 'tau_units': tau, 'truncated_units': q,
                              'scale_units': rng.scale, 'noise_units': float(rng.noise),
                              'shift_units': shift, 'noise_minus_shift_units': float(rng.noise - shift),
                              'noise_in_scales': float(rng.noise / rng.scale),
                              'shift_in_scales': shift / rng.scale}
            assert best == saved, (record['report'], experiment['epsilon'], run_index)
            yield {'report': record['report'], 'round': record['round'],
                   'aggregation': report['aggregation'], 'epsilon': experiment['epsilon'],
                   'run_index_1based': run_index, 'true_units': report['true_units'],
                   'unit_scale': report['unit_scale'], 'answer_units': best,
                   'relative_error': abs(best - report['true_units']) / report['true_units'],
                   'winner': winner}


def summarize(rows):
    extreme = [r for r in rows if r['relative_error'] > 1]
    histogram = lambda subset: dict(sorted(Counter(str(r['winner']['j']) if r['winner'] else 'zero'
                                                  for r in subset).items(), key=lambda x: int(x[0]) if x[0] != 'zero' else 0))
    worst = max(rows, key=lambda r: r['relative_error'])
    total_error = sum(r['relative_error'] for r in rows)
    return {'n': len(rows), 'extreme_count': len(extreme), 'extreme_fraction': len(extreme) / len(rows),
            'winner_j_histogram': histogram(rows), 'extreme_winner_j_histogram': histogram(extreme),
            'worst': worst, 'largest_error_share': worst['relative_error'] / total_error,
            'extreme_error_share': sum(r['relative_error'] for r in extreme) / total_error}


def main():
    manifest = json.loads((study / 'manifest.json').read_text())
    assert len(manifest['runs']) == 6
    for filename, digest in manifest['source_sha256'].items():
        assert hashlib.sha256((root / filename).read_bytes()).hexdigest() == digest, filename
    rows = []
    for record in manifest['runs']:
        path = root / record['report']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == record['sha256']
        report = json.loads(path.read_text())
        assert report['numpy_version'] == np.__version__
        rows.extend(replay_report(report, record))
    assert len(rows) == 9600
    summary = {'analysis_date': '2026-11-26', 'verified_outputs': len(rows),
               'method': 'Recorded unchanged RNG draws through existing privatize_candidate; every final max equals saved output exactly',
               'scope': 'Internal synthetic-data diagnostics only; no change to algorithm or query',
               'extreme_definition': 'abs(answer - truth) / truth > 1; all outputs retained',
               'groups': {}}
    for aggregation in ('sum', 'count'):
        group = [r for r in rows if r['aggregation'] == aggregation]
        summary['groups'][aggregation] = {'all_epsilons': summarize(group), 'by_epsilon': {
            str(e): summarize([r for r in group if r['epsilon'] == e]) for e in sorted({r['epsilon'] for r in group})}}
    # Separate derived artifacts leave all original reports and earlier summaries intact.
    for name, payload in [('tail_winners.json', rows), ('tail_summary.json', summary)]:
        (study / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    print('Verified 9600/9600 saved outputs exactly.')
    for aggregation, group in summary['groups'].items():
        print(aggregation, 'all budgets', group['all_epsilons']['extreme_count'],
              group['all_epsilons']['extreme_winner_j_histogram'])
        print(aggregation, 'epsilon=0.8', json.dumps(group['by_epsilon']['0.8'], ensure_ascii=False))


if __name__ == '__main__':
    main()
