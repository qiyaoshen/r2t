"""对固定六份 Q3 合成数据报告做逐样本公开区间裁剪对照。

从项目根目录用项目 Python 运行。无数据库访问，无随机抽样；不修改原报告。
SUM 复用现有 compare_report；COUNT 的上界由公开订单容量和每单明细上限推导。
所有输出保留；真值只用于验证与误差统计，不参与裁剪上界的选择。
"""
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

STUDY = Path(__file__).resolve().parent
ROOT = STUDY.parent.parent
sys.path.insert(0, str(ROOT))
from r2t.core.mechanism import clip_to_public_range
from r2t.experiments.metrics import summarize_errors
from r2t.queries.q3.domain import Q3PublicBounds, q3_answer_upper_bound
from r2t.queries.q3.postprocessing import compare_report


def stats(answers, truth):
    errors = np.abs(np.asarray(answers) - truth) / truth
    return {**summarize_errors(answers, truth),
            'p95_relative_error': float(np.quantile(errors, .95, method='linear')),
            'max_relative_error': float(errors.max()),
            'above_100_count': int(np.sum(errors > 1)),
            'above_1000_count': int(np.sum(errors > 10))}


def compare_source(record):
    path = ROOT / record['report']
    original = path.read_bytes()
    assert sha256(original).hexdigest() == record['sha256']
    report = json.loads(original)
    assert report['query_id'] == 'q3' and report['query_variant'] == 'unfiltered'
    assert report['scale_factor'] == '0.125' and report['postprocessing'] == 'none'
    saved = report['public_bounds']
    bounds = Q3PublicBounds(saved['max_orders'], saved['max_lines_per_order'],
                           Decimal(saved['max_line_contribution']))
    aggregation = report['aggregation']
    # 当前 PK-FK 连接不复制明细：总行数 <= 全库订单容量 × 每单行数上限。
    # 这是答案上界的独立论证，不是把“敏感度”直接当作答案上界。
    upper = (q3_answer_upper_bound(bounds) if aggregation == 'sum'
             else bounds.max_orders * bounds.max_lines_per_order)
    assert report['unit_scale'] == (10000 if aggregation == 'sum' else 1)
    truth = report['true_units']
    assert 0 < truth <= upper
    existing = compare_report(report) if aggregation == 'sum' else None
    comparisons = []
    for index, experiment in enumerate(report['experiments']):
        raw = experiment['answers_units']
        assert summarize_errors(raw, truth) == experiment['summary']
        clipped = [clip_to_public_range(answer, upper) for answer in raw]
        assert len(raw) == len(clipped) == 200
        # 区间包含真值时，投影到该区间不能增大任一输出的绝对误差。
        assert all(0 <= after <= upper and abs(after-truth) <= abs(before-truth)
                   for before, after in zip(raw, clipped, strict=True))
        assert all(after == min(max(before, 0), upper)
                   for before, after in zip(raw, clipped, strict=True))
        if existing is not None:
            assert existing['answer_upper_bound_units'] == upper
            assert existing['comparisons'][index]['clipped_answers_units'] == clipped
        comparisons.append({'epsilon': experiment['epsilon'],
                            'changed_count': sum(a != b for a, b in zip(raw, clipped, strict=True)),
                            'raw_answers_units': raw, 'clipped_answers_units': clipped,
                            'raw': stats(raw, truth), 'clipped': stats(clipped, truth)})
    assert path.read_bytes() == original
    return {'source_report': record['report'], 'source_sha256': record['sha256'],
            'round': record['round'], 'aggregation': aggregation, 'public_bounds': saved,
            'unit_scale': report['unit_scale'], 'answer_upper_bound_units': upper,
            'true_units': truth, 'comparisons': comparisons}


def main():
    manifest = json.loads((STUDY / 'manifest.json').read_text())
    # 防止代码版本悄然变化后仍把结果称为原实验的同版本对照。
    for filename, digest in manifest['source_sha256'].items():
        assert sha256((ROOT / filename).read_bytes()).hexdigest() == digest, filename
    assert len(manifest['runs']) == 6
    paired = [compare_source(record) for record in manifest['runs']]
    result = {'analysis_date': '2026-11-26', 'verified_outputs': 9600,
              'design': 'Paired postprocessing of six manifest-listed reports; no outputs excluded or noise resampled',
              'method': 'clip to [0, public answer upper bound]; original R2T remains the baseline',
              'groups': {}}
    verified = 0
    for aggregation in ('sum', 'count'):
        group = [p for p in paired if p['aggregation'] == aggregation]
        assert len(group) == 3
        base = group[0]
        assert all(p['true_units'] == base['true_units'] and
                   p['answer_upper_bound_units'] == base['answer_upper_bound_units'] for p in group)
        budgets = []
        for i, entry in enumerate(base['comparisons']):
            assert all(p['comparisons'][i]['epsilon'] == entry['epsilon'] for p in group)
            raw = [x for p in group for x in p['comparisons'][i]['raw_answers_units']]
            clipped = [x for p in group for x in p['comparisons'][i]['clipped_answers_units']]
            assert len(raw) == len(clipped) == 600
            verified += len(raw)
            budgets.append({'epsilon': entry['epsilon'], 'n': len(raw),
                            'changed_count': sum(p['comparisons'][i]['changed_count'] for p in group),
                            'raw': stats(raw, base['true_units']), 'clipped': stats(clipped, base['true_units']),
                            'round_mean_errors': [{'round': p['round'],
                               'raw': p['comparisons'][i]['raw']['mean_relative_error'],
                               'clipped': p['comparisons'][i]['clipped']['mean_relative_error']} for p in group]})
        result['groups'][aggregation] = {
            'true_units': base['true_units'], 'unit_scale': base['unit_scale'],
            'public_upper_units': base['answer_upper_bound_units'], 'budgets': budgets}
    assert verified == result['verified_outputs']
    for filename, payload in [('public_clipping_pairs.json', paired), ('public_clipping_summary.json', result)]:
        (STUDY / filename).write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    print('Verified 9600 paired outputs; no absolute error increased; SUM matches existing comparison.')
    for aggregation, group in result['groups'].items():
        print(aggregation.upper(), 'upper in original units:', group['public_upper_units'] / group['unit_scale'])
        for b in group['budgets']:
            a, c = b['raw'], b['clipped']
            print(f"eps={b['epsilon']:g} changed={b['changed_count']}/600 "
                  f"mean={a['mean_relative_error']:.4%}->{c['mean_relative_error']:.4%} "
                  f"median={a['median_relative_error']:.4%}->{c['median_relative_error']:.4%} "
                  f">100%={a['above_100_count']}->{c['above_100_count']}")
            if b['epsilon'] == .8:
                print('eps .8 detail:', json.dumps(b))


if __name__ == '__main__':
    main()
