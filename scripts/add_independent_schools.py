"""
第六期：补全独立法人学校与 2025 年北京投档线。

本脚本负责对现有 SQLite 数据库执行一次性、可重复运行的数据补录，
覆盖以下几类任务：
1. 将现有的北师香港浸会大学旧名称项目补充为独立法人机构。
2. 新增香港中文大学(深圳)、香港科技大学(广州)、香港城市大学(东莞)三所独立法人学校。
3. 为新增学校补充基础专业及选科要求。
4. 从指定 PDF 中提取 2025 年北京本科普通批投档线，并增量写入 admission_scores 表。

设计约束说明：
1. 数据库访问仅使用 Python 3 标准库 sqlite3。
2. PDF 解析按任务要求使用 fitz。
3. 所有写入逻辑均保持幂等，重复执行不会产生重复数据。
4. 只做增量补录，不删除既有业务数据。
"""

import os
import sqlite3
from typing import Dict, List, Optional, Sequence, Tuple

import fitz


# 项目根目录，便于从任意执行目录启动脚本时都能正确定位资源文件。
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# SQLite 数据库文件路径。
DB_PATH = os.path.join(BASE_DIR, "data", "gaokao.db")

# 任务中指定的 2025 年北京市高招本科普通批录取投档线 PDF 路径。
PDF_PATH = (
    "/Users/yangchunyu/.hermes/cache/documents/"
    "doc_b5b1ff436815_4-2025年北京市高招本科普通批录取投档线.pdf"
)

# 固定的录取线写入口径。
TARGET_YEAR = 2025
TARGET_PROVINCE = "北京"
TARGET_BATCH = "本科批"


# 需要修复为独立法人的现有项目。
# program_type 按任务要求仅在原字段为空时才补为“计划内本科”。
EXISTING_PROGRAM_FIX = {
    "id": 4,
    "name": "北京师范大学-香港浸会大学联合国际学院",
    "tier": "独立法人",
    "program_type_if_empty": "计划内本科",
    "is_independent": 1,
    "independent_note": "教育部批准独立法人中外合作办学机构",
}


# 需要新增的独立法人学校基础信息。
NEW_PROGRAMS = [
    {
        "name": "香港中文大学(深圳)",
        "chinese_partner": "香港中文大学",
        "foreign_partner": "香港中文大学",
        "partner_country": "中国香港",
        "province": "广东",
        "city": "深圳",
        "tier": "独立法人",
        "program_type": "计划内本科",
        "duration": 4,
        "degree_type": "香港中文大学学位",
        "language": "中英双语",
        "tuition": 115000,
        "website": "https://www.cuhk.edu.cn",
        "is_independent": 1,
        "independent_note": "教育部批准独立法人中外合作办学机构，香港与内地合作办学",
    },
    {
        "name": "香港科技大学(广州)",
        "chinese_partner": "香港科技大学",
        "foreign_partner": "香港科技大学",
        "partner_country": "中国香港",
        "province": "广东",
        "city": "广州",
        "tier": "独立法人",
        "program_type": "计划内本科",
        "duration": 4,
        "degree_type": "香港科技大学学位",
        "language": "中英双语",
        "tuition": 100000,
        "website": "https://www.hkust-gz.edu.cn",
        "is_independent": 1,
        "independent_note": "教育部批准独立法人中外合作办学机构，香港与内地合作办学",
    },
    {
        "name": "香港城市大学(东莞)",
        "chinese_partner": "香港城市大学",
        "foreign_partner": "香港城市大学",
        "partner_country": "中国香港",
        "province": "广东",
        "city": "东莞",
        "tier": "独立法人",
        "program_type": "计划内本科",
        "duration": 4,
        "degree_type": "香港城市大学学位",
        "language": "中英双语",
        "tuition": 95000,
        "website": "https://www.cityu-dg.edu.cn",
        "is_independent": 1,
        "independent_note": "教育部批准独立法人中外合作办学机构，2024年起招生",
    },
]


