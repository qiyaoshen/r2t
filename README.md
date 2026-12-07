# Answering SQL Queries under Differential Privacy

[中文版](README.zh-CN.md)

This project implements Race-to-the-Top (R2T) for two TPC-H queries. The privacy unit is a customer: removing one customer removes their contributions across all their orders and line items. MySQL computes the joins, and Python uses SciPy's HiGHS solver to bound each customer's retained contribution at a series of public thresholds. R2T adds Laplace noise and applies a threshold-dependent downward shift before selecting the largest candidate.

| Query | What the experiment measures | Evidence |
|---|---|---|
| Q3 | Total revenue (SUM) or number of matching line items (COUNT) across three tables. Supports scale factors 0.01, 0.125 and 0.25, with or without the original business filters. | [Accuracy and timing across three runs](results/q3_stability_20261112_210755/README.md) |
| Q9 | Total profit across six tables. Revenue and supply cost are nonnegative, so each gets half the privacy budget. The difference between the two noisy estimates gives the profit. | [Accuracy across eight budgets](results/q9_budget_sf0125/summary.json) · [Timing](results/q9_timing_sf0125.json) |

The main experiments use DBGEN synthetic data at scale factor (SF) 0.125. Both queries keep the join predicates, remove business filters, grouping and ordering, and return one scalar per run. Q3 also removes the original row limit. Run the commands below from the repository root in a macOS or Linux shell.

## Verify the archived results

This route uses only Python 3's standard library and the files in this repository.

**Q3.** The six reports contain three runs each for SUM and COUNT. The following example pools the samples for each output at ε = 0.8 and computes the median of the absolute relative errors.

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

Expected output:

```text
SUM: 600 samples, median relative error 7.08%
COUNT: 600 samples, median relative error 2.45%
```

**Q9.** Recompute each noisy profit from its revenue and cost components and check the error statistics against the archived summary:

```sh
python3 results/q9_budget_sf0125/verify.py
```

The final line reads `验收通过：8 个预算，共 1,600 轮。` (verification passed for eight budgets and 1,600 trials). At ε = 0.8 the median relative error is **12.36%**, while the mean is **998.61%**. All 200 samples at that budget contribute to both statistics, including the extreme observation.

## Reproduce the experiments from MySQL

### 1. Prepare the environment

Install the locked dependencies with uv and run the tests. The database experiments use MySQL 8.4. Start MySQL before loading data. The default connection is to `127.0.0.1:3306` as `root` with an empty password. Set `R2T_DB_HOST`, `R2T_DB_PORT`, `R2T_DB_USER` and `R2T_DB_PASSWORD` as needed. The initial import requires permission to create a database and tables and to insert rows.

```sh
uv sync --locked --python 3.11
.venv/bin/python -m unittest discover -s tests -q
```

### 2. Generate the data

