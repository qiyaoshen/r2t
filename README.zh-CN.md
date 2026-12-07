# R2T / TPC-H 实验

[English](README.md)

本项目用 Python、MySQL 和 SciPy HiGHS 实现客户级 R2T，评估两条修改版 TPC-H 查询的准确性和效率。查询保留表连接，去除分组、排序和返回条数限制，每次输出一个总量。主实验使用 SF=0.125 的 DBGEN 合成数据。

| 查询 | 输出与范围 | 实验记录 |
|---|---|---|
| Q3 | 三表连接，输出总收入 SUM 或明细数 COUNT。支持 SF=0.01、0.125、0.25，以及有业务筛选和去业务筛选两个版本。 | [SF=0.125 去筛选 Q3 的三轮实验](results/q3_stability_20261112_210755/README.md) |
| Q9 | 六表连接，去除零件名筛选，输出总利润。正式入口使用 SF=0.125；SF=0.01 留有可行性试验记录。 | [Q9 操作指南](docs/q9_workflow.md) · [八预算准确性](results/q9_budget_sf0125/summary.json) · [三遍效率测量](results/q9_timing_sf0125.json) |

## 从项目根目录开始

以下命令从仓库根目录运行，使用 macOS 或 Linux shell。核验归档结果只需要 Python 3；从数据库重新计算需要项目依赖、MySQL 和 TPC-H 数据。

### 核验已有结果

**Q3** 的[三轮实验汇总](results/q3_stability_20261112_210755/README.md)包含全部预算的误差和耗时。下面从六份原始报告重算 ε=0.8 的中位相对误差：同一种输出先合并三轮样本，每个误差都用该输出的真值作分母。

```sh
python3 - <<'PYTHON'
import json
from pathlib import Path
from statistics import median

manifest = Path("results/q3_stability_20261112_210755/manifest.json")
errors = {"sum": [], "count": []}
for run in json.loads(manifest.read_text())["runs"]:
    report = json.loads(Path(run["report"]).read_text())
    budget = next(item for item in report["experiments"] if item["epsilon"] == 0.8)
    truth = report["true_units"]
    errors[run["aggregation"]].extend(abs(x - truth) / truth for x in budget["answers_units"])

for name, samples in errors.items():
    print(f"{name.upper()}: {len(samples)} samples, median relative error {median(samples):.2%}")
PYTHON
```

应得到 SUM **600 次、7.08%**，COUNT **600 次、2.45%**。**Q9** 提供独立的离线核验命令，会重算全部预算的利润误差并比对归档汇总：

```sh
python3 results/q9_budget_sf0125/verify.py
```

最后一行应显示“验收通过：8 个预算，共 1,600 轮。”

### 从 MySQL 重新计算

**1. 准备 Python 和数据库。** 使用 uv 安装锁定的依赖，并启动 MySQL（实验版本为 8.4）。连接默认使用本机 3306 端口、用户 root 和空密码；可通过环境变量 `R2T_DB_HOST`、`R2T_DB_PORT`、`R2T_DB_USER`、`R2T_DB_PASSWORD` 设置实际连接信息。首次导入需要建库、建表和写入权限。

```sh
uv sync --locked --python 3.11
.venv/bin/python -m unittest discover -s tests -q
```

