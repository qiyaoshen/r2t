# Q9 实验与验收

修改版 Q9 回答“所有明细的总利润是多少”。它连接 `lineitem`、`part`、`supplier`、`partsupp`、`orders` 和 `nation`，移除零件名筛选、按国家和年份分组及排序。供货成本按零件和供应商的复合键匹配，一条明细对应一个报价。标量 SQL 保留原查询的派生表写法，外层返回一个 `SUM(amount)`。[标量 SQL](../r2t/queries/q9/sql/q9_profit.sql) · [供 LP 使用的五列明细 SQL](../r2t/queries/q9/sql/q9_full_join.sql)

| 想验证什么 | 所需输入 | 阅读位置 |
|---|---|---|
| 从已保存的 1,600 轮利润重算误差表 | Python 标准库、候选快照、八份逐轮报告和汇总 | [离线验收](#离线验收) |
| 用同一组候选重新抽取噪声 | 项目 Python 环境、候选快照 | [重复加噪](#重复加噪) |
| 重新求解并核对 LP，或测量从 MySQL 到首个利润的时间 | 项目环境、已准备好的 SF=0.125 数据库；计时还需候选快照作对照 | [候选核验](#候选核验) · [效率测量](#效率测量) |
| 在新机器建库，独立核对 SQL 与原始文件 | MySQL、项目环境、同一批 SF=0.125 的七份 DBGEN 文件 | [准备数据库](#准备数据库) |

以下命令均在项目根目录运行。使用现有环境时，先在终端定义归档快照的位置；后面代码块沿用此变量。

```sh
snapshot=results/q9_sf0125_validated_candidates_20261202.json
```

## 离线验收

要检查 Python 是否能发现 Q9 包及目录里的模块，可在仓库根目录运行 `.venv/bin/python -m unittest discover -s tests -p 'test_package_layout.py' -k test_importing_all_modules_does_not_connect -v`。它在新进程里先拦截 MySQL 连接，再逐个导入模块；出现连接尝试或漏检时会报告失败。[测试实现](../tests/test_package_layout.py)

```sh
python3 results/q9_budget_sf0125/verify.py
```

脚本从每轮的带噪收入减去带噪成本，按 `abs(带噪利润 − 真实利润) / abs(真实利润)` 核对相对误差，再计算中位、平均和最大值。最后应显示“验收通过：8 个预算，共 1,600 轮。”八组总 ε 依次为 0.1、0.2、0.4、0.8、1.6、3.2、6.4、10，每组 200 轮，总 β=0.1。各组的种子、实际文件路径及最大误差对应的轮次都在汇总文件中。ε=0.8 沿用之前已保存的结果。[验收脚本](../results/q9_budget_sf0125/verify.py) · [汇总及逐轮文件索引](../results/q9_budget_sf0125/summary.json)

## 重复加噪

```sh
.venv/bin/python -m r2t.cli.run.q9 "$snapshot" --seed 691009
.venv/bin/python -m r2t.cli.run.q9 "$snapshot" --epsilon 0.8 --runs 200 --seed 691009
```

第一条命令运行一次，对应带噪利润 **12,482,995,491.4896**。第二条复现同一预算的 200 轮，中位相对误差 **12.36%**，平均相对误差 **998.61%**；第 190 轮出现极端值，所有轮次均计入统计。要保留本次逐轮输出，加上 `--output` 和一个新 JSON 文件路径。在 PyCharm 的“参数”栏，将 `"$snapshot"` 写成实际路径 `results/q9_sf0125_validated_candidates_20261202.json`。[ε=0.8 逐轮结果](../results/q9_sf0125_epsilon08_runs200_seed691009.json)

利润可能为负，每轮先对非负收入、非负成本分别运行 R2T，再计算带噪收入减带噪成本。两部分保护同一批客户，各使用总 ε 的一半；准确性参数 β 也均分给两部分。代码保留利润的符号，按真值绝对值计算相对误差，真值为零时仅报告绝对误差。固定种子用于重放合成数据实验。[加噪实现](../r2t/queries/q9/noise.py) · [重复实验和误差计算](../r2t/queries/q9/evaluation.py)

## 准备数据库

正式实验使用 `r2t_tpch_sf0125`。已有完整实验库可直接跳到下面的只读核验。新机器可按 [README 的编译、生成与导入步骤](../README.zh-CN.md#从-mysql-重新计算) 准备环境和数据。若已有同一批数据，把 SF=0.125 的 `customer.tbl`、`orders.tbl`、`lineitem.tbl`、`nation.tbl`、`part.tbl`、`supplier.tbl`、`partsupp.tbl` 放在 `data/sf0.125/`。归档的 SQL 核验结果含七个文件各自的 SHA-256，可用来确认数据与本实验一致。[已核验的数据与文件摘要](../results/q9_sql_sf0125/result.json)

1. **创建基础库。** 当目标数据库尚未创建时，运行下列命令导入 `customer`、`orders` 和 `lineitem`。沿用现有 Q3 三表库时，从第 2 步开始。

   ```sh
   .venv/bin/python -m r2t.cli.data.load_tpch --data-dir data/sf0.125 --database r2t_tpch_sf0125
   ```

2. **一次性补齐四张表。** 四张补充表均未安装时，运行下列命令。脚本先在临时命名的表中导入并核验，再统一重命名为 `nation`、`part`、`supplier` 和 `partsupp`。

   ```sh
   .venv/bin/python -m r2t.cli.data.prepare_q9 --install
   ```

3. **只读核验。** 在完整库上运行下列命令，脚本会连接 MySQL，同时读取原始七份文件。当前实验应有 **750,594** 条匹配明细、相同数量的唯一明细键、**12,500** 位贡献客户，SQL 总利润为 **16,137,986,038.1572**。主查询用订单的 `o_custkey` 标识客户；校验脚本另查 `customer` 表核对归属，所以建库共涉及七张表。[补表 DDL](../r2t/database/q9_schema.sql) · [导入与核验实现](../r2t/database/q9_setup.py) · [命令入口](../r2t/cli/data/prepare_q9.py)

   ```sh
   .venv/bin/python -m r2t.cli.data.prepare_q9
   ```

旧的 `results/q9_sql_sf0125/verify.py` 仍将只读核验和 `--install` 转交给同一入口。该目录中的两份 SQL 保留为当时实验的副本；上面的链接指向当前实现。[归档核验结果](../results/q9_sql_sf0125/result.json)

## 候选核验

```sh
# 在真实数据库上先检查一个阈值
.venv/bin/python -m r2t.cli.check.q9

# 再求解全部公开阈值，将新快照写入本次运行的临时目录
q9_out=$(mktemp -d)
.venv/bin/python -m r2t.cli.check.q9 --all-thresholds --output "$q9_out/candidates.json"
```

这两条命令从数据库获取明细。默认核验的阈值为 2³³ 个整数金额单位，每单位等于 0.0001 原金额。全候选模式核验收入 51 个、成本 50 个 LP；每个 LP 都检查变量边界、客户上限和目标值。每条明细归属唯一客户，因此可用“对每个客户取 `min(客户总贡献, τ)` 再求和”独立核对截断答案。后续命令可以把 `"$snapshot"` 换成 `"$q9_out/candidates.json"` 来使用你的新快照。[候选核验实现](../r2t/queries/q9/validation.py) · [已验收的候选快照](../results/q9_sf0125_validated_candidates_20261202.json)

在 PyCharm 的“模块名称”中填 `r2t.cli.check.q9`。参数留空即可核验单阈值；核验全部候选时填 `--all-thresholds`。已有配置使用的 `r2t.queries.q9.validation` 也会进入同一流程。[核验入口](../r2t/cli/check/q9.py)

## 效率测量

```sh
.venv/bin/python -m r2t.cli.run.q9 "$snapshot" --timing --seed 691009
```

同一命令串行测三遍，每遍重新从 MySQL 读数、构造矩阵、求解 101 个 LP，并用本遍的新候选独立加噪 200 次。计时从读取前开始，记录得到首个利润的时间；缓存候选后的单轮加噪耗时取这 200 次的平均。读取计时包含连接、SQL 执行、传输和 Python 行转换；输入构建耗时由准备总时间减去读取时间估算。快照比对和报告写入在计时结束后进行。要保存自己的原始计时，加 `--output` 并指定新文件路径。

本机三遍从读取到首个带噪利润的中位数为 **84.562 秒**，101 个 LP 的中位耗时为 **82.404 秒**，已有候选后单次加噪约 **0.106 毫秒**。复跑时核对矩阵形状 `[12500, 750594]` 和两组候选的最大绝对差（容差 0.01 个整数单位）；秒数随机器与负载变化。[逐遍和逐阈值计时报告](../results/q9_timing_sf0125.json) · [计时实现](../r2t/queries/q9/timing.py)

同机再次验收时，三遍候选核对均通过；完整计算、全部 LP 和缓存候选后单轮加噪的中位数分别为 **84.038 秒**、**81.884 秒**、**0.105 毫秒**。

## 按计算顺序读代码

| 阶段 | 函数 | 输入与输出 |
|---|---|---|
| 声明数据域 | `q9_sensitivity_bounds` | 用公开订单容量、每单最多明细数和单条贡献上限，得到收入、成本两组公开上界。Q3、Q9 共用 [tpch.py](../r2t/queries/tpch.py) 的四位金额单位和收入上界；每条成本的上限由 [Q9 的 domain.py](../r2t/queries/q9/domain.py) 推导。阈值由 `core.mechanism.generate_thresholds` 生成。 |
| 读取明细 | `iter_q9_rows` | 每行返回客户编号、订单号、行号、收入和成本。`(订单号, 行号)` 标识明细，客户编号决定贡献归属。[data.py](../r2t/queries/q9/data.py) |
| 构造输入 | `build_q9_lp_inputs` | 共享同一客户归属矩阵，每条明细分别有收入边界和成本边界；金额精确换算成整数单位。[inputs.py](../r2t/queries/q9/inputs.py) |
| 求解与核验 | `check_all_thresholds`、`solve_truncation_lp` | 核验模式逐阈值检查约束及参考值，生成可复用的候选快照。[validation.py](../r2t/queries/q9/validation.py) · [lp.py](../r2t/core/lp.py) |
| 加噪与评估 | `privatize_profit`、`evaluate_profit` | 前者使用独立噪声流生成两项带噪金额；后者记录逐轮利润，在实验端用真实利润计算误差。[noise.py](../r2t/queries/q9/noise.py) · [evaluation.py](../r2t/queries/q9/evaluation.py) |
| 计时 | `benchmark`、`measure_pass` | 组织三遍测量，复用 `experiments.runner.solve_candidates` 获取每个阈值的求解时间。[timing.py](../r2t/queries/q9/timing.py) · [runner.py](../r2t/experiments/runner.py) |
