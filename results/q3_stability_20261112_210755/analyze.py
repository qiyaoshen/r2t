"""Recompute this study from manifest-listed raw reports; no database access.

Run from the project root with the project Python and this file's saved path.
All outputs, including extremes, enter every pooled statistic. Relative errors
are fractions in summary.json and percentages in the report and figures.
"""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

study = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
root = study.parent.parent
sys.path.insert(0, str(root))  # Standalone archived analysis, outside the application package.
from r2t.core.mechanism import privatize_candidates

manifest = json.loads((study / 'manifest.json').read_text())
if len(manifest['runs']) != 6 or any(r['exit_code'] != 0 for r in manifest['runs']):
    raise ValueError('Expected exactly six successful scheduled runs')
for filename, digest in manifest['source_sha256'].items():
    if hashlib.sha256((root / filename).read_bytes()).hexdigest() != digest:
        raise ValueError(f'Source has changed since the study: {filename}')

reports = {'sum': [], 'count': []}
seeds = set()
verified_outputs = 0
for record in manifest['runs']:
    path = root / record['report']
    assert hashlib.sha256(path.read_bytes()).hexdigest() == record['sha256']
    report = json.loads(path.read_text())
    assert report['aggregation'] == record['aggregation']
    assert report['scale_factor'] == '0.125' and report['query_variant'] == 'unfiltered'
    assert report['beta'] == 0.1 and report['num_runs_per_epsilon'] == 200
    assert report['epsilons'] == [0.1, 0.2, 0.4, 0.8, 1.6, 3.2, 6.4, 10.0]
    assert report['postprocessing'] == 'none'
    assert report['seed_entropy'] not in seeds
    seeds.add(report['seed_entropy'])
    sequence = np.random.SeedSequence(report['seed_entropy'])
    children = sequence.spawn(len(report['epsilons']))
    for item, child in zip(report['experiments'], children, strict=True):
        assert item['spawn_key'] == list(child.spawn_key)
        rng = np.random.default_rng(child)
        replay = [privatize_candidates(report['thresholds_units'], report['truncated_values_units'],
                  item['epsilon'], report['beta'], rng) for _ in range(200)]
        answers = np.asarray(item['answers_units'])
        assert answers.shape == (200,) and np.all(np.isfinite(answers)) and np.all(answers >= 0)
        assert np.array_equal(replay, answers)
        errors = np.abs(answers - report['true_units']) / report['true_units']
        s = item['summary']
        assert s['num_runs'] == 200 and s['zero_count'] == int(np.sum(answers == 0))
        assert np.isclose(s['zero_fraction'], np.mean(answers == 0), rtol=0, atol=1e-14)
        assert np.isclose(s['mean_relative_error'], errors.mean(), rtol=1e-12, atol=1e-14)
        assert np.isclose(s['median_relative_error'], np.median(errors), rtol=1e-12, atol=1e-14)
        verified_outputs += len(answers)
    reports[record['aggregation']].append(report)

summary = {'design': manifest['design'], 'verified_outputs': verified_outputs,
           'error_definition': 'abs(answer - true_answer) / true_answer',
           'quantile_method': 'numpy.quantile(method=linear)',
           'tail_thresholds': 'relative error > 1 (100%) and > 10 (1000%); descriptive only, not sample exclusions',
           'groups': {}}
stages = ['domain_check_seconds', 'load_seconds', 'build_lp_inputs_seconds', 'lp_total_seconds']
for aggregation, group in reports.items():
    base = group[0]
    assert len(group) == 3
    for report in group[1:]:
        for key in ('true_units', 'public_bounds', 'sensitivity_units', 'thresholds_units',
                    'truncated_values_units', 'sql_sha256', 'matrix', 'matching_rows',
                    'contributing_customers', 'numpy_version', 'scipy_version', 'python_version'):
            assert report[key] == base[key], key
    item_summary = {'true_units': base['true_units'], 'unit_scale': base['unit_scale'],
                    'candidate_count': len(base['thresholds_units']), 'budgets': [], 'timing': {}}
    for index, epsilon in enumerate(base['epsilons']):
        rounds = []
        all_errors = []
        for round_id, report in enumerate(group, 1):
            answers = np.asarray(report['experiments'][index]['answers_units'])
            errors = np.abs(answers - report['true_units']) / report['true_units']
            all_errors.append(errors)
            rounds.append({'round': round_id, 'median': float(np.median(errors)),
                           'mean': float(errors.mean()), 'above_100_count': int(np.sum(errors > 1)),
                           'above_1000_count': int(np.sum(errors > 10))})
        pooled = np.concatenate(all_errors)
        item_summary['budgets'].append({
            'epsilon': epsilon, 'n': int(pooled.size), 'rounds': rounds,
            'median': float(np.median(pooled)), 'mean': float(pooled.mean()),
            'p95': float(np.quantile(pooled, .95, method='linear')), 'max': float(pooled.max()),
            'above_100_count': int(np.sum(pooled > 1)), 'above_100_fraction': float(np.mean(pooled > 1)),
            'above_1000_count': int(np.sum(pooled > 10)), 'above_1000_fraction': float(np.mean(pooled > 10)),
            'largest_error_share': float(pooled.max() / pooled.sum()) if pooled.sum() else 0,
        })
    for stage in stages:
        values = [r['timing'][stage] for r in group]
        item_summary['timing'][stage] = {'observations': values, 'median': float(np.median(values)),
                                        'min': min(values), 'max': max(values)}
    noise = [sum(e['noise_batch_seconds'] for e in r['experiments']) / 1600 for r in group]
    item_summary['timing']['cached_noise_seconds_per_run'] = {
        'observations': noise, 'median': float(np.median(noise)), 'min': min(noise), 'max': max(noise)}
    summary['groups'][aggregation] = item_summary

