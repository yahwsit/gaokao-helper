"""
Generate a mixed Beijing undergraduate application plan Word document.

The plan combines Sino-foreign cooperative programs and regular batch options
into one 30-choice parallel volunteer table.
"""

import os
import sys

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_PATH = os.path.join(BASE_DIR, "docs", "混合志愿方案.docx")

FONT_NAME = "Microsoft YaHei"
HEADERS = ["志愿序号", "院校名称", "层次", "项目类型", "专业组", "专业", "2025分数", "2025位次"]
COLUMN_WIDTHS = [1.35, 4.25, 1.4, 2.1, 1.55, 7.25, 1.55, 1.8]

BATCHES = [
    {
        "title": "冲刺区（1-5） - 概率<40%",
        "fill": "F4CCCC",
        "rows": [
            [1, "中国农业大学", "985", "中外合办", "04组", "经济学/传播学/农林经济管理", "609", "9914"],
            [2, "中央民族大学", "985", "中外合办", "06组", "数据科学与大数据技术/环境科学", "606", "10538"],
            [3, "上海大学-悉尼科技大学", "211", "中外合办", "03组", "软件工程/环境工程/会计学", "608", "10111"],
            [4, "南京信息工程大学", "双一流", "中外合办", "02组", "应用化学/环境工程", "606", "10538"],
            [5, "苏州大学", "211", "普通批", "05组", "物化专业组，具体专业以2025北京招生专业目录为准", "603", "11195"],
        ],
    },
    {
        "title": "核心区（6-15） - 概率40-75%",
        "fill": "FFF2CC",
        "rows": [
            [6, "宁波诺丁汉大学", "独立法人", "中外合办", "03组", "国际商务/电气工程及其自动化/英语语言文学/财务管理/计算机科学与技术", "607", "10332"],
            [7, "西交利物浦大学", "独立法人", "中外合办", "02组", "计算机科学与技术/建筑学/金融数学/会计学", "603", "11195"],
            [8, "苏州大学-莫纳什大学", "211", "中外合办", "05组", "软件工程/环境工程/会计学", "603", "11195"],
            [9, "北京工业大学-都柏林国际学院", "211", "中外合办", "07组", "软件工程/物联网工程", "598", "12318"],
            [10, "北京工业大学-都柏林国际学院", "211", "中外合办", "06组", "软件工程/物联网工程", "586", "15084"],
            [11, "中国药科大学", "211", "中外合办", "02组", "药学", "601", "11659"],
            [12, "南昌大学", "211", "中外合办", "03组", "临床医学", "602", "11426"],
            [13, "北京化工大学-伍伦贡大学", "211", "中外合办", "05组", "软件工程/环境工程/会计学", "592", "13650"],
            [14, "合肥工业大学", "211", "中外合办", "03组", "国际经济与贸易", "590", "14102"],
            [15, "中国地质大学(武汉)", "211", "中外合办", "05组", "地下水科学与工程/计算机科学与技术/环境工程/经济学", "594", "13220"],
        ],
    },
    {
        "title": "稳妥区（16-22） - 概率75-90%",
        "fill": "D9EAD3",
        "rows": [
            [16, "中国地质大学(武汉)", "211", "中外合办", "04组", "地下水科学与工程/计算机科学与技术/环境工程/经济学", "580", "16470"],
            [17, "西南交通大学", "211", "中外合办", "02组", "土木工程/机械设计制造及其自动化/电子信息工程", "577", "17264"],
            [18, "北京林业大学-不列颠哥伦比亚大学", "211", "中外合办", "11组", "生物工程/材料科学/经济学", "585", "15321"],
            [19, "河海大学", "211", "中外合办", "04组", "环境科学", "580", "16470"],
            [20, "中南财经政法大学", "211", "中外合办", "02组", "经济学/数字经济/电影学/动画", "576", "17506"],
            [21, "大连海事大学", "211", "中外合办", "05组", "法学/机械设计制造及其自动化", "583", "15792"],
            [22, "安徽大学", "211", "中外合办", "01组", "应用物理学", "582", "16019"],
        ],
    },
    {
        "title": "绝对兜底区（23-27） - 概率90-100%",
        "fill": "D9EAF7",
        "rows": [
            [23, "北京师范大学-香港浸会大学联合国际学院", "独立法人", "中外合办", "01组", "应用经济学/统计学/计算机科学与技术", "578", "17004"],
            [24, "哈尔滨工程大学", "211", "中外合办", "12组", "轮机工程/船舶与海洋工程", "579", "16724"],
            [25, "东北林业大学", "211", "中外合办", "03组", "计算机科学与技术/生物技术/化学", "575", "17754"],
            [26, "温州肯恩大学", "独立法人", "中外合办", "01组", "心理学/英语/计算机科学与技术", "566", "19949"],
            [27, "西北农林科技大学", "985", "中外合办", "05组", "食品科学与工程", "586", "15084"],
        ],
    },
    {
        "title": "最终兜底（28-30） - 100%",
        "fill": "E7E6E6",
        "rows": [
            [28, "首都经济贸易大学", "普通本科", "中外合办", "09组", "统计学", "546", "25137"],
            [29, "北京信息科技大学", "普通本科", "中外合办", "06组", "数据科学与大数据技术/机械设计制造及其自动化/电气工程及其自动化", "532", "28886"],
            [30, "（留空）", "", "", "", "", "", ""],
        ],
    },
]


