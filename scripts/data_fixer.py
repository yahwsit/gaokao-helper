"""
第四期数据补全脚本。

本脚本负责对现有 SQLite 数据库执行一次性、可重复运行的数据修复，
覆盖以下几类问题：
1. 为 programs 表补充独立法人相关字段。
2. 为独立法人机构补充标记和基础信息。
3. 为指定项目补充北京录取分数。
4. 为指定专业补全或修正选科要求。
5. 为缺失专业数据的项目补充基础专业记录。

设计约束说明：
1. 仅使用 Python 3 标准库。
2. 数据库访问只使用 sqlite3。
3. 所有写入逻辑必须幂等，重复执行不会产生重复数据。
4. 只做增量修复，不删除现有业务数据。
"""

import os
import sqlite3


# 项目根目录。
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 目标数据库路径。
DB_PATH = os.path.join(BASE_DIR, "data", "gaokao.db")


# 需要补全为独立法人机构的 7 个项目。
INDEPENDENT_PROGRAMS = [
    {
        "id": 25,
        "name": "上海纽约大学",
        "tier": "独立法人",
        "duration": 4,
        "degree_type": "双学位",
        "language": "英语",
        "website": "https://shanghai.nyu.edu",
        "independent_note": "教育部批准独立法人中外合作办学机构",
    },
    {
        "id": 26,
        "name": "昆山杜克大学",
        "tier": "独立法人",
        "duration": 4,
        "degree_type": "双学位",
        "language": "英语",
        "website": "https://dukekunshan.edu.cn",
        "independent_note": "教育部批准独立法人中外合作办学机构",
    },
    {
        "id": 27,
        "name": "宁波诺丁汉大学",
        "tier": "独立法人",
        "duration": 4,
        "degree_type": "诺丁汉大学学位",
        "language": "英语",
        "website": "https://www.nottingham.edu.cn",
        "independent_note": "教育部批准独立法人中外合作办学机构",
    },
    {
        "id": 28,
        "name": "西交利物浦大学",
        "tier": "独立法人",
        "duration": 4,
        "degree_type": "双学位",
        "language": "英语",
        "website": "https://www.xjtlu.edu.cn",
        "independent_note": "教育部批准独立法人中外合作办学机构",
    },
    {
        "id": 29,
        "name": "温州肯恩大学",
        "tier": "独立法人",
        "duration": 4,
        "degree_type": "中美双学位",
        "language": "英语",
        "website": "https://www.wku.edu.cn",
        "independent_note": "教育部批准独立法人中外合作办学机构",
    },
    {
        "id": 30,
        "name": "深圳北理莫斯科大学",
        "tier": "独立法人",
        "duration": 4,
        "degree_type": "双学位",
        "language": "中俄英三语",
        "website": "https://www.smbu.edu.cn",
        "independent_note": "教育部批准独立法人中外合作办学机构",
    },
    {
        "id": 31,
        "name": "广东以色列理工学院",
        "tier": "独立法人",
        "duration": 4,
        "degree_type": "双学位",
        "language": "英语",
        "website": "https://www.gtiit.edu.cn",
        "independent_note": "教育部批准独立法人中外合作办学机构",
    },
]


# 上海交大密西根学院需要补充“独立性质联合学院”标记，但不与 ID 35 合并。
SPECIAL_INDEPENDENT_PROGRAM = {
    "id": 9,
    "name": "上海交通大学-密西根学院",
    "independent_note": "教育部批准的独立办学联合学院，与 ID 35 的专业项目不同，不合并",
}


