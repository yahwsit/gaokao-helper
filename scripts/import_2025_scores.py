"""
第五期：导入 2025 年北京本科批中外合作办学项目投档线。

本脚本只负责向 admission_scores 表增量写入指定的 2025 年北京投档线，
不修改或删除历史分数数据，满足“可重复执行、不会重复插入”的要求。

实现原则说明：
1. 仅使用 Python 3 标准库和 sqlite3。
2. 通过 programs.name 进行项目匹配，兼容别名和模糊匹配场景。
3. 只插入 major_id 为空的项目级录取线记录。
4. 对同项目、同年份、同省份、同批次、同分数的记录做幂等去重。
5. 匹配不到项目时打印警告，但不中断整批导入。
"""

import os
import sqlite3
from typing import Dict, List, Optional, Sequence, Tuple


# 项目根目录，便于从任意位置执行脚本时都能正确定位数据库文件。
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 目标 SQLite 数据库路径。
DB_PATH = os.path.join(BASE_DIR, "data", "gaokao.db")


# 固定导入口径。
TARGET_YEAR = 2025
TARGET_PROVINCE = "北京"
TARGET_BATCH = "本科批"


# 第五期需要导入的北京投档线数据。
# group_name 字段只用于终端输出说明，不写入数据库，因为当前表结构没有专业组字段。
IMPORT_ITEMS = [
    {
        "label": "宁波诺丁汉大学",
        "match_names": ["宁波诺丁汉大学"],
        "scores": [
            {"group_name": "不限组", "min_score": 604},
            {"group_name": "物理+化学组", "min_score": 607},
            {"group_name": "思想政治组", "min_score": 610},
        ],
    },
    {
        "label": "西交利物浦大学",
        "match_names": ["西交利物浦大学"],
        "scores": [
            {"group_name": "不限组", "min_score": 607},
            {"group_name": "物理组", "min_score": 603},
            {"group_name": "物理+化学组", "min_score": 603},
        ],
    },
    {
        "label": "温州肯恩大学",
        "match_names": ["温州肯恩大学"],
        "scores": [
            {"group_name": "不限组", "min_score": 566},
        ],
    },
    {
        "label": "广东以色列理工学院",
        "match_names": ["广东以色列理工学院"],
        "scores": [
            {"group_name": "物理+化学组", "min_score": 590},
        ],
    },
    {
        "label": "北师香港浸会大学",
        "match_names": [
            "北师香港浸会大学",
            "北京师范大学-香港浸会大学联合国际学院",
        ],
        "scores": [
            {"group_name": "物理组", "min_score": 593},
            {"group_name": "物理+化学组", "min_score": 583},
            {"group_name": "不限组", "min_score": 578},
        ],
    },
    {
        "label": "北京工业大学",
        "match_names": ["北京工业大学-都柏林国际学院", "北京工业大学"],
        "scores": [
            {"group_name": "物理组", "min_score": 586},
            {"group_name": "物理+化学组", "min_score": 598},
        ],
    },
    {
        "label": "北京化工大学",
        "match_names": ["北京化工大学-伍伦贡大学", "北京化工大学"],
        "scores": [
            {"group_name": "物理+化学组", "min_score": 592},
        ],
    },
    {
        "label": "北京邮电大学",
        "match_names": ["北京邮电大学-伦敦大学玛丽女王学院", "北京邮电大学"],
        "scores": [
            {"group_name": "物理+化学组", "min_score": 641},
            {"group_name": "物理+化学组", "min_score": 628},
        ],
    },
    {
        "label": "北京理工大学",
        "match_names": ["北京理工大学-雷丁大学", "北京理工大学"],
        "scores": [
            {"group_name": "物理+化学组", "min_score": 640},
            {"group_name": "不限组", "min_score": 633},
        ],
    },
    {
        "label": "北京航空航天大学",
        "match_names": ["北京航空航天大学-中法工程师学院", "北京航空航天大学"],
        "scores": [
            {"group_name": "物理+化学组", "min_score": 651},
        ],
    },
]


def get_connection() -> sqlite3.Connection:
    """
    创建数据库连接。

    返回值说明：
    - 返回已开启外键约束、支持按列名读取结果的 sqlite3 连接对象。
    """

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON;")
    return connection


def fetch_program_by_exact_name(
    connection: sqlite3.Connection,
    program_name: str,
) -> Optional[sqlite3.Row]:
    """
    通过 programs.name 精确匹配项目。

    参数说明：
    - connection: 数据库连接。
    - program_name: 需要匹配的项目名称。

    返回值说明：
    - 匹配成功时返回一条项目记录。
    - 若未命中则返回 None。
    """

    return connection.execute(
        """
        SELECT id, name
        FROM programs
        WHERE name = ?
        LIMIT 1
        """,
        (program_name,),
    ).fetchone()


def fetch_program_by_like_name(
    connection: sqlite3.Connection,
    keyword: str,
) -> Optional[sqlite3.Row]:
    """
    通过 LIKE 进行兜底匹配。

    关键逻辑说明：
    - 先按“名称包含关键字”查询全部候选项。
    - 若候选结果唯一，则认为匹配成功。
    - 若候选结果为 0 条或多条，则返回 None，避免误绑到错误项目。
    """

    rows = connection.execute(
        """
        SELECT id, name
        FROM programs
        WHERE name LIKE ?
        ORDER BY id
        """,
        (f"%{keyword}%",),
    ).fetchall()

    if len(rows) == 1:
        return rows[0]
    return None


