"""本机数据库连接的统一入口；导入本模块不创建连接。

保留现有本机默认设置，环境变量可覆盖；密码不会写入实验报告。
"""
import os
from mysql import connector


def connect_database(database: str | None = None, **options):
    """返回连接供 with 使用；事务行为由调用方明确传入。"""
    return connector.connect(
        host=os.getenv("R2T_DB_HOST", "127.0.0.1"),
        port=int(os.getenv("R2T_DB_PORT", "3306")),
        user=os.getenv("R2T_DB_USER", "root"),
        password=os.getenv("R2T_DB_PASSWORD", ""),
        **({"database": database} if database is not None else {}),
        **options,
    )