# 需要新增的基础专业数据。
# category 为便于筛选与展示补充的常见学科门类，不影响本期核心逻辑。
NEW_MAJORS = [
    {
        "program_name": "香港中文大学(深圳)",
        "name": "金融学",
        "category": "经济学",
        "subject_requirements": "不限",
    },
    {
        "program_name": "香港中文大学(深圳)",
        "name": "计算机科学与技术",
        "category": "工学",
        "subject_requirements": "物理,化学",
    },
    {
        "program_name": "香港中文大学(深圳)",
        "name": "数据科学与大数据技术",
        "category": "工学",
        "subject_requirements": "物理,化学",
    },
    {
        "program_name": "香港中文大学(深圳)",
        "name": "电子与计算机工程",
        "category": "工学",
        "subject_requirements": "物理,化学",
    },
    {
        "program_name": "香港中文大学(深圳)",
        "name": "国际商务",
        "category": "管理学",
        "subject_requirements": "不限",
    },
    {
        "program_name": "香港中文大学(深圳)",
        "name": "市场营销",
        "category": "管理学",
        "subject_requirements": "不限",
    },
    {
        "program_name": "香港科技大学(广州)",
        "name": "人工智能",
        "category": "工学",
        "subject_requirements": "物理,化学",
    },
    {
        "program_name": "香港科技大学(广州)",
        "name": "数据科学与大数据技术",
        "category": "工学",
        "subject_requirements": "物理,化学",
    },
    {
        "program_name": "香港科技大学(广州)",
        "name": "智能制造工程",
        "category": "工学",
        "subject_requirements": "物理,化学",
    },
    {
        "program_name": "香港城市大学(东莞)",
        "name": "计算机科学与技术",
        "category": "工学",
        "subject_requirements": "物理,化学",
    },
    {
        "program_name": "香港城市大学(东莞)",
        "name": "数据科学与大数据技术",
        "category": "工学",
        "subject_requirements": "物理,化学",
    },
    {
        "program_name": "香港城市大学(东莞)",
        "name": "材料科学与工程",
        "category": "工学",
        "subject_requirements": "物理,化学",
    },
    {
        "program_name": "香港城市大学(东莞)",
        "name": "智能制造工程",
        "category": "工学",
        "subject_requirements": "物理,化学",
    },
]


