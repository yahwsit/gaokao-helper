"""
第九期：从 2025 年北京本科普通批投档线 PDF 批量补齐中外合办项目。

脚本职责：
1. 使用 PyMuPDF 解析 PDF 中所有“中外合办”专业组记录。
2. 与 programs 表中已有项目做名称匹配，已存在的学校不重复新增。
3. 对未匹配学校新增 school-level 项目，并写入 2025 年北京投档线。
4. 通过 admission_scores 的唯一索引和 INSERT OR IGNORE 保证可重复执行。
"""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import fitz


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "gaokao.db")
PDF_PATH = (
    "/Users/yangchunyu/.hermes/cache/documents/"
    "doc_39ad0f048071_4-2025年北京市高招本科普通批录取投档线.pdf"
)

TARGET_YEAR = 2025
TARGET_PROVINCE = "北京"
TARGET_BATCH = "本科批"
SOURCE_NOTE = "来源：2025年北京投档线PDF；第九期批量新增中外合办项目"

DEFAULT_PROGRAM_TYPE = "计划内本科"
DEFAULT_IS_INDEPENDENT = 0

HEADER_OR_FOOTER_LINES = {
    "2025年北京市高招本科普通批录取投档线",
    "序号",
    "院校",
    "专业组",
    "总分",
    "排名",
    "其他要求",
    "景程生涯",
}

ALIASES: Dict[str, Sequence[str]] = {
    "北师香港浸会大学": ("北京师范大学-香港浸会大学联合国际学院",),
    "电子科技大学(沙河校区)": ("电子科技大学",),
}

TIER_985 = {
    "北京大学",
    "清华大学",
    "中国人民大学",
    "中国人民大学(苏州校区)",
    "北京航空航天大学",
    "北京理工大学",
    "北京师范大学",
    "中国农业大学",
    "中央民族大学",
    "南开大学",
    "天津大学",
    "大连理工大学",
    "大连理工大学(盘锦校区)",
    "东北大学",
    "东北大学秦皇岛分校",
    "吉林大学",
    "哈尔滨工业大学",
    "哈尔滨工业大学(威海)",
    "复旦大学",
    "同济大学",
    "上海交通大学",
    "南京大学",
    "东南大学",
    "浙江大学",
    "中国科学技术大学",
    "厦门大学",
    "山东大学",
    "中国海洋大学",
    "武汉大学",
    "华中科技大学",
    "中南大学",
    "中山大学",
    "华南理工大学",
    "四川大学",
    "重庆大学",
    "电子科技大学",
    "电子科技大学(沙河校区)",
    "西安交通大学",
    "西北工业大学",
    "西北农林科技大学",
}

TIER_211 = {
    "北京交通大学",
    "北京交通大学(威海校区)",
    "北京工业大学",
    "北京科技大学",
    "北京化工大学",
    "北京邮电大学",
    "北京林业大学",
    "北京外国语大学",
    "中国传媒大学",
    "中央财经大学",
    "对外经济贸易大学",
    "北京体育大学",
    "哈尔滨工程大学",
    "东北师范大学",
    "东北林业大学",
    "东北电力大学",
    "辽宁大学",
    "大连海事大学",
    "上海大学",
    "南京航空航天大学",
    "南京理工大学",
    "苏州大学",
    "河海大学",
    "江南大学",
    "中国矿业大学",
    "中国药科大学",
    "安徽大学",
    "合肥工业大学",
    "南昌大学",
    "中国地质大学(武汉)",
    "武汉理工大学",
    "华中师范大学",
    "中南财经政法大学",
    "西南大学",
    "西南交通大学",
    "西南财经大学",
    "西安电子科技大学",
    "河北工业大学",
}

CITY_BY_SCHOOL: Dict[str, str] = {
    "北京": "北京",
    "上海": "上海",
    "天津": "天津",
    "重庆": "重庆",
    "南京": "南京",
    "苏州": "苏州",
    "无锡": "无锡",
    "南通": "南通",
    "杭州": "杭州",
    "宁波": "宁波",
    "温州": "温州",
    "合肥": "合肥",
    "南昌": "南昌",
    "武汉": "武汉",
    "长沙": "长沙",
    "广州": "广州",
    "深圳": "深圳",
    "成都": "成都",
    "西安": "西安",
    "哈尔滨": "哈尔滨",
    "大连": "大连",
    "沈阳": "沈阳",
    "长春": "长春",
    "郑州": "郑州",
    "三亚": "三亚",
    "贵阳": "贵阳",
    "兰州": "兰州",
}


