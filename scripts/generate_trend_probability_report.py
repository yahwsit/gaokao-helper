"""
生成“历年趋势分析 + 稳-冲-保概率速查表”Word 文档。

数据源：data/gaokao.db
输出：docs/趋势与概率分析.docx
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "gaokao.db")
OUTPUT_PATH = os.path.join(BASE_DIR, "docs", "趋势与概率分析.docx")

PROGRAM_IDS = [
    53, 59, 73, 16, 27, 28, 21, 2, 58, 76, 14, 78, 55, 110,
    15, 57, 102, 49, 83, 89, 4, 81, 46, 29, 107, 64, 126,
]

YEARS = [2022, 2023, 2024, 2025]
STUDENT_SCORE = 590
STUDENT_RANK_MID = 10000
STUDENT_RANK_RANGE = (9000, 12000)


@dataclass
class YearScore:
    score: Optional[int]
    rank: Optional[int]
    record_count: int = 0


@dataclass
class ProgramRow:
    id: int
    name: str
    level: str
    scores: Dict[int, YearScore]


def set_chinese_font(run, size: int = 9, bold: bool = False) -> None:
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(size)
    run.bold = bold


def set_cell_text(cell, text: object, bold: bool = False, size: int = 8) -> None:
    cell.text = "" if text is None else str(text)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    for paragraph in cell.paragraphs:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in paragraph.runs:
            set_chinese_font(run, size=size, bold=bold)


def shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    tc_pr.append(shading)


def add_paragraph(document: Document, text: str, size: int = 10, bold: bool = False) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run(text)
    set_chinese_font(run, size=size, bold=bold)


def normalize_level(tier: Optional[str], is_independent: int) -> str:
    if is_independent:
        return "独立法人"
    if tier in {"985", "211", "双一流"}:
        return tier
    return tier.strip() if tier else "普通本科"


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def fetch_programs() -> List[ProgramRow]:
    placeholders = ",".join("?" for _ in PROGRAM_IDS)
    order_case = " ".join(f"WHEN {program_id} THEN {index}" for index, program_id in enumerate(PROGRAM_IDS))

    with connect() as connection:
        program_rows = connection.execute(
            f"""
            SELECT id, name, tier, is_independent
            FROM programs
            WHERE id IN ({placeholders})
            ORDER BY CASE id {order_case} END
            """,
            PROGRAM_IDS,
        ).fetchall()

        score_rows = connection.execute(
            f"""
            SELECT
                s.program_id,
                s.year,
                s.min_score,
                s.min_rank,
                grouped.record_count
            FROM admission_scores s
            JOIN (
                SELECT program_id, year, MIN(min_score) AS min_score, COUNT(*) AS record_count
                FROM admission_scores
                WHERE province = '北京'
                  AND year BETWEEN 2022 AND 2025
                  AND program_id IN ({placeholders})
                GROUP BY program_id, year
            ) grouped
              ON grouped.program_id = s.program_id
             AND grouped.year = s.year
             AND grouped.min_score = s.min_score
            WHERE s.province = '北京'
            ORDER BY s.program_id, s.year, COALESCE(s.min_rank, 999999999)
            """,
            PROGRAM_IDS,
        ).fetchall()

    score_map: Dict[Tuple[int, int], YearScore] = {}
    for row in score_rows:
        key = (row["program_id"], row["year"])
        if key not in score_map:
            score_map[key] = YearScore(
                score=row["min_score"],
                rank=row["min_rank"],
                record_count=row["record_count"],
            )

    programs: List[ProgramRow] = []
    for row in program_rows:
        programs.append(
            ProgramRow(
                id=row["id"],
                name=row["name"],
                level=normalize_level(row["tier"], row["is_independent"]),
                scores={year: score_map.get((row["id"], year), YearScore(None, None, 0)) for year in YEARS},
            )
        )
    return programs


def format_year_score(score: YearScore) -> str:
    if score.score is None:
        return "-"
    rank_text = f"{score.rank}位" if score.rank else "位次缺"
    return f"{score.score}分\n{rank_text}"


def detect_trend(scores: Dict[int, YearScore]) -> str:
    values = [scores[year].score for year in YEARS if scores[year].score is not None]
    if len(values) < 2:
        return "数据不足"
    deltas = [b - a for a, b in zip(values, values[1:])]
    if all(abs(delta) <= 3 for delta in deltas):
        return "稳定"
    if all(delta > 0 for delta in deltas):
        return "↑上升"
    if all(delta < 0 for delta in deltas):
        return "↓下降"
    if values[-1] > values[0]:
        return "波动上升"
    if values[-1] < values[0]:
        return "波动下降"
    return "波动"


def clamp(value: float, lower: int, upper: int) -> int:
    return max(lower, min(upper, round(value)))


def estimate_probability(score: int, rank: Optional[int], zone: str) -> Tuple[str, str]:
    score_gap = STUDENT_SCORE - score
    if score_gap >= 10:
        base = 88 + min(7, (score_gap - 10) * 0.4)
    elif score_gap >= -10:
        base = 55 + score_gap * 1.5
    else:
        base = 30 + (score_gap + 10) * 1.5

    rank_note = "位次缺失，主要按分差判断"
    if rank is not None:
        if rank >= STUDENT_RANK_RANGE[1]:
            base += 8
            rank_note = f"2025最低位次{rank}，考生9000-12000位覆盖度较好"
        elif rank >= STUDENT_RANK_MID:
            base += 4
            rank_note = f"2025最低位次{rank}，与10000位基准接近且略有缓冲"
        elif rank >= STUDENT_RANK_RANGE[0]:
            base -= 3
            rank_note = f"2025最低位次{rank}，对10000位基准略偏紧"
        else:
            base -= 8
            rank_note = f"2025最低位次{rank}，对9000-12000位区间偏冲"

    if zone == "冲刺区":
        probability = clamp(base, 15, 39)
    elif zone == "核心区":
        probability = clamp(base, 40, 75)
    else:
        probability = clamp(base, 76, 95)

    return f"{probability}%", rank_note


def classify_zone(score: int) -> str:
    if score > 600:
        return "冲刺区"
    if score >= 575:
        return "核心区"
    return "稳妥区"


def build_reason(score: int, rank: Optional[int], probability: str, rank_note: str) -> str:
    score_gap = STUDENT_SCORE - score
    if score_gap >= 10:
        score_note = f"低于考生分{score_gap}分，分差进入稳妥区间"
    elif score_gap >= 0:
        score_note = f"低于考生分{score_gap}分，属于核心匹配区间"
    else:
        score_note = f"高于考生分{abs(score_gap)}分，需要冲刺"
    return f"{score_note}；{rank_note}；综合估算{probability}"


def add_heading(document: Document, text: str, level: int = 1) -> None:
    paragraph = document.add_heading(level=level)
    run = paragraph.add_run(text)
    set_chinese_font(run, size=14 if level == 1 else 12, bold=True)


def add_trend_table(document: Document, programs: Iterable[ProgramRow]) -> None:
    headers = ["序号", "项目名", "层次", "2022分/位次", "2023分/位次", "2024分/位次", "2025分/位次", "趋势"]
    table = document.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    for index, header in enumerate(headers):
        set_cell_text(table.rows[0].cells[index], header, bold=True, size=8)
        shade_cell(table.rows[0].cells[index], "D9EAF7")

    for index, program in enumerate(programs, 1):
        cells = table.add_row().cells
        values = [
            index,
            program.name,
            program.level,
            format_year_score(program.scores[2022]),
            format_year_score(program.scores[2023]),
            format_year_score(program.scores[2024]),
            format_year_score(program.scores[2025]),
            detect_trend(program.scores),
        ]
        for cell, value in zip(cells, values):
            set_cell_text(cell, value, size=7)


def probability_rows(programs: Iterable[ProgramRow], zone: str) -> List[Tuple[ProgramRow, str, str]]:
    rows = []
    for program in programs:
        score = program.scores[2025].score
        if score is None or classify_zone(score) != zone:
            continue
        probability, rank_note = estimate_probability(score, program.scores[2025].rank, zone)
        rows.append((program, probability, rank_note))
    rows.sort(key=lambda item: item[0].scores[2025].score or 0, reverse=True)
    return rows


def add_probability_table(document: Document, rows: List[Tuple[ProgramRow, str, str]], header_fill: str) -> None:
    headers = ["项目名", "层次", "2025分", "2025位次", "概率估算", "推荐理由"]
    table = document.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    for index, header in enumerate(headers):
        set_cell_text(table.rows[0].cells[index], header, bold=True, size=8)
        shade_cell(table.rows[0].cells[index], header_fill)

    for program, probability, rank_note in rows:
        year_score = program.scores[2025]
        reason = build_reason(year_score.score or 0, year_score.rank, probability, rank_note)
        values = [
            program.name,
            program.level,
            f"{year_score.score}分",
            f"{year_score.rank}位" if year_score.rank else "缺",
            probability,
            reason,
        ]
        cells = table.add_row().cells
        for cell, value in zip(cells, values):
            set_cell_text(cell, value, size=7)


def set_document_layout(document: Document) -> None:
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width = Cm(29.7)
    section.page_height = Cm(21)
    section.top_margin = Cm(1.2)
    section.bottom_margin = Cm(1.2)
    section.left_margin = Cm(1.2)
    section.right_margin = Cm(1.2)


def generate_report() -> None:
    programs = fetch_programs()

    document = Document()
    set_document_layout(document)

    title = document.add_heading(level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("历年趋势分析 + 稳-冲-保概率速查表")
    set_chinese_font(run, size=18, bold=True)

    add_paragraph(
        document,
        f"数据源：{DB_PATH}。分析对象：用户给定 ID 列表中的 {len(PROGRAM_IDS)} 个项目。"
        "同一项目同一年存在多个投档线时，按项目最低录取分聚合，位次取该最低分对应记录。",
        size=9,
    )
    add_paragraph(
        document,
        "考生基准：590分，位次按10000估算，并参考9000-12000位区间。"
        "分区规则：冲刺区为2025最低分>600，核心区为575-600，稳妥区为<575。",
        size=9,
    )

    add_heading(document, "一、历年分数趋势", level=1)
    add_trend_table(document, programs)

    zone_settings = [
        ("🟥 冲刺区（概率<40%）：分数>600分", "冲刺区", "F4CCCC"),
        ("🟨 核心区（概率40-75%）：分数575-600分", "核心区", "FFF2CC"),
        ("🟩 稳妥区（概率>75%）：分数<575分", "稳妥区", "D9EAD3"),
    ]
    add_heading(document, "二、稳-冲-保概率速查表", level=1)
    for title_text, zone, fill in zone_settings:
        add_heading(document, title_text, level=2)
        rows = probability_rows(programs, zone)
        if rows:
            add_probability_table(document, rows, fill)
        else:
            add_paragraph(document, "本区暂无项目。", size=9)

    add_paragraph(
        document,
        "说明：概率为启发式估算，不替代正式投档模拟；2025位次缺失的项目只按分差估算，实际稳定性应低一档复核。",
        size=8,
    )

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    document.save(OUTPUT_PATH)


if __name__ == "__main__":
    generate_report()
