"""
第八期：从 2025 年北京本科普通批投档线 PDF 导入中外合办项目分数。

脚本职责：
1. 使用 PyMuPDF 从 PDF 解析全部投档记录。
2. 筛选专业组选科中标注“中外合办”的记录。
3. 按项目名称和少量别名匹配 programs 表中已有项目。
4. 仅向 admission_scores 表写入已匹配项目，不新增 programs。
5. 输出未匹配记录报告，便于人工复核项目范围外的数据。
"""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from typing import Dict, Iterable, List, Sequence, Tuple

import fitz


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "gaokao.db")
PDF_PATH = (
    "/Users/yangchunyu/.hermes/cache/documents/"
    "doc_39ad0f048071_4-2025年北京市高招本科普通批录取投档线.pdf"
)
REPORT_PATH = os.path.join(BASE_DIR, "docs", "phase8_beijing_2025_pdf_import_report.md")

TARGET_YEAR = 2025
TARGET_PROVINCE = "北京"
TARGET_BATCH = "本科批"
SOURCE_NOTE = "来源：2025年北京投档线PDF"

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

# PDF 校名到 DB 项目名关键字的特殊别名。这里只处理任务中明确要求的
# 简称、校区名与项目名不一致的情况，避免把校区项目误绑到本部项目。
ALIASES: Dict[str, Sequence[str]] = {
    "北师香港浸会大学": ("北京师范大学-香港浸会大学联合国际学院",),
    "电子科技大学(沙河校区)": ("电子科技大学",),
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


def load_programs(connection: sqlite3.Connection) -> List[Program]:
    rows = connection.execute(
        """
        SELECT id, name
        FROM programs
        ORDER BY id
        """
    ).fetchall()
    return [Program(id=row["id"], name=row["name"]) for row in rows]


def match_programs(record: PdfRecord, programs: Sequence[Program]) -> List[Program]:
    school_name = normalize_name(record.school)
    keywords = [school_name]
    keywords.extend(normalize_name(alias) for alias in ALIASES.get(record.school, ()))

    matched: List[Program] = []
    seen_ids = set()

    for program in programs:
        program_name = normalize_name(program.name)
        if any(keyword in program_name or program_name in keyword for keyword in keywords):
            if program.id not in seen_ids:
                matched.append(program)
                seen_ids.add(program.id)

    return matched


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


def grouped_records(records: Iterable[PdfRecord]) -> Dict[str, List[PdfRecord]]:
    grouped: Dict[str, List[PdfRecord]] = {}
    for record in records:
        grouped.setdefault(record.school, []).append(record)
    return dict(sorted(grouped.items(), key=lambda item: item[0]))


def format_record(record: PdfRecord) -> str:
    requirement = f"，要求：{record.requirements}" if record.requirements else ""
    return (
        f"{record.seq} | {record.school} | {record.group_code} | "
        f"{record.subject_group} | {record.min_score} | {record.min_rank}{requirement}"
    )


def write_report(
    *,
    all_count: int,
    sino_foreign_records: Sequence[PdfRecord],
    matched_rows: Sequence[Tuple[PdfRecord, Program, bool]],
    unmatched_records: Sequence[PdfRecord],
) -> None:
    matched_groups = sorted(
        {
            (
                row[0].school,
                row[0].group_code,
                row[0].subject_group,
                row[0].min_score,
                row[0].min_rank,
            )
            for row in matched_rows
        }
    )
    inserted_rows = [row for row in matched_rows if row[2]]
    ignored_rows = [row for row in matched_rows if not row[2]]

    lines = [
        "# 第八期：2025 年北京投档线 PDF 导入报告",
        "",
        f"- PDF 总记录数：{all_count}",
        f"- PDF 中外合办记录数：{len(sino_foreign_records)}",
        f"- 匹配到 DB 的 PDF 专业组数：{len(matched_groups)}",
        f"- 写入 admission_scores 新记录数：{len(inserted_rows)}",
        f"- 因唯一索引已存在而跳过数：{len(ignored_rows)}",
        f"- 未匹配 PDF 记录数：{len(unmatched_records)}",
        "",
        "## 已匹配明细",
        "",
    ]

    if matched_rows:
        for record, program, inserted in matched_rows:
            status = "inserted" if inserted else "ignored"
            lines.append(
                f"- {status} | {program.name} | {format_record(record)}"
            )
    else:
        lines.append("- 无")

    lines.extend(["", "## 未匹配记录", ""])
    for school, records in grouped_records(unmatched_records).items():
        lines.append(f"### {school}")
        for record in records:
            lines.append(f"- {format_record(record)}")
        lines.append("")

    with open(REPORT_PATH, "w", encoding="utf-8") as report_file:
        report_file.write("\n".join(lines).rstrip() + "\n")


def import_scores() -> None:
    records = parse_pdf_records(PDF_PATH)
    sino_foreign_records = [
        record for record in records if "中外合办" in record.subject_group
    ]

    if len(sino_foreign_records) != 158:
        raise RuntimeError(
            f"PDF 中外合办记录数异常：解析到 {len(sino_foreign_records)} 条，预期 158 条。"
        )

    matched_rows: List[Tuple[PdfRecord, Program, bool]] = []
    unmatched_records: List[PdfRecord] = []

    connection = get_connection()
    try:
        programs = load_programs(connection)
        for record in sino_foreign_records:
            matched_programs = match_programs(record, programs)
            if not matched_programs:
                unmatched_records.append(record)
                continue

            for program in matched_programs:
                inserted = insert_score(connection, program.id, record) == 1
                matched_rows.append((record, program, inserted))

        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    write_report(
        all_count=len(records),
        sino_foreign_records=sino_foreign_records,
        matched_rows=matched_rows,
        unmatched_records=unmatched_records,
    )

    inserted_count = sum(1 for row in matched_rows if row[2])
    ignored_count = len(matched_rows) - inserted_count
    matched_pdf_groups = {
        (
            row[0].school,
            row[0].group_code,
            row[0].subject_group,
            row[0].min_score,
            row[0].min_rank,
        )
        for row in matched_rows
    }

    print("第八期：2025 年北京投档线 PDF 导入完成")
    print(f"PDF 总记录数: {len(records)}")
    print(f"中外合办记录数: {len(sino_foreign_records)}")
    print(f"匹配到 DB 的 PDF 专业组数: {len(matched_pdf_groups)}")
    print(f"新增 admission_scores 记录数: {inserted_count}")
    print(f"唯一索引已存在跳过数: {ignored_count}")
    print(f"未匹配 PDF 记录数: {len(unmatched_records)}")
    print(f"报告路径: {REPORT_PATH}")


if __name__ == "__main__":
    import_scores()
