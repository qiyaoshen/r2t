"""在新数据库中创建并导入 Q3 所需三张表，流式读取 DBGEN 的 .tbl 文件。

用法（项目根目录）：
python -m r2t.cli.data.load_tpch --data-dir data/sf0.125 --database r2t_tpch_sf0125
目标库必须不存在；脚本不删除、清空或覆盖已有数据库。导入时保持外键检查开启。
"""

from pathlib import Path
import re



TABLES = ("customer", "orders", "lineitem")  # 依赖顺序：客户 → 订单 → 明细。
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def validate_database_name(name: str) -> str:
    """数据库标识符不能用 SQL 值占位符绑定，只允许简单 ASCII 名称。"""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", name):
        raise ValueError("数据库名须以字母开头，仅含字母、数字或下划线，最长 64 字符")
    return name


def read_table_definitions(path: Path) -> list[str]:
    """复用项目现有 DDL，只略过指定旧数据库的首条 USE。

    针对本项目的简单 schema.sql（无过程、无字符串内分号），不是通用 SQL
    解析器。验证语句数量与建表顺序后才执行，避免把旧库的 USE 带入新库。
    """
    statements = [part.strip() for part in path.read_text(encoding="utf-8").split(";") if part.strip()]
    if len(statements) != 4 or not re.fullmatch(r"USE\s+r2t_tpch", statements[0], re.IGNORECASE):
        raise ValueError("schema.sql 结构已变化，需要重新检查导入脚本")
    definitions = statements[1:]
    for table, statement in zip(TABLES, definitions, strict=True):
        if not re.match(rf"CREATE\s+TABLE\s+{table}\s*\(", statement, re.IGNORECASE):
            raise ValueError(f"预期的建表语句为 CREATE TABLE {table}")
    return definitions


def iter_tbl_batches(path: Path, num_columns: int, batch_size: int):
    """每次只保留一个批次；字段保留为字符串，交由 MySQL 转为表中类型。"""
    if batch_size <= 0:
        raise ValueError("batch_size 必须大于零")
    batch = []
    with path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            fields = line.rstrip("\r\n").split("|")
            # DBGEN 每行以 | 结束，因此 split 后应多出最后一个空字符串。
            if len(fields) != num_columns + 1 or fields[-1] != "":
                raise ValueError(f"{path.name} 第 {line_number} 行字段数或行尾格式错误")
            batch.append(tuple(fields[:-1]))
            if len(batch) == batch_size:
                yield batch
                batch = []
    if batch:
        yield batch


def load_table(cursor, table: str, path: Path, batch_size: int) -> int:
    """从刚创建的表读取列顺序，避免另外维护一份可能不一致的列清单。"""
    cursor.execute(f"SHOW COLUMNS FROM `{table}`")
    columns = [row[0] for row in cursor.fetchall()]
    names = ", ".join(f"`{name}`" for name in columns)
    placeholders = ", ".join(["%s"] * len(columns))
    sql = f"INSERT INTO `{table}` ({names}) VALUES ({placeholders})"
    total = 0
    next_progress = 50000
    for batch in iter_tbl_batches(path, len(columns), batch_size):
        cursor.executemany(sql, batch)
        if cursor.rowcount != len(batch):
            raise RuntimeError(f"{table} 批次写入行数不一致")
        total += len(batch)
        if total >= next_progress:
            print(f"{table}: 已写入 {total} 行（尚未提交）", flush=True)
            next_progress = (total // 50000 + 1) * 50000
    print(f"{table}: 文件共 {total} 行，读取和写入完成", flush=True)
    return total


def verify_data(cursor, file_counts: dict[str, int]) -> None:
    """提交前核对文件行数、数据库行数及两条外键关联。"""
    for table, file_count in file_counts.items():
        cursor.execute(f"SELECT COUNT(*) FROM `{table}`")
        actual = cursor.fetchone()[0]
        if actual != file_count:
            raise RuntimeError(f"{table}: 数据库 {actual} 行，文件 {file_count} 行")
        print(f"{table}: 行数核对通过（{actual}）", flush=True)

    cursor.execute("""
        SELECT
            (SELECT COUNT(*) FROM orders o LEFT JOIN customer c
             ON o.o_custkey = c.c_custkey WHERE c.c_custkey IS NULL),
            (SELECT COUNT(*) FROM lineitem l LEFT JOIN orders o
             ON l.l_orderkey = o.o_orderkey WHERE o.o_orderkey IS NULL)
    """)
    orphan_orders, orphan_lines = cursor.fetchone()
    if orphan_orders or orphan_lines:
        raise RuntimeError(f"关联校验失败：孤立订单 {orphan_orders}，孤立明细 {orphan_lines}")
    print("关联校验通过：孤立订单 0，孤立明细 0", flush=True)


