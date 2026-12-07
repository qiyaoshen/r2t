"""早期 SF=0.01 教学脚本；新规模请使用 load_tpch.py。"""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def main():
    from pathlib import Path

    from r2t.database.connection import connect_database


    DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "sf0.01"


    def read_tbl(path, expected_columns):
        rows = []

        with path.open(encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                fields = line.rstrip("\r\n").split("|")

                if len(fields) != expected_columns + 1 or fields[-1] != "":
                    raise ValueError(
                        f"{path.name} 第 {line_number} 行格式不正确"
                    )

                rows.append(tuple(fields[:-1]))

        return rows

    TABLE_COLUMNS = {
        "orders": [
            "o_orderkey", "o_custkey", "o_orderstatus",
            "o_totalprice", "o_orderdate", "o_orderpriority",
            "o_clerk", "o_shippriority", "o_comment",
        ],
        "lineitem": [
            "l_orderkey", "l_partkey", "l_suppkey", "l_linenumber",
            "l_quantity", "l_extendedprice", "l_discount", "l_tax",
            "l_returnflag", "l_linestatus", "l_shipdate",
            "l_commitdate", "l_receiptdate", "l_shipinstruct",
            "l_shipmode", "l_comment",
        ],
    }

    BATCH_SIZE = 1000

    with connect_database("r2t_tpch", autocommit=False) as connection:
        try:
            with connection.cursor() as cursor:
                # 按这个顺序导入，满足外键依赖。
                for table in ("orders", "lineitem"):
                    columns = TABLE_COLUMNS[table]
                    rows = read_tbl(DATA_DIR / f"{table}.tbl", len(columns))

                    column_names = ", ".join(columns)
                    placeholders = ", ".join(["%s"] * len(columns))

                    sql = (
                        f"INSERT INTO {table} ({column_names}) "
                        f"VALUES ({placeholders})"
                    )

                    for start in range(0, len(rows), BATCH_SIZE):
                        batch = rows[start:start + BATCH_SIZE]
                        cursor.executemany(sql, batch)

                    print(f"{table}: 已写入 {len(rows)} 行，等待提交")

            connection.commit()
            print("两张表全部导入并提交成功")

        except Exception:
            connection.rollback()
            raise


if __name__ == "__main__":
    main()
