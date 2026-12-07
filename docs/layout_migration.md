# 模块目录迁移（2026-11-12）

本轮把已拆分职责的平铺文件迁入 `r2t/` 包，并按 run / check / data 分类入口。算法、SQL、公开范围和实验参数不因目录迁移改变。旧命令需要更新，不在根目录保留转发脚本。

## 入口迁移表

以下新命令均在项目根目录使用 `.venv/bin/python -m 模块名称`，原 scale、aggregation、variant 参数按支持范围继续传入。

| 旧入口 | 新模块名称 | 说明 |
|---|---|---|
| run_q3_r2t.py | r2t.cli.run.q3 | 单次 SUM |
| evaluate_q3_r2t.py | r2t.cli.run.evaluate_q3 | SUM / COUNT 重复实验 |
| evaluate_q3_postprocessing.py | r2t.cli.run.compare_clipping | SUM 报告裁剪比较 |
| check_q3_candidates.py | r2t.cli.check.q3 | 默认 SUM candidates |
| check_q3_count.py | r2t.cli.check.q3 | 加 `--aggregation count` |
| check_q3.py | r2t.cli.check.q3 | 加 `--mode manual`，仅 SUM |
| check_r2t_setup.py | r2t.cli.check.domain | Q3 公开数据域检查 |
| scripts/check_connection.py | r2t.cli.check.connection | MySQL 连接检查 |
| scripts/load/load_tpch.py | r2t.cli.data.load_tpch | 新库导入，拒绝覆盖已有库 |

统一检查入口只负责参数与流程分流，SUM 手动检查、SUM 全候选和 COUNT 全候选的实现放在 `queries/q3/validation.py`。
COUNT + manual 会在访问数据库前拒绝。手动 SUM 检查现在也先做公开范围检查，以统一入口前提；其手动阈值和参考算法保持原样。

## 实现位置

| 原文件 | 新位置 |
|---|---|
| r2t.py | r2t/core/mechanism.py |
| lp_truncation.py / lp_validation.py | r2t/core/lp.py / validation.py |
| q3.py / q3_count.py | r2t/queries/q3/sum.py / count.py |
| q3_domain.py / q3_variants.py | r2t/queries/q3/domain.py / variants.py |
| q3_experiment.py / units.py / q3_validation.py | r2t/queries/q3/prepare.py / units.py / validation.py |
| compare_report 函数 | r2t/queries/q3/postprocessing.py |
| experiment_runner.py / metrics.py | r2t/experiments/runner.py / metrics.py |
| experiment_config.py | r2t/config.py |
| database.py | r2t/database/connection.py |
| 导入辅助函数 / schema.sql | r2t/database/loader.py / schema.sql |
| scripts/sql/q3*.sql | r2t/queries/q3/sql/，SQL 内容保持一致 |
| 两个早期导入脚本 | examples/legacy/，仅保留历史教学用途 |

新增 `r2t/paths.py` 统一 PROJECT_ROOT、DATA_DIR、RESULTS_DIR。SQL 路径基于查询模块位置，DDL 路径基于数据库模块位置；报告输出仍指向原根目录 results。
测试改用新模块导入；评估测试通过替换 RESULTS_DIR 隔离输出，不再伪造模块的 __file__。库函数没有反向依赖 CLI。

## 验证与限制

- 原有 71 项测试迁移后通过；新增统一入口分流、非法参数提前拒绝、路径独立性、包导入无数据库副作用检查，共 75 项测试通过。
- 实际运行新连接检查、范围检查、SUM 全候选、COUNT 去筛选全候选、SUM 手动检查、单次 SUM 和 COUNT 重复评估，均通过。
- 验收使用 SF=0.01：SUM 真值 12364206.8366、47 个候选；去筛选 COUNT 真值 60175、17 个候选及零阈值；独立答案与约束核验通过。
- 验收评估生成 `results/q3_count_sf0.01_epsilon_20261112_204049_925021.json`，用于验证新入口与输出路径，不作为新的调参结论。
- 导入入口只做帮助参数和现有自动测试验证，本轮不新建数据库、不重复导入数据。旧报告裁剪兼容性另用临时副本检查，不改动历史原件。
- `.idea`、数据库、data 与历史 results 均不迁移。旧 PyCharm 脚本路径配置须由用户切换为模块配置，见 README。

迁移前源码和 SQL 临时备份：`/tmp/r2t_before_package_20261112`。旧根目录与 scripts 中仅存的编译缓存移入该备份的 generated_caches，避免空旧目录干扰查找；临时备份不能代替长期版本管理。