(study / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False))

fig, axes = plt.subplots(2, 2, figsize=(11, 7), constrained_layout=True)
for col, aggregation in enumerate(('sum', 'count')):
    budgets = summary['groups'][aggregation]['budgets']
    eps = [b['epsilon'] for b in budgets]
    for row, statistic in enumerate(('median', 'mean')):
        ax = axes[row, col]
        for r in range(3):
            ax.plot(eps, [b['rounds'][r][statistic] * 100 for b in budgets],
                    marker='.', linewidth=1, alpha=.55, label=f'Round {r+1} (n=200)')
        ax.plot(eps, [b[statistic] * 100 for b in budgets], 'k-o', linewidth=1.7, markersize=4,
                label='Pooled (n=600)')
        ax.set(xscale='log', yscale='log', xlabel='Epsilon', ylabel=f'{statistic.title()} relative error (%)',
               title=f'{aggregation.upper()} — {statistic}')
        ax.grid(alpha=.2, which='both')
        ax.set_xticks(eps, [f'{e:g}' for e in eps])
        if row == 0 and col == 0:
            ax.legend(fontsize=8)
fig.suptitle('Q3 unfiltered, SF=0.125, beta=0.1 | all outputs retained', fontsize=13)
fig.savefig(study / 'error_stability.png', dpi=170)
plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), constrained_layout=True)
for ax, aggregation in zip(axes, ('sum', 'count')):
    timing = summary['groups'][aggregation]['timing']
    for idx, stage in enumerate(stages):
        record = timing[stage]
        ax.plot([idx, idx], [record['min'], record['max']], color='black', linewidth=2)
        ax.scatter([idx] * 3, record['observations'], s=38, alpha=.65, label='Observed runs' if idx == 0 else None)
        ax.scatter(idx, record['median'], marker='_', s=180, color='black', label='Median' if idx == 0 else None)
    ax.set_xticks(range(4), ['Domain check', 'SQL + read', 'LP input', 'All LPs'], rotation=15)
    ax.set(yscale='log', ylabel='Seconds (log scale)', title=aggregation.upper())
    ax.grid(axis='y', alpha=.2, which='both')
    ax.legend(fontsize=8)
fig.suptitle('Three sequential process runs | local observations, uncontrolled cache', fontsize=12)
fig.savefig(study / 'timing_observations.png', dpi=170)
plt.close(fig)

lines = ['# Q3 重复实验：误差稳定性与分阶段耗时', '',
         '本轮只补充实验与分析，不修改 SQL、R2T 算法、公开范围、参数或项目模块结构。', '',
         '## 实验设计', '',
         '- SF=0.125，unfiltered；保留连接关系，去除三个业务筛选。保护实体仍为 customer。',
         '- β=0.1；ε 为 0.1、0.2、0.4、0.8、1.6、3.2、6.4、10。',
         '- 顺序固定为 SUM → COUNT，重复三轮；每轮使用新进程、新种子。每个 ε 每轮 200 次，每种聚合每个 ε 合计 600 次。',
         '- 共保留 9,600 个输出，无裁剪、无样本剔除；历史实验不混入本次统计。',
         '- 每个进程重新读取数据、构造 LP、求解全部候选，然后缓存 LP 结果供 1,600 次加噪使用。',
         '- 相对误差为 |输出−真值|/真值；表内误差均以百分比表示。P95 使用 NumPy linear 分位数。',
         '- >100% 和 >1000% 是描述极端程度的统计阈值，不影响算法或样本取舍。', '',
         '## 核验', '',
         '六份报告的 SHA-256、实验配置、不同种子、原始统计均已检查；9,600 个输出按保存的种子精确重放一致。',
         '每种聚合三轮的真值、公开范围、阈值、SQL 哈希、矩阵信息及全部 LP 目标值完全一致。',
         '这些检查验证实验可复现和统计一致，不构成新的差分隐私证明。', '']
