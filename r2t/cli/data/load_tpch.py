"""新数据库导入入口；不会覆盖已有数据库。"""
import argparse
from pathlib import Path
from r2t.database.connection import connect_database
from r2t.database.loader import TABLES, SCHEMA_PATH, validate_database_name, read_table_definitions, load_table, verify_data

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--batch-size", type=int, default=1000)
    args = parser.parse_args()
    database = validate_database_name(args.database)
    if args.batch_size <= 0:
        parser.error("--batch-size 必须大于零")
    data_dir = args.data_dir.resolve()
    for table in TABLES:
        if not (data_dir / f"{table}.tbl").is_file():
            raise FileNotFoundError(data_dir / f"{table}.tbl")
    definitions = read_table_definitions(SCHEMA_PATH)

    # 沿用本项目已有的本机 MySQL 连接方式；不启用 LOCAL INFILE 或关闭外键。
    with connect_database(
        autocommit=False, raise_on_warnings=True,
    ) as connection:
        with connection.cursor() as cursor:
            # 不使用 IF NOT EXISTS：已存在时 CREATE 会直接失败，后续不会执行。
            cursor.execute(f"CREATE DATABASE `{database}` CHARACTER SET utf8mb4")
            connection.database = database
            for definition in definitions:
                cursor.execute(definition)
            print(f"已创建 {database} 及三张表", flush=True)

            # MySQL DDL 会隐式提交，不能随数据回滚；失败时保留新建空表供检查。
            # 三张表的 INSERT 则在同一事务中，全部校验通过后才统一提交。
            # https://dev.mysql.com/doc/refman/8.4/en/implicit-commit.html
            try:
                counts = {
                    table: load_table(cursor, table, data_dir / f"{table}.tbl", args.batch_size)
                    for table in TABLES
                }
                verify_data(cursor, counts)
                connection.commit()
            except BaseException:
                connection.rollback()
                print("导入未完成，数据事务已回滚；新数据库和表结构保留。", flush=True)
                raise
    print(f"导入及验证完成，已提交到 {database}", flush=True)


if __name__ == "__main__":
    main()
