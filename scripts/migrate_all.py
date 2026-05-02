"""
全量数据迁移脚本。

本脚本负责完成以下工作：
1. 初始化目标数据库结构。
2. 从 college.db 迁移大学级合作项目、专业和录取分数。
3. 从 unified_joint_programs.db 迁移独立法人机构项目、专业和录取分数。
4. 对 programs 按名称去重，避免重复导入。
5. 插入题目要求的默认考生信息。
6. 打印迁移统计结果，便于人工核对。

脚本仅依赖 Python 3 标准库，可单独运行。
"""

import os
import sqlite3
import sys
from typing import Dict, Optional, Set, Tuple


# 将项目根目录加入模块搜索路径，确保脚本可单独运行。
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(CURRENT_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from backend.database import DB_PATH, get_connection, initialize_database


# 源数据库 A：大学级合作项目数据库。
SOURCE_COLLEGE_DB = "/Users/yangchunyu/.hermes/hermes-agent/高考志愿筛选系统/data/college.db"

# 源数据库 B：独立法人机构数据库。
SOURCE_UNIFIED_DB = "/Users/yangchunyu/.hermes/hermes-agent/高考志愿筛选系统/data/unified_joint_programs.db"


def open_source_connection(db_path: str) -> sqlite3.Connection:
    """
    打开源数据库连接。

    参数说明：
    - db_path: 源数据库文件路径。

    返回值说明：
    - 返回 sqlite3.Connection 对象，并设置 row_factory 为 sqlite3.Row。

    关键逻辑说明：
    - 源数据库只读使用，但 sqlite3 标准连接已足够满足迁移需求。
    """

    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def reset_target_database() -> None:
    """
    重置目标数据库。

    参数说明：
    - 无。

    返回值说明：
    - 无。

    关键逻辑说明：
    - 为了保证每次迁移结果一致，先删除旧的 gaokao.db，再重新建库。
    - 这样可以避免多次运行脚本导致重复数据累积。
    """

    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    initialize_database()


def extract_chinese_partner(program_name: Optional[str]) -> Optional[str]:
    """
    从项目名称中提取中方院校名称。

    参数说明：
    - program_name: 完整项目名称，例如“北京邮电大学-伦敦大学玛丽女王学院”。

    返回值说明：
    - 返回提取出的中方院校名称。
    - 若原始名称为空，则返回 None。

    关键逻辑说明：
    - 根据任务要求，college.db 中的 name 使用 “-” 前部分作为中方院校。
    - 如果不存在连接符，则直接使用原名称，保证兼容性。
    """

    if not program_name:
        return None
    return program_name.split("-", 1)[0].strip()


def insert_program(
    target_connection: sqlite3.Connection,
    program_data: Tuple[object, ...],
) -> int:
    """
    向目标库插入一条 programs 记录。

    参数说明：
    - target_connection: 目标数据库连接。
    - program_data: 与 programs 表字段顺序一致的元组数据。

    返回值说明：
    - 返回新插入记录的主键 ID。

    关键逻辑说明：
    - 将插入 SQL 独立封装，便于多个来源复用。
    """

    cursor = target_connection.execute(
        """
        INSERT INTO programs (
            name, chinese_partner, foreign_partner, partner_country,
            province, city, tier, program_type, duration, degree_type,
            language, tuition, website, approval_number, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        program_data,
    )
    return cursor.lastrowid


def migrate_college_programs(
    source_connection: sqlite3.Connection,
    target_connection: sqlite3.Connection,
) -> Tuple[Dict[int, int], Dict[str, int], Dict[str, int]]:
    """
    迁移 college.db 中的项目数据。

    参数说明：
    - source_connection: college.db 源库连接。
    - target_connection: 目标数据库连接。

    返回值说明：
    - 第一个返回值：旧 university_id 到新 program_id 的映射。
    - 第二个返回值：项目名称到新 program_id 的映射。
    - 第三个返回值：迁移统计信息字典。

    关键逻辑说明：
    - college.db 的 universities 表直接映射为目标库 programs 表。
    - 若源库 program_type 为空，则按要求默认写入“计划内本科”。
    - notes 字段保留来源说明，便于后续追溯。
    """

    university_to_program: Dict[int, int] = {}
    name_to_program: Dict[str, int] = {}
    statistics = {
        "source_rows": 0,
        "inserted_rows": 0,
    }

    rows = source_connection.execute(
        """
        SELECT
            id, name, province, city, tier, partner_country, partner_university,
            program_type, approval_number, duration, degree_type, language,
            tuition, website
        FROM universities
        ORDER BY id
        """
    ).fetchall()

    statistics["source_rows"] = len(rows)

    for row in rows:
        new_program_id = insert_program(
            target_connection,
            (
                row["name"],
                extract_chinese_partner(row["name"]),
                row["partner_university"],
                row["partner_country"],
                row["province"],
                row["city"],
                row["tier"],
                row["program_type"] or "计划内本科",
                row["duration"],
                row["degree_type"],
                row["language"],
                row["tuition"],
                row["website"],
                row["approval_number"],
                "来源: college.db / universities",
            ),
        )
        university_to_program[row["id"]] = new_program_id
        name_to_program[row["name"]] = new_program_id
        statistics["inserted_rows"] += 1

    return university_to_program, name_to_program, statistics


def migrate_college_majors(
    source_connection: sqlite3.Connection,
    target_connection: sqlite3.Connection,
    university_to_program: Dict[int, int],
) -> Tuple[Dict[int, int], Dict[int, int]]:
    """
    迁移 college.db 中的专业数据。

    参数说明：
    - source_connection: college.db 源库连接。
    - target_connection: 目标数据库连接。
    - university_to_program: 源库 university_id 到目标库 program_id 的映射。

    返回值说明：
    - 第一个返回值：旧 major_id 到新 major_id 的映射。
    - 第二个返回值：迁移统计信息字典。

    关键逻辑说明：
    - majors 通过 university_id 挂接到迁移后的 program_id。
    - subject_requirements 等字段保留原值，供后续筛选使用。
    """

    major_to_new_major: Dict[int, int] = {}
    statistics = {
        "source_rows": 0,
        "inserted_rows": 0,
        "skipped_rows": 0,
    }

    rows = source_connection.execute(
        """
        SELECT id, university_id, name, category, subject_requirements,
               enrollment_plan, features
        FROM majors
        ORDER BY id
        """
    ).fetchall()

    statistics["source_rows"] = len(rows)

    for row in rows:
        new_program_id = university_to_program.get(row["university_id"])
        if new_program_id is None:
            statistics["skipped_rows"] += 1
            continue

        cursor = target_connection.execute(
            """
            INSERT INTO majors (
                program_id, name, category, subject_requirements,
                enrollment_plan, features
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                new_program_id,
                row["name"],
                row["category"],
                row["subject_requirements"],
                row["enrollment_plan"],
                row["features"],
            ),
        )
        major_to_new_major[row["id"]] = cursor.lastrowid
        statistics["inserted_rows"] += 1

    return major_to_new_major, statistics


def resolve_college_score_program_id(
    score_row: sqlite3.Row,
    university_to_program: Dict[int, int],
    major_to_university: Dict[int, int],
) -> Optional[int]:
    """
    解析 college.db 分数记录对应的目标 program_id。

    参数说明：
    - score_row: admission_scores 表中的一条记录。
    - university_to_program: 源库 university_id 到目标库 program_id 的映射。
    - major_to_university: 源库 major_id 到源库 university_id 的映射。

    返回值说明：
    - 返回匹配到的目标 program_id。
    - 如果无法解析，则返回 None。

    关键逻辑说明：
    - 先兼容任务中明确要求的异常写法：`university_id or major_id` 作为大学 ID。
    - 如果该值无法直接命中项目，再回退到“major_id 是专业 ID，需通过 majors.university_id 反查大学”。
    - 这样可以同时覆盖说明中的陷阱和源库里的真实数据分布。
    """

    raw_university_id = score_row["university_id"] or score_row["major_id"]
    direct_program_id = university_to_program.get(raw_university_id)
    if direct_program_id is not None:
        return direct_program_id

    source_university_id = major_to_university.get(score_row["major_id"])
    if source_university_id is None:
        return None
    return university_to_program.get(source_university_id)


def migrate_college_scores(
    source_connection: sqlite3.Connection,
    target_connection: sqlite3.Connection,
    university_to_program: Dict[int, int],
    major_to_new_major: Dict[int, int],
) -> Dict[str, int]:
    """
    迁移 college.db 中的录取分数数据。

    参数说明：
    - source_connection: college.db 源库连接。
    - target_connection: 目标数据库连接。
    - university_to_program: 源库 university_id 到目标库 program_id 的映射。
    - major_to_new_major: 源库 major_id 到目标库 major_id 的映射。

    返回值说明：
    - 返回迁移统计信息字典。

    关键逻辑说明：
    - 分数记录尽量同时保留 program_id 和 major_id，便于项目整体与专业级筛选。
    - 省份为空时按目标表默认值写入“北京”，与任务要求一致。
    """

    statistics = {
        "source_rows": 0,
        "inserted_rows": 0,
        "skipped_rows": 0,
    }

    major_rows = source_connection.execute(
        "SELECT id, university_id FROM majors"
    ).fetchall()
    major_to_university = {
        row["id"]: row["university_id"] for row in major_rows
    }

    score_rows = source_connection.execute(
        """
        SELECT id, university_id, major_id, year, province, batch,
               min_score, avg_score, min_rank, admission_count
        FROM admission_scores
        ORDER BY id
        """
    ).fetchall()

    statistics["source_rows"] = len(score_rows)

    for row in score_rows:
        program_id = resolve_college_score_program_id(
            row, university_to_program, major_to_university
        )
        if program_id is None:
            statistics["skipped_rows"] += 1
            continue

        target_connection.execute(
            """
            INSERT INTO admission_scores (
                program_id, major_id, year, province, batch,
                min_score, avg_score, min_rank, admission_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                program_id,
                major_to_new_major.get(row["major_id"]),
                row["year"],
                row["province"] or "北京",
                row["batch"],
                row["min_score"],
                row["avg_score"],
                row["min_rank"],
                row["admission_count"],
            ),
        )
        statistics["inserted_rows"] += 1

    return statistics


def migrate_unified_programs(
    source_connection: sqlite3.Connection,
    target_connection: sqlite3.Connection,
    existing_name_to_program: Dict[str, int],
) -> Tuple[Dict[int, int], Dict[str, int], Dict[str, int]]:
    """
    迁移 unified_joint_programs.db 中的项目数据，并按名称去重。

    参数说明：
    - source_connection: unified_joint_programs.db 源库连接。
    - target_connection: 目标数据库连接。
    - existing_name_to_program: 当前已存在的项目名称到 program_id 的映射。

    返回值说明：
    - 第一个返回值：源库旧 program_id 到目标库 program_id 的映射。
    - 第二个返回值：更新后的项目名称到 program_id 映射。
    - 第三个返回值：迁移统计信息字典。

    关键逻辑说明：
    - 按 programs.name 去重，已存在名称不重复插入。
    - 即便不插入新项目，也会建立旧 ID 到现有 program_id 的映射，确保 majors 和 scores 可继续关联。
    """

    source_program_to_target: Dict[int, int] = {}
    name_to_program = dict(existing_name_to_program)
    statistics = {
        "source_rows": 0,
        "inserted_rows": 0,
        "duplicate_rows": 0,
    }

    rows = source_connection.execute(
        """
        SELECT
            id, name, chinese_university, foreign_university, foreign_country,
            program_type, approval_number, duration, degree_type,
            teaching_language, annual_tuition, website, features,
            province, city
        FROM programs
        ORDER BY id
        """
    ).fetchall()

    statistics["source_rows"] = len(rows)

    for row in rows:
        existing_program_id = name_to_program.get(row["name"])
        if existing_program_id is not None:
            source_program_to_target[row["id"]] = existing_program_id
            statistics["duplicate_rows"] += 1
            continue

        new_program_id = insert_program(
            target_connection,
            (
                row["name"],
                row["chinese_university"],
                row["foreign_university"],
                row["foreign_country"],
                row["province"],
                row["city"],
                None,
                row["program_type"] or "计划内本科",
                row["duration"],
                row["degree_type"],
                row["teaching_language"],
                row["annual_tuition"],
                row["website"],
                row["approval_number"],
                row["features"] or "来源: unified_joint_programs.db / programs",
            ),
        )
        source_program_to_target[row["id"]] = new_program_id
        name_to_program[row["name"]] = new_program_id
        statistics["inserted_rows"] += 1

    return source_program_to_target, name_to_program, statistics


def migrate_unified_majors(
    source_connection: sqlite3.Connection,
    target_connection: sqlite3.Connection,
    source_program_to_target: Dict[int, int],
) -> Tuple[Dict[Tuple[str, str], int], Dict[str, int]]:
    """
    迁移 unified_joint_programs.db 中的专业数据。

    参数说明：
    - source_connection: unified_joint_programs.db 源库连接。
    - target_connection: 目标数据库连接。
    - source_program_to_target: 源库 program_id 到目标库 program_id 的映射。

    返回值说明：
    - 第一个返回值：`(program_name, major_name)` 到目标 major_id 的映射。
    - 第二个返回值：迁移统计信息字典。

    关键逻辑说明：
    - unified 源库的 scores 通过 program_name 和 major_name 关联，因此这里额外构建组合键映射。
    - 为避免同一 program 下重复专业名造成重复插入，使用集合去重。
    """

    program_names = {
        row["id"]: row["name"]
        for row in source_connection.execute("SELECT id, name FROM programs").fetchall()
    }
    program_major_to_target_major: Dict[Tuple[str, str], int] = {}
    seen_pairs: Set[Tuple[int, str]] = set()
    statistics = {
        "source_rows": 0,
        "inserted_rows": 0,
        "duplicate_rows": 0,
        "skipped_rows": 0,
    }

    rows = source_connection.execute(
        """
        SELECT program_id, name, category, subject_requirements, features
        FROM majors
        ORDER BY id
        """
    ).fetchall()

    statistics["source_rows"] = len(rows)

    for row in rows:
        target_program_id = source_program_to_target.get(row["program_id"])
        if target_program_id is None:
            statistics["skipped_rows"] += 1
            continue

        duplicate_key = (target_program_id, row["name"])
        program_name = program_names.get(row["program_id"])

        if duplicate_key in seen_pairs:
            statistics["duplicate_rows"] += 1
            continue

        cursor = target_connection.execute(
            """
            INSERT INTO majors (
                program_id, name, category, subject_requirements,
                enrollment_plan, features
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                target_program_id,
                row["name"],
                row["category"],
                row["subject_requirements"],
                None,
                row["features"],
            ),
        )
        seen_pairs.add(duplicate_key)
        if program_name:
            program_major_to_target_major[(program_name, row["name"])] = cursor.lastrowid
        statistics["inserted_rows"] += 1

    return program_major_to_target_major, statistics


def migrate_unified_scores(
    source_connection: sqlite3.Connection,
    target_connection: sqlite3.Connection,
    name_to_program: Dict[str, int],
    program_major_to_target_major: Dict[Tuple[str, str], int],
) -> Dict[str, int]:
    """
    迁移 unified_joint_programs.db 中的录取分数数据。

    参数说明：
    - source_connection: unified_joint_programs.db 源库连接。
    - target_connection: 目标数据库连接。
    - name_to_program: 项目名称到目标 program_id 的映射。
    - program_major_to_target_major: `(program_name, major_name)` 到目标 major_id 的映射。

    返回值说明：
    - 返回迁移统计信息字典。

    关键逻辑说明：
    - unified 源库的 scores 通过 program_name 匹配目标 programs。
    - 如果存在 major_name，则优先尝试挂接到对应专业。
    """

    statistics = {
        "source_rows": 0,
        "inserted_rows": 0,
        "skipped_rows": 0,
    }

    rows = source_connection.execute(
        """
        SELECT program_name, major_name, province, year, min_score, avg_score
        FROM scores
        ORDER BY id
        """
    ).fetchall()

    statistics["source_rows"] = len(rows)

    for row in rows:
        program_id = name_to_program.get(row["program_name"])
        if program_id is None:
            statistics["skipped_rows"] += 1
            continue

        target_connection.execute(
            """
            INSERT INTO admission_scores (
                program_id, major_id, year, province, batch,
                min_score, avg_score, min_rank, admission_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                program_id,
                program_major_to_target_major.get((row["program_name"], row["major_name"])),
                row["year"],
                row["province"] or "北京",
                None,
                row["min_score"],
                row["avg_score"],
                None,
                None,
            ),
        )
        statistics["inserted_rows"] += 1

    return statistics


def insert_default_student(target_connection: sqlite3.Connection) -> int:
    """
    插入默认考生信息。

    参数说明：
    - target_connection: 目标数据库连接。

    返回值说明：
    - 返回插入后的学生主键 ID。

    关键逻辑说明：
    - 脚本每次重建数据库，因此无需额外判断重复。
    - 学生信息严格按题目要求写入。
    """

    cursor = target_connection.execute(
        """
        INSERT INTO students (
            name, estimated_min, estimated_max, estimated_score,
            selected_subjects, language, preferred_provinces, max_tuition
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "yangchunyu之子",
            550,
            600,
            575,
            "物理,化学,生物",
            "英语",
            None,
            None,
        ),
    )
    return cursor.lastrowid


def fetch_target_counts(target_connection: sqlite3.Connection) -> Dict[str, int]:
    """
    读取目标库最终记录数。

    参数说明：
    - target_connection: 目标数据库连接。

    返回值说明：
    - 返回包含 programs、majors、admission_scores、students 四张表计数的字典。

    关键逻辑说明：
    - 统一汇总最终数据量，方便在终端输出和文档记录中复用。
    """

    table_names = ["programs", "majors", "admission_scores", "students"]
    counts: Dict[str, int] = {}
    for table_name in table_names:
        row = target_connection.execute(
            f"SELECT COUNT(*) AS total FROM {table_name}"
        ).fetchone()
        counts[table_name] = row["total"]
    return counts


def main() -> None:
    """
    脚本主入口。

    参数说明：
    - 无。

    返回值说明：
    - 无。

    关键逻辑说明：
    - 完整串联数据库重置、两套源库迁移、考生插入和统计打印。
    - 使用事务提交目标库写入。
    """

    reset_target_database()

    college_connection = open_source_connection(SOURCE_COLLEGE_DB)
    unified_connection = open_source_connection(SOURCE_UNIFIED_DB)
    target_connection = get_connection()

    try:
        university_to_program, name_to_program, college_program_stats = migrate_college_programs(
            college_connection, target_connection
        )
        major_to_new_major, college_major_stats = migrate_college_majors(
            college_connection, target_connection, university_to_program
        )
        college_score_stats = migrate_college_scores(
            college_connection,
            target_connection,
            university_to_program,
            major_to_new_major,
        )

        unified_program_to_target, name_to_program, unified_program_stats = migrate_unified_programs(
            unified_connection,
            target_connection,
            name_to_program,
        )
        unified_major_map, unified_major_stats = migrate_unified_majors(
            unified_connection,
            target_connection,
            unified_program_to_target,
        )
        unified_score_stats = migrate_unified_scores(
            unified_connection,
            target_connection,
            name_to_program,
            unified_major_map,
        )

        student_id = insert_default_student(target_connection)
        target_connection.commit()
        final_counts = fetch_target_counts(target_connection)
    finally:
        college_connection.close()
        unified_connection.close()
        target_connection.close()

    print("=" * 72)
    print("高考报名辅助系统 - 数据迁移完成")
    print("=" * 72)
    print(f"目标数据库: {DB_PATH}")
    print("")
    print("来源 A: college.db")
    print(
        f"  项目: 源 {college_program_stats['source_rows']} 条 -> 导入 {college_program_stats['inserted_rows']} 条"
    )
    print(
        f"  专业: 源 {college_major_stats['source_rows']} 条 -> 导入 {college_major_stats['inserted_rows']} 条，跳过 {college_major_stats['skipped_rows']} 条"
    )
    print(
        f"  分数: 源 {college_score_stats['source_rows']} 条 -> 导入 {college_score_stats['inserted_rows']} 条，跳过 {college_score_stats['skipped_rows']} 条"
    )
    print("")
    print("来源 B: unified_joint_programs.db")
    print(
        f"  项目: 源 {unified_program_stats['source_rows']} 条 -> 导入 {unified_program_stats['inserted_rows']} 条，重名跳过 {unified_program_stats['duplicate_rows']} 条"
    )
    print(
        f"  专业: 源 {unified_major_stats['source_rows']} 条 -> 导入 {unified_major_stats['inserted_rows']} 条，重复跳过 {unified_major_stats['duplicate_rows']} 条，无法关联跳过 {unified_major_stats['skipped_rows']} 条"
    )
    print(
        f"  分数: 源 {unified_score_stats['source_rows']} 条 -> 导入 {unified_score_stats['inserted_rows']} 条，跳过 {unified_score_stats['skipped_rows']} 条"
    )
    print("")
    print(f"默认考生已插入，student_id = {student_id}")
    print("")
    print("目标库最终统计")
    print(f"  programs: {final_counts['programs']}")
    print(f"  majors: {final_counts['majors']}")
    print(f"  admission_scores: {final_counts['admission_scores']}")
    print(f"  students: {final_counts['students']}")


if __name__ == "__main__":
    main()