def resolve_program(
    connection: sqlite3.Connection,
    match_names: Sequence[str],
) -> Optional[sqlite3.Row]:
    """
    解析单条导入任务对应的项目记录。

    关键逻辑说明：
    - 优先尝试精确匹配，避免模糊匹配误伤。
    - 精确匹配全部失败后，再逐个关键字做唯一 LIKE 匹配。
    - 找到第一条可靠命中结果后立即返回。
    """

    for program_name in match_names:
        row = fetch_program_by_exact_name(connection, program_name)
        if row is not None:
            return row

    for keyword in match_names:
        row = fetch_program_by_like_name(connection, keyword)
        if row is not None:
            return row

    return None


def score_record_exists(
    connection: sqlite3.Connection,
    program_id: int,
    min_score: int,
) -> bool:
    """
    判断目标分数记录是否已经存在。

    关键逻辑说明：
    - 幂等判断口径使用“项目 + 年份 + 省份 + 批次 + 分数 + major_id 为空”。
    - 之所以把分数也纳入判断，是因为同一项目在同一年可能存在多条不同专业组投档线。
    """

    row = connection.execute(
        """
        SELECT id
        FROM admission_scores
        WHERE program_id = ?
          AND major_id IS NULL
          AND year = ?
          AND province = ?
          AND batch = ?
          AND min_score = ?
        LIMIT 1
        """,
        (program_id, TARGET_YEAR, TARGET_PROVINCE, TARGET_BATCH, min_score),
    ).fetchone()
    return row is not None


def insert_score_record(
    connection: sqlite3.Connection,
    program_id: int,
    min_score: int,
) -> None:
    """
    插入一条项目级录取线记录。

    关键逻辑说明：
    - 当前来源只提供最低分，因此 avg_score、min_rank、admission_count 均保持为空。
    - major_id 统一写入 NULL，符合任务要求。
    """

    connection.execute(
        """
        INSERT INTO admission_scores (
            program_id,
            major_id,
            year,
            province,
            batch,
            min_score,
            avg_score,
            min_rank,
            admission_count
        )
        VALUES (?, NULL, ?, ?, ?, ?, NULL, NULL, NULL)
        """,
        (program_id, TARGET_YEAR, TARGET_PROVINCE, TARGET_BATCH, min_score),
    )


def import_scores(connection: sqlite3.Connection) -> Dict[str, object]:
    """
    执行整批分数导入。

    返回值说明：
    - 返回导入统计信息，便于主函数统一打印摘要。
    """

    inserted_rows: List[Tuple[str, str, int]] = []
    skipped_rows: List[Tuple[str, str, int]] = []
    warnings: List[str] = []

    for item in IMPORT_ITEMS:
        program_row = resolve_program(connection, item["match_names"])

        if program_row is None:
            warnings.append(
                f"警告：未匹配到项目“{item['label']}”，已跳过其全部分数。"
            )
            continue

        for score_item in item["scores"]:
            group_name = score_item["group_name"]
            min_score = score_item["min_score"]

            if score_record_exists(connection, program_row["id"], min_score):
                skipped_rows.append((program_row["name"], group_name, min_score))
                continue

            insert_score_record(connection, program_row["id"], min_score)
            inserted_rows.append((program_row["name"], group_name, min_score))

    return {
        "inserted_rows": inserted_rows,
        "skipped_rows": skipped_rows,
        "warnings": warnings,
    }


def print_summary(result: Dict[str, object]) -> None:
    """
    打印导入摘要，便于人工核验。
    """

    inserted_rows: List[Tuple[str, str, int]] = result["inserted_rows"]  # type: ignore[assignment]
    skipped_rows: List[Tuple[str, str, int]] = result["skipped_rows"]  # type: ignore[assignment]
    warnings: List[str] = result["warnings"]  # type: ignore[assignment]

    print("=" * 72)
    print("第五期：2025 年北京投档线导入完成")
    print("=" * 72)
    print(f"数据库路径: {DB_PATH}")
    print(f"新增记录数: {len(inserted_rows)}")
    print(f"已存在跳过数: {len(skipped_rows)}")
    print(f"警告数: {len(warnings)}")

    if inserted_rows:
        print("-" * 72)
        print("新增明细：")
        for program_name, group_name, min_score in inserted_rows:
            print(f"- {program_name} | {group_name} | {TARGET_YEAR} | {TARGET_PROVINCE} | {min_score} 分")

    if skipped_rows:
        print("-" * 72)
        print("跳过明细：")
        for program_name, group_name, min_score in skipped_rows:
            print(f"- {program_name} | {group_name} | {TARGET_YEAR} | {TARGET_PROVINCE} | {min_score} 分")

    if warnings:
        print("-" * 72)
        for warning in warnings:
            print(warning)


def main() -> None:
    """
    脚本主入口。

    关键逻辑说明：
    - 使用单事务提交整批导入。
    - 任意异常都会触发回滚，避免数据库只写入一部分记录。
    """

    connection = get_connection()
    try:
        result = import_scores(connection)
        connection.commit()
        print_summary(result)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    main()
