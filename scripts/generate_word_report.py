"""
生成 2025 年北京高考中外合办项目 Word 推荐报告。

本脚本负责从 data/gaokao.db 读取项目、专业和录取分数数据，
并使用 python-docx 生成可直接打印分享的 Word 文档。
"""

import os
import sys
from typing import Iterable, List, Optional, Sequence

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt


# 将项目根目录加入模块搜索路径，确保从 scripts/ 目录外执行时也能正常导入后端模块。
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(CURRENT_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from backend.database import get_connection


# Word 报告输出路径。
REPORT_PATH = os.path.join(BASE_DIR, "docs", "推荐报告.docx")

# 本期固定考生画像，用于报告说明和选科匹配。
STUDENT_SUBJECTS = {"物理", "化学", "生物"}
STUDENT_SCORE_RANGE = "550-600分"
STUDENT_LANGUAGE = "英语"
STUDENT_PROVINCE = "北京"

# 报告各表格的统一字段顺序。
STANDARD_HEADERS = [
    "项目名称",
    "中方院校",
    "外方院校",
    "合作国家",
    "独立法人",
    "学费",
    "分数",
    "层次",
]

# 重点关注表格需要额外说明往年分数对应年份。
HISTORICAL_HEADERS = [
    "项目名称",
    "中方院校",
    "外方院校",
    "合作国家",
    "独立法人",
    "学费",
    "往年分数",
    "年份",
    "层次",
]


def set_cell_shading(cell, fill: str) -> None:
    """
    设置单元格背景色。

    参数说明：
    - cell: python-docx 的单元格对象。
    - fill: 十六进制 RGB 颜色值，例如 "D9EAF7"。

    关键逻辑说明：
    - python-docx 没有直接暴露表格单元格底色 API，因此这里通过底层 XML 写入 w:shd。
    - 本函数仅用于报告表头和摘要区，保证打印时表格层次更清晰。
    """

    tc_pr = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    tc_pr.append(shading)


def set_cell_text(cell, text: object, bold: bool = False) -> None:
    """
    写入单元格文本并统一设置中文字体。

    参数说明：
    - cell: python-docx 的单元格对象。
    - text: 要写入的文本或数值，None 会被转换为空字符串。
    - bold: 是否加粗显示。

    关键逻辑说明：
    - 数据库中部分字段允许为空，报告中统一显示为空白，避免出现 Python 的 None 文本。
    - 中英文混排时显式设置 eastAsia 字体，降低不同电脑打开时的字体漂移。
    """

    cell.text = "" if text is None else str(text)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    for paragraph in cell.paragraphs:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in paragraph.runs:
            run.bold = bold
            run.font.name = "Microsoft YaHei"
            run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
            run.font.size = Pt(8)


def format_tuition(value: Optional[int]) -> str:
    """
    将数据库中的学费数值格式化为报告可读文本。

    参数说明：
    - value: programs.tuition 字段，单位按数据库原始口径理解为“元/年”。

    返回值说明：
    - 有数值时返回带千分位的“元/年”文本。
    - 无数值时返回“未注明”。
    """

    if value is None:
        return "未注明"
    return f"{value:,}元/年"


def normalize_level(tier: Optional[str], is_independent: int) -> str:
    """
    规范化报告中的项目层次。

    参数说明：
    - tier: programs.tier 原始字段。
    - is_independent: programs.is_independent 标记。

    返回值说明：
    - 独立法人优先显示“独立法人”。
    - 985、211 保持原样。
    - 其他空值或未知值统一显示“普通本科”。
    """

    if is_independent:
        return "独立法人"
    if tier in {"985", "211"}:
        return tier
    if tier and tier.strip():
        return tier.strip()
    return "普通本科"


def normalize_independent_mark(is_independent: int) -> str:
    """
    将独立法人标记转换为报告展示文本。

    参数说明：
    - is_independent: programs.is_independent 标记，1 表示独立法人。

    返回值说明：
    - 独立法人项目使用题目要求的星标。
    - 非独立法人项目显示“否”，便于打印后阅读。
    """

    return "⭐ 是" if is_independent else "否"


def parse_subject_requirements(requirement_text: Optional[str]) -> List[str]:
    """
    解析数据库中的选科要求文本。

    参数说明：
    - requirement_text: majors.subject_requirements 字段，例如“物理,化学”或“不限”。

    返回值说明：
    - 返回清洗后的科目列表。

    关键逻辑说明：
    - 当前数据库以逗号分隔多个科目，本函数只做轻量解析，不改变原始数据。
    - “不限”和空值由匹配函数单独处理。
    """

    if not requirement_text:
        return []
    return [
        item.strip()
        for item in requirement_text.split(",")
        if item and item.strip()
    ]


def is_subject_requirement_matched(requirement_text: Optional[str]) -> bool:
    """
    判断单条专业选科要求是否匹配“物理、化学、生物”。

    参数说明：
    - requirement_text: 专业选科要求文本。

    返回值说明：
    - 匹配返回 True，否则返回 False。

    关键逻辑说明：
    - 空值或“不限”视为匹配。
    - 多个科目要求按“考生选科覆盖全部要求科目”处理，例如“物理,化学”可被物化生覆盖。
    - 数据中若出现“数学”“历史”“政治”“工作经验”等不属于选考科目的要求，则不视为匹配。
    """

    subjects = parse_subject_requirements(requirement_text)
    if not subjects or subjects == ["不限"]:
        return True
    if "不限" in subjects:
        return True
    return set(subjects).issubset(STUDENT_SUBJECTS)


def fetch_matching_program_ids(connection) -> set:
    """
    读取选科匹配物化生的项目 ID。

    参数说明：
    - connection: SQLite 数据库连接。

    返回值说明：
    - 返回符合选科要求的 program_id 集合。

    关键逻辑说明：
    - 如果项目没有专业记录，说明数据库暂缺专业选科明细，本报告保守纳入。
    - 如果项目存在专业记录，则只要有一个专业匹配物化生，就认为该项目可推荐。
    """

    rows = connection.execute(
        """
        SELECT p.id AS program_id, m.subject_requirements
        FROM programs p
        LEFT JOIN majors m ON m.program_id = p.id
        ORDER BY p.id, m.id
        """
    ).fetchall()

    program_requirements = {}
    for row in rows:
        program_id = row["program_id"]
        program_requirements.setdefault(program_id, [])
        if row["subject_requirements"] is not None:
            program_requirements[program_id].append(row["subject_requirements"])

    matching_ids = set()
    for program_id, requirements in program_requirements.items():
        if not requirements:
            matching_ids.add(program_id)
            continue
        if any(is_subject_requirement_matched(text) for text in requirements):
            matching_ids.add(program_id)
    return matching_ids


def filter_rows_by_subject(rows: Iterable[object], matching_ids: set) -> List[object]:
    """
    对 SQL 查询结果执行选科过滤。

    参数说明：
    - rows: SQL 查询得到的 sqlite3.Row 序列。
    - matching_ids: 已计算出的选科匹配项目 ID 集合。

    返回值说明：
    - 返回同时满足 SQL 条件和选科条件的数据行列表。
    """

    return [row for row in rows if row["id"] in matching_ids]


def fetch_2025_rows(connection, min_score: Optional[int], max_score: Optional[int]) -> List[object]:
    """
    查询 2025 年北京有分数的推荐项目。

    参数说明：
    - connection: SQLite 数据库连接。
    - min_score: 最低分下限，None 表示不限制。
    - max_score: 最低分上限，None 表示不限制。

    返回值说明：
    - 返回按项目聚合后的数据行，每个项目只保留 2025 年北京最低分。

    关键逻辑说明：
    - program_type 采用题目给出的口径：排除硕士，纳入计划内本科、空值和其他非硕士本科口径。
    - 使用 MIN(s.min_score) 消除同项目多个专业组记录造成的重复行。
    """

    score_conditions = ["s.year = 2025", "s.province = '北京'", "s.min_score IS NOT NULL"]
    parameters: List[int] = []

    if min_score is not None:
        score_conditions.append("s.min_score >= ?")
        parameters.append(min_score)
    if max_score is not None:
        score_conditions.append("s.min_score <= ?")
        parameters.append(max_score)

    rows = connection.execute(
        f"""
        SELECT
            p.id,
            p.name,
            p.chinese_partner,
            p.foreign_partner,
            p.partner_country,
            p.is_independent,
            p.tuition,
            p.tier,
            MIN(s.min_score) AS report_score
        FROM programs p
        JOIN admission_scores s ON s.program_id = p.id
        WHERE
            {' AND '.join(score_conditions)}
            AND (p.program_type IS NULL OR p.program_type = '计划内本科' OR p.program_type NOT IN ('硕士'))
        GROUP BY p.id
        ORDER BY report_score ASC, p.is_independent DESC, p.name ASC
        """,
        parameters,
    ).fetchall()
    return rows


def fetch_historical_attention_rows(connection) -> List[object]:
    """
    查询暂无 2025 年北京分数但有往年参考分的重点关注项目。

    参数说明：
    - connection: SQLite 数据库连接。

    返回值说明：
    - 返回每个项目最新一条 550-600 分区间内的往年分数记录。

    关键逻辑说明：
    - NOT EXISTS 确保项目没有 2025 年北京分数。
    - ROW_NUMBER 按年份倒序、分数升序选取代表性记录，避免同项目往年多条分数重复展示。
    """

    rows = connection.execute(
        """
        WITH ranked_scores AS (
            SELECT
                p.id,
                p.name,
                p.chinese_partner,
                p.foreign_partner,
                p.partner_country,
                p.is_independent,
                p.tuition,
                p.tier,
                s.year AS score_year,
                s.min_score AS report_score,
                ROW_NUMBER() OVER (
                    PARTITION BY p.id
                    ORDER BY s.year DESC, s.min_score ASC
                ) AS row_number
            FROM programs p
            JOIN admission_scores s ON s.program_id = p.id
            WHERE
                s.province = '北京'
                AND s.year < 2025
                AND s.min_score BETWEEN 550 AND 600
                AND (p.program_type IS NULL OR p.program_type = '计划内本科' OR p.program_type NOT IN ('硕士'))
                AND NOT EXISTS (
                    SELECT 1
                    FROM admission_scores s2025
                    WHERE
                        s2025.program_id = p.id
                        AND s2025.year = 2025
                        AND s2025.province = '北京'
                        AND s2025.min_score IS NOT NULL
                )
        )
        SELECT *
        FROM ranked_scores
        WHERE row_number = 1
        ORDER BY report_score ASC, score_year DESC, name ASC
        """
    ).fetchall()
    return rows


def build_standard_row(row: object) -> List[str]:
    """
    将数据库行转换为稳妥、冲刺表格行。

    参数说明：
    - row: SQL 查询返回的 sqlite3.Row。

    返回值说明：
    - 返回与 STANDARD_HEADERS 对应的字符串列表。
    """

    return [
        row["name"],
        row["chinese_partner"],
        row["foreign_partner"],
        row["partner_country"],
        normalize_independent_mark(row["is_independent"]),
        format_tuition(row["tuition"]),
        str(row["report_score"]),
        normalize_level(row["tier"], row["is_independent"]),
    ]


def build_historical_row(row: object) -> List[str]:
    """
    将数据库行转换为重点关注表格行。

    参数说明：
    - row: SQL 查询返回的 sqlite3.Row。

    返回值说明：
    - 返回与 HISTORICAL_HEADERS 对应的字符串列表。
    """

    return [
        row["name"],
        row["chinese_partner"],
        row["foreign_partner"],
        row["partner_country"],
        normalize_independent_mark(row["is_independent"]),
        format_tuition(row["tuition"]),
        str(row["report_score"]),
        str(row["score_year"]),
        normalize_level(row["tier"], row["is_independent"]),
    ]


def configure_document(document: Document) -> None:
    """
    配置 Word 文档页面和默认字体。

    参数说明：
    - document: python-docx 文档对象。

    关键逻辑说明：
    - 推荐表字段较多，使用横向页面可以减少打印时的换行和挤压。
    - 页边距设置为 1.4 厘米，兼顾表格宽度和打印留白。
    """

    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = section.page_height, section.page_width
    section.top_margin = Cm(1.4)
    section.bottom_margin = Cm(1.4)
    section.left_margin = Cm(1.4)
    section.right_margin = Cm(1.4)

    styles = document.styles
    styles["Normal"].font.name = "Microsoft YaHei"
    styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    styles["Normal"].font.size = Pt(9)


def add_title(document: Document) -> None:
    """
    添加报告标题和考生画像摘要。

    参数说明：
    - document: python-docx 文档对象。
    """

    title = document.add_heading("2025年北京高考中外合办项目志愿推荐报告", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in title.runs:
        run.font.name = "Microsoft YaHei"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        run.font.size = Pt(18)
        run.bold = True

    summary = document.add_paragraph()
    summary.alignment = WD_ALIGN_PARAGRAPH.CENTER
    summary.add_run(
        f"考生画像：预估分数 {STUDENT_SCORE_RANGE}；选考科目 物理、化学、生物；"
        f"外语 {STUDENT_LANGUAGE}；户籍 {STUDENT_PROVINCE}；不限制学费；全国范围择校。"
    )


def add_section_heading(document: Document, title: str, note: str) -> None:
    """
    添加报告小节标题和说明文字。

    参数说明：
    - document: python-docx 文档对象。
    - title: 小节标题。
    - note: 小节说明。
    """

    heading = document.add_heading(title, level=1)
    for run in heading.runs:
        run.font.name = "Microsoft YaHei"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        run.font.size = Pt(13)
        run.bold = True

    paragraph = document.add_paragraph(note)
    paragraph.paragraph_format.space_after = Pt(6)


def add_table(document: Document, headers: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    """
    添加统一样式的数据表格。

    参数说明：
    - document: python-docx 文档对象。
    - headers: 表头文本列表。
    - rows: 数据行列表。

    关键逻辑说明：
    - 当某个分类没有命中数据时，仍写入一行“暂无匹配项目”，保持报告结构完整。
    - 表头使用浅蓝底色，正文使用网格线，便于打印后横向阅读。
    """

    table_rows = max(len(rows), 1) + 1
    table = document.add_table(rows=table_rows, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = True

    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        set_cell_text(cell, header, bold=True)
        set_cell_shading(cell, "D9EAF7")

    if rows:
        for row_index, row_data in enumerate(rows, start=1):
            for column_index, value in enumerate(row_data):
                set_cell_text(table.rows[row_index].cells[column_index], value)
    else:
        set_cell_text(table.rows[1].cells[0], "暂无匹配项目")
        for column_index in range(1, len(headers)):
            set_cell_text(table.rows[1].cells[column_index], "")

    document.add_paragraph()


def add_appendix(document: Document, safe_count: int, sprint_count: int, historical_count: int) -> None:
    """
    添加数据附录。

    参数说明：
    - document: python-docx 文档对象。
    - safe_count: 稳妥推荐数量。
    - sprint_count: 冲刺推荐数量。
    - historical_count: 重点关注推荐数量。
    """

    add_section_heading(document, "四、数据附录", "本附录说明本报告的数据筛选条件和数据来源口径。")

    appendix_items = [
        "筛选范围：数据库 programs 表中的非硕士项目，包含 program_type 为“计划内本科”、空值以及其他非“硕士”口径的本科项目。",
        "地区与年份：稳妥、冲刺推荐使用 admission_scores 表中 year=2025 且 province='北京' 的最低录取分。",
        "分数分组：稳妥推荐为 2025 年北京录取最低分低于 570 分；冲刺推荐为 570-600 分；重点关注为暂无 2025 年北京分数但 2022-2024 年存在 550-600 分记录。",
        "选科口径：考生选科为物理、化学、生物；项目下至少一个专业要求为空、不限，或其要求科目可被物化生完全覆盖，即视为匹配。",
        "学费口径：学费直接读取 programs.tuition 字段；数据库为空时显示“未注明”。",
        "独立法人标记：读取 programs.is_independent 字段，独立法人项目在表格中以“⭐ 是”标记。",
        f"本次生成结果：稳妥推荐 {safe_count} 项，冲刺推荐 {sprint_count} 项，重点关注 {historical_count} 项。",
        "数据来源：data/gaokao.db，主要字段来自 programs、majors、admission_scores 三张表；2025 年北京投档线来源沿用前期导入记录。",
    ]

    for item in appendix_items:
        paragraph = document.add_paragraph(style=None)
        paragraph.style = document.styles["Normal"]
        paragraph.paragraph_format.left_indent = Cm(0.4)
        paragraph.add_run(f"• {item}")


def generate_report() -> None:
    """
    生成完整 Word 推荐报告。

    关键逻辑说明：
    - 先读取选科匹配项目集合，再分别执行稳妥、冲刺、重点关注查询。
    - 查询结果转换为表格数据后写入 Word。
    - 最终保存到 docs/推荐报告.docx。
    """

    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)

    connection = get_connection()
    try:
        matching_program_ids = fetch_matching_program_ids(connection)

        safe_rows = filter_rows_by_subject(
            fetch_2025_rows(connection, min_score=None, max_score=569),
            matching_program_ids,
        )
        sprint_rows = filter_rows_by_subject(
            fetch_2025_rows(connection, min_score=570, max_score=600),
            matching_program_ids,
        )
        historical_rows = filter_rows_by_subject(
            fetch_historical_attention_rows(connection),
            matching_program_ids,
        )
    finally:
        connection.close()

    document = Document()
    configure_document(document)
    add_title(document)

    add_section_heading(
        document,
        "一、稳妥推荐（录取分 < 570分）",
        "以下项目 2025 年北京录取最低分低于 570 分，且项目选科要求与物理、化学、生物匹配。",
    )
    add_table(document, STANDARD_HEADERS, [build_standard_row(row) for row in safe_rows])

    add_section_heading(
        document,
        "二、冲刺推荐（录取分 570-600分）",
        "以下项目 2025 年北京录取最低分位于 570-600 分区间，适合作为分数上沿和志愿梯度中的冲刺选择。",
    )
    add_table(document, STANDARD_HEADERS, [build_standard_row(row) for row in sprint_rows])

    add_section_heading(
        document,
        "三、重点关注推荐（暂无2025分数但有往年数据）",
        "以下项目暂无 2025 年北京最低分记录，但往年北京最低分落在 550-600 分区间，建议后续继续跟踪招生简章和投档线更新。",
    )
    add_table(document, HISTORICAL_HEADERS, [build_historical_row(row) for row in historical_rows])

    add_appendix(document, len(safe_rows), len(sprint_rows), len(historical_rows))

    document.save(REPORT_PATH)
    print(f"已生成 Word 推荐报告：{REPORT_PATH}")
    print(f"稳妥推荐：{len(safe_rows)} 项")
    print(f"冲刺推荐：{len(sprint_rows)} 项")
    print(f"重点关注：{len(historical_rows)} 项")


def main() -> None:
    """
    脚本入口函数。

    参数说明：
    - 无。

    返回值说明：
    - 无。
    """

    generate_report()


if __name__ == "__main__":
    main()