@dataclass(frozen=True)
class PdfRecord:
    seq: int
    code: str
    school: str
    group_code: str
    subject_group: str
    min_score: int
    min_rank: int
    requirements: str


@dataclass(frozen=True)
class Program:
    id: int
    name: str


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON;")
    return connection


def ensure_score_unique_index(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_scores_idempotent
        ON admission_scores (
          program_id,
          COALESCE(major_id, -1),
          year,
          province,
          COALESCE(batch, ''),
          min_score
        )
        """
    )


def clean_pdf_lines(pdf_path: str) -> List[str]:
    doc = fitz.open(pdf_path)
    lines: List[str] = []

    for page in doc:
        for raw_line in page.get_text("text").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line in HEADER_OR_FOOTER_LINES:
                continue
            if re.fullmatch(r"\d+\s*/\s*\d+", line):
                continue
            lines.append(line)

    return lines


def is_record_start(lines: Sequence[str], index: int) -> bool:
    return (
        index + 4 < len(lines)
        and re.fullmatch(r"\d{1,4}", lines[index]) is not None
        and re.fullmatch(r"\d{4}", lines[index + 1]) is not None
        and re.fullmatch(r"\d{2}", lines[index + 3]) is not None
    )


def is_score_line(line: str) -> bool:
    return re.fullmatch(r"\d{3}", line) is not None and 300 <= int(line) <= 750


def parse_pdf_records(pdf_path: str) -> List[PdfRecord]:
    lines = clean_pdf_lines(pdf_path)
    records: List[PdfRecord] = []
    index = 0

    while index < len(lines):
        if not is_record_start(lines, index):
            index += 1
            continue

        seq = int(lines[index])
        code = lines[index + 1]
        school = lines[index + 2]
        group_code = lines[index + 3]

        cursor = index + 4
        subject_parts: List[str] = []
        while cursor < len(lines) and not is_score_line(lines[cursor]):
            subject_parts.append(lines[cursor])
            cursor += 1

        if cursor + 1 >= len(lines) or not re.fullmatch(r"\d+", lines[cursor + 1]):
            index += 1
            continue

        min_score = int(lines[cursor])
        min_rank = int(lines[cursor + 1])
        cursor += 2

        requirement_parts: List[str] = []
        while cursor < len(lines) and not is_record_start(lines, cursor):
            requirement_parts.append(lines[cursor])
            cursor += 1

        records.append(
            PdfRecord(
                seq=seq,
                code=code,
                school=school,
                group_code=group_code,
                subject_group="".join(subject_parts),
                min_score=min_score,
                min_rank=min_rank,
                requirements=" ".join(requirement_parts),
            )
        )
        index = cursor

    return records


def normalize_name(value: str) -> str:
    return (
        value.replace(" ", "")
        .replace("　", "")
        .replace("（", "(")
        .replace("）", ")")
        .replace("＋", "+")
    )


def base_school_name(school: str) -> str:
    normalized = normalize_name(school)
    normalized = re.sub(r"\(.+?\)", "", normalized)
    normalized = normalized.replace("威海分校", "").replace("秦皇岛分校", "")
    return normalized


def infer_tier(school: str) -> str:
    normalized = normalize_name(school)
    base_name = base_school_name(school)

    if normalized in {normalize_name(item) for item in TIER_985}:
        return "985"
    if base_name in {normalize_name(item) for item in TIER_985}:
        return "985"
    if normalized in {normalize_name(item) for item in TIER_211}:
        return "211"
    if base_name in {normalize_name(item) for item in TIER_211}:
        return "211"
    return "普通本科"


def infer_city(school: str) -> Optional[str]:
    for keyword, city in CITY_BY_SCHOOL.items():
        if keyword in school:
            return city
    return None


def load_programs(connection: sqlite3.Connection) -> List[Program]:
    rows = connection.execute(
        """
        SELECT id, name
        FROM programs
        ORDER BY id
        """
    ).fetchall()
    return [Program(id=row["id"], name=row["name"]) for row in rows]

def find_existing_programs(school: str, programs: Sequence[Program]) -> List[Program]:
    school_name = normalize_name(school)
    keywords = [school_name]
    keywords.extend(normalize_name(alias) for alias in ALIASES.get(school, ()))

    matched: List[Program] = []
    seen_ids = set()
    for program in programs:
        program_name = normalize_name(program.name)
        # 严格匹配：精确相等、DB名以"学校名-"开头、或PDF名以"DB名-"开头
        # 防止"上海理工大学"误配"上海大学-悉尼科技大学"
        if any(
            keyword == program_name
            or program_name.startswith(keyword + "-")
            or program_name.startswith(keyword + "(")
            or keyword.startswith(program_name + "-")
            or keyword.startswith(program_name + "(")
            for keyword in keywords
        ):
            if program.id not in seen_ids:
                matched.append(program)
                seen_ids.add(program.id)
    return matched


def grouped_records(records: Iterable[PdfRecord]) -> Dict[str, List[PdfRecord]]:
    grouped: Dict[str, List[PdfRecord]] = {}
    for record in records:
        grouped.setdefault(record.school, []).append(record)
    return dict(sorted(grouped.items(), key=lambda item: item[0]))


def insert_program(connection: sqlite3.Connection, school: str) -> int:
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
            approval_number,
            notes,
            is_independent,
            independent_note
        )
        VALUES (?, NULL, NULL, NULL, ?, ?, ?, ?, NULL, NULL, NULL, NULL, NULL, NULL, ?, ?, NULL)
        """,
        (
            school,
            TARGET_PROVINCE,
            infer_city(school),
            infer_tier(school),
            DEFAULT_PROGRAM_TYPE,
            "第九期从2025年北京投档线PDF新增；合作外方信息待补充",
            DEFAULT_IS_INDEPENDENT,
        ),
    )
    return int(cursor.lastrowid)