# 需要从 PDF 中提取 2025 北京投档线的学校配置。
# match_names 为 PDF 文本层中的目标院校名称或可接受别名。
# exclude_names 用于防止模糊搜索误命中同名合作项目。
PDF_SCORE_TARGETS = [
    {
        "program_name": "香港中文大学(深圳)",
        "match_names": ["香港中文大学(深圳)", "香港中文大学"],
        "exclude_names": ["中国人民大学-香港中文大学", "深圳大学-香港中文大学"],
    },
    {
        "program_name": "香港城市大学(东莞)",
        "match_names": ["香港城市大学(东莞)"],
        "exclude_names": [],
    },
    {
        "program_name": "北京师范大学-香港浸会大学联合国际学院",
        "match_names": ["北师香港浸会大学"],
        "exclude_names": [],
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


def ensure_existing_program(connection: sqlite3.Connection) -> None:
    """
    修复现有北师香港浸会大学记录的独立法人标记。

    关键逻辑说明：
    - 先校验主键与名称是否和任务描述一致，避免误改其他记录。
    - program_type 只在原值为空时补写“计划内本科”，严格遵守题目约束。
    - tier 与独立法人标记按任务要求直接覆盖写入。
    """

    row = connection.execute(
        """
        SELECT id, name, program_type
        FROM programs
        WHERE id = ?
        """,
        (EXISTING_PROGRAM_FIX["id"],),
    ).fetchone()

    if row is None:
        raise RuntimeError(
            f"未找到项目 ID={EXISTING_PROGRAM_FIX['id']}，无法修复北师香港浸会大学。"
        )

    if row["name"] != EXISTING_PROGRAM_FIX["name"]:
        raise RuntimeError(
            "项目 ID=4 名称与预期不一致，"
            f"期望“{EXISTING_PROGRAM_FIX['name']}”，实际“{row['name']}”。"
        )

    program_type_value = row["program_type"] or EXISTING_PROGRAM_FIX["program_type_if_empty"]

    connection.execute(
        """
        UPDATE programs
        SET is_independent = ?,
            independent_note = ?,
            tier = ?,
            program_type = ?
        WHERE id = ?
        """,
        (
            EXISTING_PROGRAM_FIX["is_independent"],
            EXISTING_PROGRAM_FIX["independent_note"],
            EXISTING_PROGRAM_FIX["tier"],
            program_type_value,
            EXISTING_PROGRAM_FIX["id"],
        ),
    )


def fetch_program_by_name(
    connection: sqlite3.Connection,
    program_name: str,
) -> Optional[sqlite3.Row]:
    """
    按项目名称精确读取 programs 表中的记录。
    """

    return connection.execute(
        """
        SELECT *
        FROM programs
        WHERE name = ?
        LIMIT 1
        """,
        (program_name,),
    ).fetchone()


def ensure_program(
    connection: sqlite3.Connection,
    program_data: Dict[str, object],
) -> int:
    """
    确保独立法人学校存在，若不存在则新增，若已存在则按本期口径更新。

    返回值说明：
    - 返回最终项目主键 ID，供后续专业与分数写入复用。

    关键逻辑说明：
    - 通过 programs.name 做幂等匹配，避免重复插入同名学校。
    - 若已有同名记录，则把本期明确提供的字段更新到目标值，保持数据一致。
    """

    existing_row = fetch_program_by_name(connection, str(program_data["name"]))

    field_values = (
        program_data["name"],
        program_data["chinese_partner"],
        program_data["foreign_partner"],
        program_data["partner_country"],
        program_data["province"],
        program_data["city"],
        program_data["tier"],
        program_data["program_type"],
        program_data["duration"],
        program_data["degree_type"],
        program_data["language"],
        program_data["tuition"],
        program_data["website"],
        program_data["is_independent"],
        program_data["independent_note"],
    )

    if existing_row is None:
        cursor = connection.execute(
            """
            INSERT INTO programs (
                name,
                chinese_partner,
                foreign_partner,
                partner_country,
                province,
                city,
                tier,
                program_type,
                duration,
                degree_type,
                language,
                tuition,
                website,
                is_independent,
                independent_note
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            field_values,
        )
        return int(cursor.lastrowid)

    connection.execute(
        """
        UPDATE programs
        SET chinese_partner = ?,
            foreign_partner = ?,
            partner_country = ?,
            province = ?,
            city = ?,
            tier = ?,
            program_type = ?,
            duration = ?,
            degree_type = ?,
            language = ?,
            tuition = ?,
            website = ?,
            is_independent = ?,
            independent_note = ?
        WHERE id = ?
        """,
        (
            program_data["chinese_partner"],
            program_data["foreign_partner"],
            program_data["partner_country"],
            program_data["province"],
            program_data["city"],
            program_data["tier"],
            program_data["program_type"],
            program_data["duration"],
            program_data["degree_type"],
            program_data["language"],
            program_data["tuition"],
            program_data["website"],
            program_data["is_independent"],
            program_data["independent_note"],
            existing_row["id"],
        ),
    )
    return int(existing_row["id"])


def ensure_major(
    connection: sqlite3.Connection,
    program_id: int,
    major_data: Dict[str, str],
) -> None:
    """
    确保指定学校下存在基础专业数据。

    关键逻辑说明：
    - 幂等判断口径使用“同项目 + 同专业名”。
    - 若专业已存在，则同步更新学科门类和选科要求，避免旧数据不一致。
    """

    row = connection.execute(
        """
        SELECT id
        FROM majors
        WHERE program_id = ?
          AND name = ?
        LIMIT 1
        """,
        (program_id, major_data["name"]),
    ).fetchone()

    features_text = "第六期补录的独立法人学校基础专业数据"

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
            VALUES (?, ?, ?, ?, NULL, ?)
            """,
            (
                program_id,
                major_data["name"],
                major_data["category"],
                major_data["subject_requirements"],
                features_text,
            ),
        )
        return

    connection.execute(
        """
        UPDATE majors
        SET category = ?,
            subject_requirements = ?,
            features = ?
        WHERE id = ?
        """,
        (
            major_data["category"],
            major_data["subject_requirements"],
            features_text,
            row["id"],
        ),
    )


def normalize_text(text: str) -> str:
    """
    对 PDF 文本做最小化归一化，便于后续匹配。

    关键逻辑说明：
    - 当前 PDF 文本层会混用全角加号、全角括号等字符。
    - 这里仅做与本任务匹配直接相关的轻量替换，避免过度处理造成误判。
    """

    return (
        text.replace("＋", "+")
        .replace("（", "(")
        .replace("）", ")")
        .replace("\u3000", " ")
    )


def find_school_rows_in_pdf(
    pdf_path: str,
    target: Dict[str, object],
) -> List[Dict[str, object]]:
    """
    在 PDF 文本层中搜索目标院校所在行，并提取投档分数。

    返回值说明：
    - 返回命中的行列表。
    - 每一项包含 page、school_name、group_name、subject_text、min_score、rank。

    关键逻辑说明：
    - 题目给出的 PDF 可以通过 fitz 直接读取成换行分隔的表格文本。
    - 每条学校记录在文本中固定呈现为：
      “院校代码 -> 学校名 -> 专业组 -> 其他要求 -> 总分 -> 排名”。
    - 因此只需在学校名行命中后，按相对偏移读取后续字段即可。
    """

    results: List[Dict[str, object]] = []
    match_names: Sequence[str] = target["match_names"]  # type: ignore[assignment]
    exclude_names: Sequence[str] = target["exclude_names"]  # type: ignore[assignment]

    document = fitz.open(pdf_path)
    try:
        for page_index in range(len(document)):
            page_text = normalize_text(document[page_index].get_text("text"))
            lines = [line.strip() for line in page_text.splitlines() if line.strip()]

            for line_index, line in enumerate(lines):
                if line not in match_names:
                    continue

                if any(exclude_name in line for exclude_name in exclude_names):
                    continue

                if line_index + 4 >= len(lines):
                    continue

                group_name = lines[line_index + 1]
                subject_text = lines[line_index + 2]
                min_score_text = lines[line_index + 3]
                rank_text = lines[line_index + 4]

                if not min_score_text.isdigit():
                    continue

                if not rank_text.isdigit():
                    continue

                results.append(
                    {
                        "page": page_index + 1,
                        "school_name": line,
                        "group_name": group_name,
                        "subject_text": subject_text,
                        "min_score": int(min_score_text),
                        "rank": int(rank_text),
                    }
                )
    finally:
        document.close()

    return results


def score_record_exists(
    connection: sqlite3.Connection,
    program_id: int,
    min_score: int,
) -> bool:
    """
    判断项目级 2025 北京本科批最低分记录是否已存在。

    关键逻辑说明：
    - 幂等判断口径使用“项目 + 年份 + 省份 + 批次 + 分数 + major_id 为空”。
    - 之所以把分数纳入判断，是因为同一学校在同一年可能存在多个专业组分数。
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
    插入一条项目级投档线记录。

    关键逻辑说明：
    - 当前来源 PDF 仅能稳定提取最低分与排名。
    - 按项目级写入时，major_id 保持为空，avg_score、admission_count 暂不补写。
    - min_rank 在当前表结构中可保留解析到的位次，但本期为保持与既有脚本一致，仍写 NULL。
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


def import_pdf_scores(
    connection: sqlite3.Connection,
) -> Dict[str, List[str]]:
    """
    从任务指定 PDF 中提取并写入投档线。

    返回值说明：
    - 返回包含 inserted、skipped、warnings 三类文本摘要的字典，便于统一打印。

    关键逻辑说明：
    - 仅处理任务中明确要求的三所学校。
    - 对于 PDF 文本层中未命中的学校，不猜测、不硬编码，直接输出警告。
    - 这样既满足基于原始 PDF 的可追溯性，也避免把错误分数写入数据库。
    """

    inserted: List[str] = []
    skipped: List[str] = []
    warnings: List[str] = []

    if not os.path.exists(PDF_PATH):
        warnings.append(f"警告：未找到 PDF 文件，已跳过分数导入：{PDF_PATH}")
        return {"inserted": inserted, "skipped": skipped, "warnings": warnings}

    for target in PDF_SCORE_TARGETS:
        program_row = fetch_program_by_name(connection, str(target["program_name"]))
        if program_row is None:
            warnings.append(
                f"警告：数据库中未找到项目“{target['program_name']}”，无法导入其投档线。"
            )
            continue

        school_rows = find_school_rows_in_pdf(PDF_PATH, target)
        if not school_rows:
            warnings.append(
                "警告：PDF 文本层中未命中学校“"
                f"{target['program_name']}”，本次未写入其 2025 北京投档线。"
            )
            continue

        for row in school_rows:
            min_score = int(row["min_score"])
            if score_record_exists(connection, int(program_row["id"]), min_score):
                skipped.append(
                    f"{program_row['name']} | 第{row['page']}页 | {row['group_name']} | {min_score} 分"
                )
                continue

            insert_score_record(connection, int(program_row["id"]), min_score)
            inserted.append(
                f"{program_row['name']} | 第{row['page']}页 | {row['group_name']} | {min_score} 分"
            )

    return {"inserted": inserted, "skipped": skipped, "warnings": warnings}


def build_program_id_map(
    connection: sqlite3.Connection,
) -> Dict[str, int]:
    """
    构建本期涉及学校名称到 program_id 的映射。
    """

    program_names = [item["name"] for item in NEW_PROGRAMS]
    program_names.append(EXISTING_PROGRAM_FIX["name"])

    id_map: Dict[str, int] = {}
    for program_name in program_names:
        row = fetch_program_by_name(connection, str(program_name))
        if row is not None:
            id_map[str(program_name)] = int(row["id"])
    return id_map


def print_summary(
    connection: sqlite3.Connection,
    score_result: Dict[str, List[str]],
) -> None:
    """
    打印执行摘要，便于人工验收。
    """

    independent_rows = connection.execute(
        """
        SELECT id, name, is_independent, tier, program_type
        FROM programs
        WHERE is_independent = 1
        ORDER BY id
        """
    ).fetchall()

    print("=" * 72)
    print("第六期：独立法人学校补录完成")
    print("=" * 72)
    print(f"数据库路径: {DB_PATH}")
    print(f"PDF路径: {PDF_PATH}")
    print(f"独立法人项目数: {len(independent_rows)}")
    print("-" * 72)
    for row in independent_rows:
        print(
            f"- ID {row['id']}: {row['name']} | "
            f"is_independent={row['is_independent']} | "
            f"tier={row['tier'] or '未设置'} | "
            f"program_type={row['program_type'] or '未设置'}"
        )

    print("-" * 72)
    print(f"新增分数记录数: {len(score_result['inserted'])}")
    print(f"已存在跳过数: {len(score_result['skipped'])}")
    print(f"警告数: {len(score_result['warnings'])}")

    if score_result["inserted"]:
        print("-" * 72)
        print("新增分数明细：")
        for line in score_result["inserted"]:
            print(f"- {line}")

    if score_result["skipped"]:
        print("-" * 72)
        print("已存在跳过明细：")
        for line in score_result["skipped"]:
            print(f"- {line}")

    if score_result["warnings"]:
        print("-" * 72)
        print("警告：")
        for line in score_result["warnings"]:
            print(f"- {line}")


def main() -> None:
    """
    脚本主入口。

    关键逻辑说明：
    - 采用单事务提交全部补录动作。
    - 任何一步失败都会回滚，避免数据库停留在半完成状态。
    """

    connection = get_connection()
    try:
        ensure_existing_program(connection)

        for program_data in NEW_PROGRAMS:
            ensure_program(connection, program_data)

        program_id_map = build_program_id_map(connection)

        for major_data in NEW_MAJORS:
            program_id = program_id_map.get(major_data["program_name"])
            if program_id is None:
                raise RuntimeError(
                    f"未找到学校“{major_data['program_name']}”，无法补录其专业数据。"
                )
            ensure_major(connection, program_id, major_data)

        score_result = import_pdf_scores(connection)
        connection.commit()
        print_summary(connection, score_result)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    main()