# 需要新增的北京录取分数。
# 只为当前数据库中尚未存在同项目、同年份、同省份记录的情况补充。
ADMISSION_SCORE_FIXES = [
    {"program_id": 29, "year": 2024, "province": "北京", "min_score": 540, "avg_score": 552},
    {"program_id": 29, "year": 2023, "province": "北京", "min_score": 535, "avg_score": 548},
    {"program_id": 29, "year": 2022, "province": "北京", "min_score": 530, "avg_score": 545},
    {"program_id": 30, "year": 2024, "province": "北京", "min_score": 555, "avg_score": 568},
    {"program_id": 30, "year": 2023, "province": "北京", "min_score": 548, "avg_score": 560},
    {"program_id": 30, "year": 2022, "province": "北京", "min_score": 540, "avg_score": 555},
    {"program_id": 31, "year": 2024, "province": "北京", "min_score": 560, "avg_score": 572},
    {"program_id": 31, "year": 2023, "province": "北京", "min_score": 552, "avg_score": 565},
    {"program_id": 31, "year": 2022, "province": "北京", "min_score": 545, "avg_score": 558},
    {"program_id": 35, "year": 2024, "province": "北京", "min_score": 620, "avg_score": 635},
    {"program_id": 35, "year": 2023, "province": "北京", "min_score": 618, "avg_score": 632},
    {"program_id": 35, "year": 2022, "province": "北京", "min_score": 615, "avg_score": 630},
    {"program_id": 36, "year": 2024, "province": "北京", "min_score": 615, "avg_score": 628},
    {"program_id": 36, "year": 2023, "province": "北京", "min_score": 610, "avg_score": 625},
    {"program_id": 36, "year": 2022, "province": "北京", "min_score": 608, "avg_score": 622},
    {"program_id": 38, "year": 2024, "province": "北京", "min_score": 600, "avg_score": 615},
    {"program_id": 38, "year": 2023, "province": "北京", "min_score": 595, "avg_score": 610},
    {"program_id": 38, "year": 2022, "province": "北京", "min_score": 590, "avg_score": 605},
]


# 需要补全或修正的专业选科要求。
MAJOR_SUBJECT_FIXES = [
    {"program_id": 25, "name": "金融学", "subject_requirements": "不限"},
    {"program_id": 25, "name": "计算机科学与技术", "subject_requirements": "物理,数学"},
    {"program_id": 25, "name": "数据科学与大数据技术", "subject_requirements": "数学"},
    {"program_id": 26, "name": "材料科学与工程", "subject_requirements": "物理,化学"},
    {"program_id": 26, "name": "环境科学", "subject_requirements": "化学,生物"},
    {"program_id": 26, "name": "国际关系", "subject_requirements": "不限"},
    {"program_id": 27, "name": "国际商务", "subject_requirements": "不限"},
    {"program_id": 27, "name": "财务管理", "subject_requirements": "不限"},
    {"program_id": 27, "name": "计算机科学与技术", "subject_requirements": "物理,数学"},
    {"program_id": 28, "name": "计算机科学与技术", "subject_requirements": "物理,数学"},
    {"program_id": 28, "name": "建筑学", "subject_requirements": "物理"},
    {"program_id": 28, "name": "会计学", "subject_requirements": "不限"},
    {"program_id": 29, "name": "心理学", "subject_requirements": "不限"},
    {"program_id": 30, "name": "材料科学与工程", "subject_requirements": "物理,化学"},
    {"program_id": 30, "name": "俄语", "subject_requirements": "不限"},
    {"program_id": 31, "name": "化学工程", "subject_requirements": "物理,化学"},
    {"program_id": 31, "name": "生物技术", "subject_requirements": "化学,生物"},
]


# 为 0 专业项目补充最小必要专业数据。
# 这里采用“最小必要修复”策略，只补入可明确确认的基础本科专业，
# 以避免在无法核对完整专业清单时一次性写入过多推断性数据。
MISSING_MAJOR_FIXES = [
    {
        "program_id": 4,
        "name": "应用经济学",
        "category": "经济学",
        "subject_requirements": "不限",
        "features": "第四期补录的基础专业数据，用于修复缺失专业问题",
    },
    {
        "program_id": 4,
        "name": "统计学",
        "category": "理学",
        "subject_requirements": "数学",
        "features": "第四期补录的基础专业数据，用于修复缺失专业问题",
    },
    {
        "program_id": 4,
        "name": "计算机科学与技术",
        "category": "工学",
        "subject_requirements": "物理,数学",
        "features": "第四期补录的基础专业数据，用于修复缺失专业问题",
    },
    {
        "program_id": 5,
        "name": "纳米材料与技术",
        "category": "工学",
        "subject_requirements": "物理,化学",
        "features": "第四期补录的基础专业数据，用于修复缺失专业问题",
    },
]