def insert_score(
    connection: sqlite3.Connection,
    program_id: int,
    record: PdfRecord,
) -> int:
    cursor = connection.execute(
        """
        INSERT OR IGNORE INTO admission_scores (
            program_id,
            major_id,
            year,
            province,
            batch,
            min_score,
            avg_score,
            min_rank,
            admission_count,
            notes
        )
        VALUES (?, NULL, ?, ?, ?, ?, NULL, ?, NULL, ?)
        """,
        (
            program_id,
            TARGET_YEAR,
            TARGET_PROVINCE,
            TARGET_BATCH,
            record.min_score,
            record.min_rank,
            SOURCE_NOTE,
        ),
    )
    return cursor.rowcount


def import_joint_programs() -> None:
    records = parse_pdf_records(PDF_PATH)
    joint_records = [record for record in records if "中外合办" in record.subject_group]

    if len(joint_records) != 158:
        raise RuntimeError(
            f"PDF 中外合办记录数异常：解析到 {len(joint_records)} 条，预期 158 条。"
        )

    inserted_programs: List[Tuple[int, str, str]] = []
    skipped_schools: Dict[str, List[Program]] = {}
    inserted_scores = 0
    ignored_scores = 0

    connection = get_connection()
    try:
        ensure_score_unique_index(connection)
        programs = load_programs(connection)

        for school, school_records in grouped_records(joint_records).items():
            matched_programs = find_existing_programs(school, programs)
            if matched_programs:
                skipped_schools[school] = matched_programs
                continue

            program_id = insert_program(connection, school)
            tier = infer_tier(school)
            inserted_programs.append((program_id, school, tier))
            programs.append(Program(id=program_id, name=school))

            for record in school_records:
                if insert_score(connection, program_id, record) == 1:
                    inserted_scores += 1
                else:
                    ignored_scores += 1

        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    print("第九期：中外合办项目批量新增完成")
    print(f"PDF 总记录数: {len(records)}")
    print(f"中外合办记录数: {len(joint_records)}")
    print(f"PDF 中外合办学校数: {len(grouped_records(joint_records))}")
    print(f"已有项目跳过学校数: {len(skipped_schools)}")
    print(f"新增项目数: {len(inserted_programs)}")
    print(f"新增 admission_scores 记录数: {inserted_scores}")
    print(f"唯一索引已存在跳过分数数: {ignored_scores}")

    if inserted_programs:
        print("新增项目明细:")
        for program_id, school, tier in inserted_programs:
            print(f"- ID {program_id}: {school} | tier={tier}")


if __name__ == "__main__":
    import_joint_programs()