**2. 生成 SF=0.125 的数据。** 在 TPC 下载页选择 TPC-H 的 **Tools v3.0.1**，解压到仓库之外。下面的 `DBGEN_DIR` 填工具包内含 `makefile.suite` 和 `dists.dss` 的目录绝对路径。已有相同版本的可执行文件时，可跳过编译。[TPC 官方工具下载页](https://www.tpc.org/tpc_documents_current_versions/current_specifications5.asp)

```sh
DBGEN_DIR="/absolute/path/to/TPC-H V3.0.1/dbgen"
compiler="cc -std=gnu11"
if [ "$(uname -s)" = Darwin ]; then
    compiler="$compiler -D_POSIX_SOURCE -D_DARWIN_C_SOURCE"
fi
make -C "$DBGEN_DIR" -f makefile.suite CC="$compiler" DATABASE=ORACLE MACHINE=LINUX WORKLOAD=TPCH dbgen
```

`DATABASE=ORACLE` 是官方工具编译时的方言选项；这里用 DBGEN 生成文本表，实验查询在 MySQL 执行。在新建的空数据目录运行一次：

```sh
mkdir -p data/sf0.125
DSS_PATH="$PWD/data/sf0.125" "$DBGEN_DIR/dbgen" -b "$DBGEN_DIR/dists.dss" -s 0.125
wc -l data/sf0.125/lineitem.tbl
```

应有 **750,594** 条 lineitem。Q3 使用 customer、orders、lineitem；Q9 的准备流程还使用 nation、part、supplier、partsupp。七个文件的 SHA-256 可在[归档的数据核验结果](results/q9_sql_sf0125/result.json)的 `tbl_sha256` 字段中核对。

**3. 导入数据库。** 对尚未创建的目标库执行第一条命令；已有基础三表时从第二条开始。四张 Q9 补充表已存在时，直接执行最后一条只读核验。

```sh
.venv/bin/python -m r2t.cli.data.load_tpch --data-dir data/sf0.125 --database r2t_tpch_sf0125
.venv/bin/python -m r2t.cli.data.prepare_q9 --install
.venv/bin/python -m r2t.cli.data.prepare_q9
```

**4. 运行主实验。** Q3 使用去业务筛选版本。下面每条命令求解一组 LP，然后对 8 个预算各加噪 200 次，结果写入 `results/` 下的新 JSON。归档实验将每种输出重复运行了三轮；重新抽样时误差会波动。可先核对确定性的值：COUNT 真值为 **750,594**，SUM 真值为 **25,717,787,902.6372**。

```sh
.venv/bin/python -m r2t.cli.run.evaluate_q3 --scale 0.125 --aggregation sum --variant unfiltered
.venv/bin/python -m r2t.cli.run.evaluate_q3 --scale 0.125 --aggregation count --variant unfiltered
```

Q9 的 SQL 总利润应为 **16,137,986,038.1572**。按 [Q9 候选核验](docs/q9_workflow.md#候选核验) 从数据库求解并保存收入和成本的候选，再将新快照路径传给 `r2t.cli.run.q9`。指南也提供固定种子的加噪命令和[三遍计时方法](docs/q9_workflow.md#效率测量)。

## 按任务找入口

| 我要做什么 | 从哪里开始 |
|---|---|
| 运行一次 Q3 SUM、做 SUM / COUNT 重复评估、比较可选的公开区间裁剪 | 分别使用 `r2t.cli.run.q3`、`r2t.cli.run.evaluate_q3`、`r2t.cli.run.compare_clipping` |
| 检查 MySQL 连接、Q3 公开范围、Q3 的 LP | 分别使用 `r2t.cli.check.connection`、`r2t.cli.check.domain`、`r2t.cli.check.q3` |
| 创建新库并导入 customer、orders、lineitem | `r2t.cli.data.load_tpch`，目标库须为新库 |
| 补齐 Q9 表并核对 SQL 标量利润与明细 | `r2t.cli.data.prepare_q9` 默认只读核验；四张补充表均未安装时加 `--install` |
| 从数据库核验 Q9 收入和成本的 LP | `r2t.cli.check.q9` 默认检查单阈值；加 `--all-thresholds` 核验全部候选 |
| 用快照运行 Q9、重复加噪；从 MySQL 做三遍计时 | `r2t.cli.run.q9`；计时加 `--timing` |

### Q3 常用命令

```sh
.venv/bin/python -m r2t.cli.check.connection
.venv/bin/python -m r2t.cli.check.domain --scale 0.125
.venv/bin/python -m r2t.cli.check.q3 --scale 0.125 --aggregation sum --variant unfiltered
.venv/bin/python -m r2t.cli.check.q3 --scale 0.125 --aggregation count --variant unfiltered
.venv/bin/python -m r2t.cli.check.q3 --scale 0.01 --aggregation sum --mode manual
.venv/bin/python -m r2t.cli.run.q3 --scale 0.125 --variant unfiltered
.venv/bin/python -m r2t.cli.run.evaluate_q3 --scale 0.125 --aggregation sum --variant unfiltered
.venv/bin/python -m r2t.cli.data.load_tpch --help
```

Q3 默认 SF=0.01、SUM、`filtered`；LP 默认核验全部候选，手动阈值教学模式仅支持 SUM。`filtered` 保留 BUILDING、订单日期和发货日期三个业务筛选，`unfiltered` 保留同样的连接并移除这三项筛选。可选裁剪命令接收已保存的 SUM 或 COUNT 报告，例如 `.venv/bin/python -m r2t.cli.run.compare_clipping results/q3_unfiltered_sf0.125_epsilon_20261112_210836_466825.json`，对照结果另存为新文件。

### PyCharm 中文界面

在“运行 → 编辑配置”中添加 Python 配置，选择“模块名称”，填入上表中的模块名；工作目录选项目根目录，解释器选项目的 `.venv/bin/python`。例如 Q3 重复评估填 `r2t.cli.run.evaluate_q3`，参数填 `--scale 0.125 --aggregation sum --variant unfiltered`。Q9 填 `r2t.cli.run.q9`，参数第一项是候选 JSON 路径。[Q9 命令示例](docs/q9_workflow.md)

## 代码结构与函数分工

| 位置 | 职责和阅读顺序 |
|---|---|
| [r2t/cli/](r2t/cli/) | `run/` 组织实验，`check/` 组织连接、数据域及 Q3、Q9 的 LP 核验，`data/` 负责数据导入入口。 |
| [r2t/queries/tpch.py](r2t/queries/tpch.py) | Q3、Q9 共用的精确金额换算、公开明细条数与收入上界。各 SF 的订单容量仍由 [config.py](r2t/config.py) 声明。 |
| [r2t/queries/q3/](r2t/queries/q3/) | `variants.py` 选择 SQL；`domain.py` 声明并核验范围；`sum.py`、`count.py` 读取标量与明细、构造 LP；`prepare.py` 组织为 `PreparedQuery`。独立核验和裁剪分别在 `validation.py`、`postprocessing.py`。 |
| [r2t/queries/q9/](r2t/queries/q9/) | `data.py → inputs.py` 读取明细、构造客户矩阵与两套边界；`domain.py` 定义上界，`validation.py` 验证两组 LP；`noise.py → evaluation.py` 生成带噪利润及误差；`timing.py` 测量全流程。 |
| [r2t/core/](r2t/core/) | `lp.py` 构造单实体归属的 CSR 矩阵、求单阈值 LP；`mechanism.py` 生成公开阈值、加噪、下移和取最大；`validation.py` 检查 LP 可行性。 |
| [r2t/experiments/](r2t/experiments/) | `runner.solve_candidates` 是共用的全阈值求解循环。Q3 另用 `run_budget_experiments`、`metrics.summarize_errors` 和 `save_report` 处理单个非负输出。Q9 的收入、成本组合及有符号利润误差由查询模块处理。 |
| [r2t/database/](r2t/database/) | `connection.py` 集中连接参数；`loader.py` 解析、分批写入并核验基础表；`schema.sql` 定义基础三表。`q9_setup.py` 负责四张补充表的安装与 SQL 核验，DDL 在 `q9_schema.sql`。 |
| [r2t/config.py](r2t/config.py) · [r2t/paths.py](r2t/paths.py) | 分别管理公开规模、数据库与容量，以及项目资源路径。新增规模时先声明容量，再生成数据、导入独立数据库并核验。 |
| [tests/](tests/) · `data/` · [results/](results/) · [examples/legacy/](examples/legacy/) | 分别保存自动测试、实验数据、实验报告与配套核验脚本、早期教学导入示例。 |

读 Q3 时可以沿着 `prepare_q3 → solve_candidates → privatize_candidates` 追踪一次查询。读 Q9 时先看 `build_q9_lp_inputs` 如何让收入和成本共用一张客户矩阵，再看 `privatize_profit` 如何在两个分量间分配预算并求差。两条查询都要求每条明细有唯一客户归属；单客户闭式参考解依赖这个前提。参考真值用于合成数据的核验与评估，加噪函数只接收候选与机制参数。

Q3 的相对误差统计要求真实答案大于零。Q9 保留负利润；真值为零时仅报告绝对误差。两者都用稀疏矩阵保存客户归属，估算进程内存还要计入明细边界和求解器的工作空间。

## 实验记录与文档维护

- Q3 的阶段记录、筛选对照和旧入口迁移表保留各自实验当时的文件名。当前命令以上面的入口为准。[阶段记录](docs/q3_stage_summary.md) · [筛选对照](docs/q3_filter_comparison.md) · [入口迁移表](docs/layout_migration.md)
- Q3 三轮实验的归档分析脚本会核对当时的源文件哈希。裁剪功能和共享数据域实现后来有过修改；阅读归档数据可直接打开当时保存的摘要，使用当前实现重新实验可运行 `r2t.cli.run.evaluate_q3`。[Q3 归档摘要](results/q3_stability_20261112_210755/summary.json)
- 后续迭代改变查询范围、命令、参数、数据前置条件或验收方法时，在同一轮更新 README 和对应的查询指南。新增实验结果从指南链接到实际报告；带日期的历史记录保留当时口径。