Download **TPC-H Tools v3.0.1** from the [TPC downloads page](https://www.tpc.org/tpc_documents_current_versions/current_specifications5.asp) and extract the archive outside the repository. Replace the example path below with the absolute path to the directory containing `makefile.suite` and `dists.dss`. If you already have a matching DBGEN binary, set `DBGEN_DIR` and skip the build.

```sh
DBGEN_DIR="/absolute/path/to/TPC-H V3.0.1/dbgen"
compiler="cc -std=gnu11"
if [ "$(uname -s)" = Darwin ]; then
    compiler="$compiler -D_POSIX_SOURCE -D_DARWIN_C_SOURCE"
fi
make -C "$DBGEN_DIR" -f makefile.suite CC="$compiler" DATABASE=ORACLE MACHINE=LINUX WORKLOAD=TPCH dbgen
```

`DATABASE=ORACLE` selects a dialect when building the TPC tool. DBGEN writes text files, which the project imports into MySQL. Generate the data once into an empty directory:

```sh
mkdir -p data/sf0.125
DSS_PATH="$PWD/data/sf0.125" "$DBGEN_DIR/dbgen" -b "$DBGEN_DIR/dists.dss" -s 0.125
wc -l data/sf0.125/lineitem.tbl
```

Expect **750,594** line items. Q3 uses `customer`, `orders` and `lineitem`. Q9 setup also uses `nation`, `part`, `supplier` and `partsupp`. Compare the seven file hashes with the `tbl_sha256` entries in the [archived SQL validation](results/q9_sql_sf0125/result.json).

### 3. Load and verify the database

Run the first command only when the target database does not yet exist. If the three base tables are already loaded, start with the second command. If all four Q9 tables are also installed, run only the final, read-only check.

```sh
.venv/bin/python -m r2t.cli.data.load_tpch --data-dir data/sf0.125 --database r2t_tpch_sf0125
.venv/bin/python -m r2t.cli.data.prepare_q9 --install
.venv/bin/python -m r2t.cli.data.prepare_q9
```

For Q9, expect **750,594** unique matched line items, **12,500** contributing customers and exact total profit **16,137,986,038.1572**.

### 4. Run Q3

Each command solves the LPs once and then draws noise 200 times at each of eight privacy budgets. Reports are written to new JSON files under `results/`. The archived study repeated each command three times. The exact answers are **25,717,787,902.6372** for revenue and **750,594** for count. Fresh noise draws will change the error statistics.

```sh
.venv/bin/python -m r2t.cli.run.evaluate_q3 --scale 0.125 --aggregation sum --variant unfiltered
.venv/bin/python -m r2t.cli.run.evaluate_q3 --scale 0.125 --aggregation count --variant unfiltered
```

### 5. Run Q9

To reproduce one noisy profit from the archived candidates, use the saved snapshot and seed:

```sh
snapshot=results/q9_sf0125_validated_candidates_20261202.json
.venv/bin/python -m r2t.cli.run.q9 "$snapshot" --epsilon 0.8 --seed 691009
```

The expected noisy profit is **12,482,995,491.4896**. To recompute all 51 revenue and 50 cost candidates from MySQL and run 200 trials using the new snapshot:

```sh
q9_out=$(mktemp -d)
.venv/bin/python -m r2t.cli.check.q9 --all-thresholds --output "$q9_out/candidates.json"
.venv/bin/python -m r2t.cli.run.q9 "$q9_out/candidates.json" --epsilon 0.8 --runs 200 --seed 691009
```

For the three-pass benchmark, run `.venv/bin/python -m r2t.cli.run.q9 "$snapshot" --timing --seed 691009`. Each pass measures time from the database read to the first noisy profit, then measures noise generation using cached candidates. The archived median was **84.562 s** to first profit, including **82.404 s** for the LPs. Cached noise generation took **0.106 ms** per trial. [Q9 workflow (Chinese)](docs/q9_workflow.md)

## Command reference

| Task | Python module and options |
|---|---|
| Check the MySQL connection or Q3 data bounds | `r2t.cli.check.connection` or `r2t.cli.check.domain --scale 0.125` |
| Validate Q3 LPs | `r2t.cli.check.q3 --scale 0.125 --aggregation sum --variant unfiltered`. Use `count` to validate counts. |
| Run Q3 SUM once | `r2t.cli.run.q3 --scale 0.125 --variant unfiltered` |
| Compare optional clipping against a public interval | Pass a saved Q3 SUM or COUNT report to `r2t.cli.run.compare_clipping`. The comparison is written to a separate file. |
| Validate Q9 LPs | `r2t.cli.check.q9` checks one threshold by default. Add `--all-thresholds` to check every candidate. |

Launch modules with `.venv/bin/python -m`. Q3 defaults to SF=0.01, SUM and `filtered`, which applies the market-segment, order-date and ship-date predicates. Use the explicit scale and variant above to reproduce the main experiment. The Q3 LP check also offers a SUM-only teaching mode (`--mode manual`).

In PyCharm, select **Run → Edit Configurations**, add a Python configuration, and choose **Module name**. Use the repository root as the working directory and `.venv/bin/python` as the interpreter. Enter command arguments in **Parameters**. For Q9, enter the snapshot path itself when using the IDE.

## Code and experiment records

| Location | Responsibility |
|---|---|
| [r2t/cli/](r2t/cli/) | Entry points for data loading, validation and experiments |
| [r2t/database/](r2t/database/) | MySQL connections, schemas, batch imports and SQL checks |
| [r2t/queries/tpch.py](r2t/queries/tpch.py) · [r2t/config.py](r2t/config.py) | Exact monetary units, public bounds, scale factors and database configuration |
| [r2t/queries/q3/](r2t/queries/q3/) | Q3 SQL variants, SUM and COUNT inputs, validation and clipping |
| [r2t/queries/q9/](r2t/queries/q9/) | Q9 customer ownership, revenue and cost bounds, signed profit, evaluation and timing |
| [r2t/core/](r2t/core/) · [r2t/experiments/](r2t/experiments/) | Sparse LP constraints, threshold generation, R2T noise and the shared candidate-solving loop |
| [tests/](tests/) · [results/](results/) | Automated tests, raw runs and summaries. Generated tables are stored locally under `data/`. |

To follow one Q3 release, start with `prepare_q3`, then read `solve_candidates` and `privatize_candidates`. For Q9, start with `build_q9_lp_inputs` and `privatize_profit`. Every joined line item in these experiments belongs to one customer. At any threshold τ this gives an independent check on each nonnegative LP objective: sum each customer's contributions, cap that sum at τ, then add the capped sums across customers. Exact answers and saved seeds are used for evaluation on synthetic data.

The [Q3 study summary](results/q3_stability_20261112_210755/summary.json) preserves the original run statistics. Its historical analysis script checks source hashes from that experiment; use `r2t.cli.run.evaluate_q3` for new runs against the current code. For the development history, see the [Q3 progress notes](docs/q3_stage_summary.md), [filter comparison](docs/q3_filter_comparison.md) and [entry-point migration notes](docs/layout_migration.md).
