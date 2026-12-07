"""检查本地 MySQL 连接：python -m r2t.cli.check.connection。"""

import argparse

from r2t.database.connection import connect_database


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    with connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT VERSION()")
            version = cursor.fetchone()
            print(f"MySQL version: {version[0]}")


if __name__ == "__main__":
    main()