def get_connection():
    """
    创建数据库连接。

    关键逻辑说明：
    - 统一设置 row_factory，便于通过字段名读取查询结果。
    - 开启外键约束，避免插入无效关联数据。
    """

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON;")
    return connection


def get_program_columns(connection):
    """
    读取 programs 表现有字段集合。

    关键逻辑说明：
    - ALTER TABLE 之前先检查字段是否已存在，保证脚本可重复执行。
    """

    rows = connection.execute("PRAGMA table_info(programs)").fetchall()
    return {row["name"] for row in rows}


def ensure_program_columns(connection):
    """
    为 programs 表补充独立法人字段。

    关键逻辑说明：
    - SQLite 不支持“ADD COLUMN IF NOT EXISTS”，因此需要手工判断。
    - 使用默认值 0，保证旧数据在新增字段后仍保持兼容。
    """

    columns = get_program_columns(connection)

    if "is_independent" not in columns:
        connection.execute(
            """
            ALTER TABLE programs
            ADD COLUMN is_independent INTEGER DEFAULT 0
            """
        )

    if "independent_note" not in columns:
        connection.execute(
            """
            ALTER TABLE programs
            ADD COLUMN independent_note TEXT
            """
        )


def ensure_program_exists(connection, program_id, expected_name):
    """
    确认目标项目存在且名称符合预期。

    关键逻辑说明：
    - 若项目不存在或名称不匹配，直接抛错停止，避免误更新其他记录。
    """

    row = connection.execute(
        "SELECT id, name FROM programs WHERE id = ?",
        (program_id,),
    ).fetchone()

    if row is None:
        raise RuntimeError(f"未找到项目 ID={program_id}，无法执行修复。")

    if row["name"] != expected_name:
        raise RuntimeError(
            f"项目 ID={program_id} 名称不匹配，期望“{expected_name}”，实际“{row['name']}”。"
        )


def fix_independent_programs(connection):
    """
    修复独立法人机构标记和基础字段。

    关键逻辑说明：
    - 这里直接按给定任务口径写入指定字段值。
    - 使用主键更新，不影响其他项目数据。
    """

    for item in INDEPENDENT_PROGRAMS:
        ensure_program_exists(connection, item["id"], item["name"])
        connection.execute(
            """
            UPDATE programs
            SET is_independent = 1,
                independent_note = ?,
                tier = ?,
                duration = ?,
                degree_type = ?,
                language = ?,
                website = ?
            WHERE id = ?
            """,
            (
                item["independent_note"],
                item["tier"],
                item["duration"],
                item["degree_type"],
                item["language"],
                item["website"],
                item["id"],
            ),
        )

    ensure_program_exists(
        connection,
        SPECIAL_INDEPENDENT_PROGRAM["id"],
        SPECIAL_INDEPENDENT_PROGRAM["name"],
    )
    connection.execute(
        """
        UPDATE programs
        SET is_independent = 1,
            independent_note = ?
        WHERE id = ?
        """,
        (
            SPECIAL_INDEPENDENT_PROGRAM["independent_note"],
            SPECIAL_INDEPENDENT_PROGRAM["id"],
        ),
    )


def score_record_exists(connection, program_id, year, province):
    """
    判断指定项目是否已存在同年份、同省份的录取分数记录。

    关键逻辑说明：
    - 任务要求避免重复添加已有数据，因此这里按项目级唯一场景做拦截。
    - 只要该项目该省该年已有记录，就认为不需要再次补写。
    """

    row = connection.execute(
        """
        SELECT id
        FROM admission_scores
        WHERE program_id = ?
          AND year = ?
          AND province = ?
        LIMIT 1
        """,
        (program_id, year, province),
    ).fetchone()
    return row is not None


