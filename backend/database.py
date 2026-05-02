"""
数据库初始化模块。

本模块负责创建高考报名辅助系统第一期所需的 SQLite 数据库、数据表和索引。
模块设计目标：
1. 仅使用 Python 3 标准库。
2. 文件可单独运行，执行后自动创建数据库结构。
3. 对外提供可复用的数据库连接和初始化函数，供迁移脚本、筛选脚本调用。
"""

import os
import sqlite3
from typing import Optional


# 当前文件所在目录的上一级目录，即项目根目录。
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 数据目录路径。
DATA_DIR = os.path.join(BASE_DIR, "data")

# SQLite 数据库文件路径。
DB_PATH = os.path.join(DATA_DIR, "gaokao.db")


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """
    创建并返回 SQLite 数据库连接。

    参数说明：
    - db_path: 可选，自定义数据库文件路径。
      如果不传，则默认连接项目中的 data/gaokao.db。

    返回值说明：
    - 返回 sqlite3.Connection 对象。

    关键逻辑说明：
    - 统一设置 row_factory 为 sqlite3.Row，便于后续通过字段名读取列值。
    - 打开 foreign_keys 约束，确保外键关系在写入时得到校验。
    """

    target_path = db_path or DB_PATH
    connection = sqlite3.connect(target_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON;")
    return connection


def ensure_data_dir() -> None:
    """
    确保数据目录存在。

    参数说明：
    - 无。

    返回值说明：
    - 无。

    关键逻辑说明：
    - 在创建数据库文件之前，必须先确保 data/ 目录存在。
    - exist_ok=True 可以避免目录已存在时抛出异常。
    """

    os.makedirs(DATA_DIR, exist_ok=True)


def create_tables(connection: sqlite3.Connection) -> None:
    """
    创建项目所需的全部数据表。

    参数说明：
    - connection: 已建立的 SQLite 数据库连接对象。

    返回值说明：
    - 无。

    关键逻辑说明：
    - 使用 IF NOT EXISTS 避免重复执行建表时报错。
    - 表结构严格按照任务要求定义。
    - 外键关系明确指定，便于后续数据迁移和筛选关联查询。
    """

    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS programs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            chinese_partner TEXT,
            foreign_partner TEXT,
            partner_country TEXT,
            province TEXT,
            city TEXT,
            tier TEXT,
            program_type TEXT,
            duration INTEGER,
            degree_type TEXT,
            language TEXT,
            tuition INTEGER,
            website TEXT,
            approval_number TEXT,
            notes TEXT,
            is_independent INTEGER DEFAULT 0,
            independent_note TEXT
        );

        CREATE TABLE IF NOT EXISTS majors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            program_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            category TEXT,
            subject_requirements TEXT,
            enrollment_plan INTEGER,
            features TEXT,
            FOREIGN KEY (program_id) REFERENCES programs (id)
        );

        CREATE TABLE IF NOT EXISTS admission_scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            program_id INTEGER NOT NULL,
            major_id INTEGER,
            year INTEGER,
            province TEXT DEFAULT '北京',
            batch TEXT,
            min_score INTEGER,
            avg_score INTEGER,
            min_rank INTEGER,
            admission_count INTEGER,
            FOREIGN KEY (program_id) REFERENCES programs (id),
            FOREIGN KEY (major_id) REFERENCES majors (id)
        );

        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            estimated_min INTEGER,
            estimated_max INTEGER,
            estimated_score INTEGER,
            selected_subjects TEXT,
            language TEXT,
            preferred_provinces TEXT,
            max_tuition INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """
    )


def create_indexes(connection: sqlite3.Connection) -> None:
    """
    创建任务要求中的索引。

    参数说明：
    - connection: 已建立的 SQLite 数据库连接对象。

    返回值说明：
    - 无。

    关键逻辑说明：
    - 为高频关联和筛选字段建索引，提高迁移后查询效率。
    - 索引名称严格使用任务指定名称。
    """

    connection.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_majors_program
        ON majors (program_id);

        CREATE INDEX IF NOT EXISTS idx_scores_program
        ON admission_scores (program_id);

        CREATE INDEX IF NOT EXISTS idx_scores_major
        ON admission_scores (major_id);

        CREATE INDEX IF NOT EXISTS idx_scores_year_province
        ON admission_scores (year, province);
        """
    )


def initialize_database(db_path: Optional[str] = None) -> str:
    """
    初始化数据库文件、数据表和索引。

    参数说明：
    - db_path: 可选，自定义数据库文件路径。
      如果不传，则默认初始化项目中的 data/gaokao.db。

    返回值说明：
    - 返回最终初始化的数据库文件路径，方便调用方打印或复用。

    关键逻辑说明：
    - 统一串联“目录准备、连接数据库、建表、建索引、提交事务”几个步骤。
    - 使用 try/finally 确保数据库连接一定会被关闭。
    """

    ensure_data_dir()
    target_path = db_path or DB_PATH
    connection = get_connection(target_path)

    try:
        create_tables(connection)
        create_indexes(connection)
        connection.commit()
    finally:
        connection.close()

    return target_path


def main() -> None:
    """
    脚本入口函数。

    参数说明：
    - 无。

    返回值说明：
    - 无。

    关键逻辑说明：
    - 允许通过 `python backend/database.py` 直接初始化数据库。
    - 输出数据库路径，便于验证执行结果。
    """

    created_path = initialize_database()
    print("=" * 72)
    print("高考报名辅助系统 - 数据库初始化完成")
    print("=" * 72)
    print(f"数据库文件: {created_path}")


if __name__ == "__main__":
    main()