for aggregation, item in summary['groups'].items():
    lines += [f'## {aggregation.upper()} 误差', '',
              '| ε | 合并中位误差 | 三轮中位误差范围 | 合并平均误差 | 三轮平均误差范围 | P95 | >100% 个数/600 | >1000% 个数/600 |',
              '|---:|---:|---:|---:|---:|---:|---:|---:|']
    for b in item['budgets']:
        medians = [r['median'] * 100 for r in b['rounds']]
        means = [r['mean'] * 100 for r in b['rounds']]
        lines.append(f"| {b['epsilon']:g} | {b['median']*100:.2f}% | {min(medians):.2f}–{max(medians):.2f}% | "
                     f"{b['mean']*100:.2f}% | {min(means):.2f}–{max(means):.2f}% | {b['p95']*100:.2f}% | "
                     f"{b['above_100_count']} | {b['above_1000_count']} |")
    b = next(b for b in item['budgets'] if b['epsilon'] == .8)
    lines += ['', f"ε=0.8 时，最大相对误差为 {b['max']*100:.2f}%；单个最大误差占全部 600 个绝对误差之和的 "
                  f"{b['largest_error_share']*100:.2f}%。此比例用于说明均值的尾部影响，不意味着可以剔除该输出。", '']
lines += ['![误差对照](error_stability.png)', '', '## 耗时观测', '',
          '每格为三次观测的中位数［最小值，最大值］。顺序固定、未控制数据库/操作系统缓存和系统负载，未做单独预热，只有三次观测，不能作为严格性能基准或显著性结论。', '',
          '| 阶段 | SUM | COUNT |', '|---|---:|---:|']
labels = {'domain_check_seconds': '公开范围检查（秒）', 'load_seconds': 'SQL 查询与读取（秒）',
          'build_lp_inputs_seconds': 'LP 输入构造（秒）', 'lp_total_seconds': '全部 LP（秒）',
          'cached_noise_seconds_per_run': '缓存 LP 后单次加噪（毫秒）'}
for stage, label in labels.items():
    values = []
    factor = 1000 if stage == 'cached_noise_seconds_per_run' else 1
    for aggregation in ('sum', 'count'):
        t = summary['groups'][aggregation]['timing'][stage]
        values.append(f"{t['median']*factor:.4f} ［{t['min']*factor:.4f}, {t['max']*factor:.4f}］")
    lines.append(f"| {label} | {' | '.join(values)} |")
lines += ['', 'SUM 求解 51 个候选，COUNT 求解 21 个候选；不能仅凭总时间比较单个 LP 的求解难度。',
          'SQL 与读取阶段包含连接、结果传输及当前校验；COUNT 明细沿用包含金额字段的查询。加噪阶段包含机制自身参数校验，不含 LP、进程启动或报告写入。',
          '加噪耗时是每轮所有 ε 的 1,600 次平均后，再对三轮汇总；不等于一次完整查询的响应时间。', '',
          '![耗时观测](timing_observations.png)', '', '## 解释与边界', '',
          '- 中位数描述典型输出，平均数对极端输出敏感；二者必须同时报告。P95 也可能漏掉占比不足 5% 的极端尾部。',
          '- 三轮范围是实测最小/最大值，不是置信区间。600 次样本仍不足以确认罕见尾部或总体均值已经稳定。',
          '- 同一聚合的真值、LP 结果一致，所以轮间误差变化来自重新采样的噪声，而非本次修改了查询或阈值。',
          '- 本轮只研究 SF=0.125 去筛选 Q3；不据此推断其他规模、filtered 版本或第二查询的表现。', '',
          '## 文件与复现', '',
          '- [manifest.json](manifest.json)：固定的六次运行清单、命令、报告哈希和源代码哈希。',
          '- [summary.json](summary.json)：所有统计的未格式化数值、分轮结果和计时。',
          '- [analyze.py](analyze.py)：只读取报告、重放噪声、核验并生成本目录的表格与图；不访问数据库。',
          '- 同目录 round_*.log：各轮控制台日志。', '',
          '从项目根目录重新分析（会更新本目录的派生汇总和图片，不改原始报告；不要使用 Python -O）：', '',
          '```bash', f'PYTHONDONTWRITEBYTECODE=1 .venv/bin/python {study.relative_to(root)}/analyze.py', '```', '',
          '重新运行 manifest 中的命令会生成新的随机实验，而非重现同一批抽样；本分析使用报告内种子重放已保存样本。', '',
          '| 轮次 | 聚合 | 原始报告 |', '|---:|---|---|']
for record in manifest['runs']:
    filename = Path(record['report']).name
    lines.append(f"| {record['round']} | {record['aggregation'].upper()} | [{filename}](../{filename}) |")
(study / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
print(f'Verified outputs: {verified_outputs}; study: {study}')
for aggregation, item in summary['groups'].items():
    print(aggregation, json.dumps(next(b for b in item['budgets'] if b['epsilon'] == .8)))
    print('Timing:', json.dumps(item['timing']))