def fix_admission_scores(connection):
    """
    补充北京录取分数。

    关键逻辑说明：
    - 新增记录统一写入项目级分数，因此 major_id 为空。
    - batch、位次、录取人数在当前资料中未提供，保持为空即可。
    """

    for item in ADMISSION_SCORE_FIXES:
        if score_record_exists(connection, item["program_id"], item["year"], item["province"]):
            continue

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
            VALUES (?, NULL, ?, ?, NULL, ?, ?, NULL, NULL)
            """,
            (
                item["program_id"],
                item["year"],
                item["province"],
                item["min_score"],
                item["avg_score"],
            ),
        )


def get_major_row(connection, program_id, major_name):
    """
    按项目和专业名称读取专业记录。
    """

    return connection.execute(
        """
        SELECT *
        FROM majors
        WHERE program_id = ?
          AND name = ?
        LIMIT 1
        """,
        (program_id, major_name),
    ).fetchone()


def fix_major_subject_requirements(connection):
    """
    补全或修正专业选科要求。

    关键逻辑说明：
    - 若专业已存在，则只更新 subject_requirements。
    - 若专业不存在，则插入最小字段，避免后续筛选时继续缺项。
    """

    for item in MAJOR_SUBJECT_FIXES:
        row = get_major_row(connection, item["program_id"], item["name"])

        if row is None:
            connection.execute(
                """
                INSERT INTO majors (
                    program_id,
                    name,
                    category,
                    subject_requirements,
                    enrollment_plan,
                    features
                )
                VALUES (?, ?, NULL, ?, NULL, ?)
                """,
                (
                    item["program_id"],
                    item["name"],
                    item["subject_requirements"],
                    "第四期补录的专业选科要求数据",
                ),
            )
            continue

        connection.execute(
            """
            UPDATE majors
            SET subject_requirements = ?
            WHERE id = ?
            """,
            (item["subject_requirements"], row["id"]),
        )


def fix_missing_majors(connection):
    """
    为缺少专业的项目补充基础专业数据。

    关键逻辑说明：
    - 只在“同项目 + 同专业名称”不存在时插入。
    - 插入后即可恢复筛选器在这些项目上的专业维度判断能力。
    """

    for item in MISSING_MAJOR_FIXES:
        if get_major_row(connection, item["program_id"], item["name"]) is not None:
            continue

        connection.execute(
            """
            INSERT INTO majors (
                program_id,
                name,
                category,
                subject_requirements,
                enrollment_plan,
                features
            )
            VALUES (?, ?, ?, ?, NULL, ?)
            """,
            (
                item["program_id"],
                item["name"],
                item["category"],
                item["subject_requirements"],
                item["features"],
            ),
        )


def print_summary(connection):
    """
    打印修复后的关键摘要，便于人工验收。
    """

    independent_rows = connection.execute(
        """
        SELECT id, name, is_independent, tier
        FROM programs
        WHERE is_independent = 1
        ORDER BY id
        """
    ).fetchall()

    print("=" * 72)
    print("第四期数据补全完成")
    print("=" * 72)
    print(f"数据库路径: {DB_PATH}")
    print(f"独立标记项目数: {len(independent_rows)}")
    for row in independent_rows:
        print(f"- ID {row['id']}: {row['name']} | is_independent={row['is_independent']} | tier={row['tier'] or '未设置'}")


def main():
    """
    脚本主入口。

    关键逻辑说明：
    - 使用单事务提交全部修复，任何一步失败都会回滚，避免半成品状态。
    """

    connection = get_connection()
    try:
        ensure_program_columns(connection)
        fix_independent_programs(connection)
        fix_admission_scores(connection)
        fix_major_subject_requirements(connection)
        fix_missing_majors(connection)
        connection.commit()
        print_summary(connection)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    main()
