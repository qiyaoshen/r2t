"""早期 SF=0.01 教学脚本；新规模请使用 load_tpch.py。"""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def main():
    from pathlib import Path

    data_file = (
        Path(__file__).resolve().parent.parent.parent
        / "data"
        / "sf0.01"
        / "customer.tbl"
    )

    rows = []

    with data_file.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            fields = line.rstrip("\r\n").split("|")

            # 每行最后的 | 会产生一个额外的空字符串。
            if len(fields) != 9 or fields[-1] != "":
                raise ValueError(f"第 {line_number} 行格式不正确")

            rows.append(tuple(fields[:-1]))

    print(f"读取到 {len(rows)} 条客户记录")

    from r2t.database.connection import connect_database

    sql = """
    INSERT INTO customer (
        c_custkey, c_name, c_address, c_nationkey,
        c_phone, c_acctbal, c_mktsegment, c_comment
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """

    with connect_database("r2t_tpch", autocommit=False) as connection:
        try:
            with connection.cursor() as cursor:
                cursor.executemany(sql, rows)
                inserted = cursor.rowcount

            connection.commit()
            print(f"成功插入 {inserted} 条客户记录")
        except Exception:
            connection.rollback()
            raise


if __name__ == "__main__":
    main()