def set_doc_font(document: Document) -> None:
    for style_name in ("Normal", "Title"):
        style = document.styles[style_name]
        style.font.name = FONT_NAME
        style._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    tc_pr.append(shading)


def set_cell_borders(cell, color: str = "7F7F7F", size: str = "6") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), size)
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), color)


def set_cell_margins(cell, top: int = 45, start: int = 45, bottom: int = 45, end: int = 45) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    margins = tc_pr.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        tc_pr.append(margins)
    for side, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = margins.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            margins.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_text(cell, text, font_size: float = 7.3, bold: bool = False, align=WD_ALIGN_PARAGRAPH.CENTER) -> None:
    cell.text = "" if text is None else str(text)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    set_cell_margins(cell)
    set_cell_borders(cell)
    for paragraph in cell.paragraphs:
        paragraph.alignment = align
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = 1.0
        for run in paragraph.runs:
            run.font.name = FONT_NAME
            run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
            run.font.size = Pt(font_size)
            run.bold = bold


def configure_page(document: Document) -> None:
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width = Cm(29.7)
    section.page_height = Cm(21)
    section.top_margin = Cm(1.0)
    section.bottom_margin = Cm(1.0)
    section.left_margin = Cm(1.0)
    section.right_margin = Cm(1.0)


def add_title(document: Document) -> None:
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(2)
    run = title.add_run("北京本科普通批混合志愿方案")
    run.bold = True
    run.font.name = FONT_NAME
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
    run.font.size = Pt(16)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(6)
    run = subtitle.add_run("中外合办项目 + 普通批次项目，30个平行志愿")
    run.font.name = FONT_NAME
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
    run.font.size = Pt(9)


def add_header_row(table) -> None:
    header_cells = table.rows[0].cells
    for index, header in enumerate(HEADERS):
        header_cells[index].width = Cm(COLUMN_WIDTHS[index])
        set_cell_text(header_cells[index], header, font_size=7.8, bold=True)
        set_cell_shading(header_cells[index], "D9D9D9")


def add_batch_row(table, title: str, fill: str) -> None:
    row = table.add_row()
    merged = row.cells[0]
    for cell in row.cells[1:]:
        merged = merged.merge(cell)
    set_cell_text(merged, title, font_size=8.2, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT)
    set_cell_shading(merged, fill)


def add_data_row(table, row_data) -> None:
    cells = table.add_row().cells
    for index, value in enumerate(row_data):
        cells[index].width = Cm(COLUMN_WIDTHS[index])
        align = WD_ALIGN_PARAGRAPH.LEFT if index in (1, 5) else WD_ALIGN_PARAGRAPH.CENTER
        set_cell_text(cells[index], value, font_size=7.1, align=align)


def add_plan_table(document: Document) -> None:
    table = document.add_table(rows=1, cols=len(HEADERS))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    add_header_row(table)

    for batch in BATCHES:
        add_batch_row(table, batch["title"], batch["fill"])
        for row in batch["rows"]:
            add_data_row(table, row)


def add_notes(document: Document) -> None:
    note = document.add_paragraph()
    note.paragraph_format.space_before = Pt(8)
    note.paragraph_format.space_after = Pt(0)
    run = note.add_run(
        "说明：中外合办项目数据来自 data/gaokao.db；普通批次数据来自2025北京投档线PDF，"
        "普通批专业组内具体专业以北京教育考试院正式招生专业目录为准。本方案仅供参考。"
    )
    run.font.name = FONT_NAME
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
    run.font.size = Pt(8)


def main() -> int:
    document = Document()
    configure_page(document)
    set_doc_font(document)
    add_title(document)
    add_plan_table(document)
    add_notes(document)

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    document.save(OUTPUT_PATH)
    print(OUTPUT_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
