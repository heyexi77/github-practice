"""SQLite 连接与建表（按 docs/api-contract.md v0.1）。

数据库文件默认是项目目录下的 app.db；环境变量 APP_DB 可以改（测试用 smoke.db）。
"""
import os
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("APP_DB") or os.path.join(BASE, "app.db")
SCHEMA_PATH = os.path.join(BASE, "schema.sql")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        script = f.read()
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(script)
        conn.commit()
    finally:
        conn.close()
