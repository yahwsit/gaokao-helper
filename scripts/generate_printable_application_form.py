"""
Generate a printable A4 portrait volunteer application form.

The output is a two-page Word document designed for direct printing:
rows 1-15 on page 1, rows 16-30 on page 2.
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
OUTPUT_PATH = os.path.join(BASE_DIR, "docs", "精排志愿填报表.docx")

FONT_NAME = "Microsoft YaHei"

HEADERS = ["志愿序号", "院校名称", "层次", "专业组", "专业1-3", "选科要求", "2025分数", "2025位次"]
COLUMN_WIDTHS = [1.15, 3.25, 1.35, 2.05, 4.35, 2.25, 1.25, 1.35]

BATCHES = [
    {
        "title": "冲刺区（1-5） - 概率30-50%",
        "fill": "F4CCCC",
        "rows": [
            [1, "中国农业大学", "985", "04中外合办", "经济学/传播学/农林经济管理", "不限", "609分", "9914"],
            [2, "中央民族大学", "985", "05/06中外合办", "数据科学与大数据技术/环境科学", "物化", "604/606分", "10979"],
            [3, "南京信息工程大学", "双一流", "02中外合办", "应用化学/环境工程", "物化", "606分", "10538"],
            [4, "上海大学-悉尼科技大学", "211", "03中外合办", "软件工程/环境工程/会计学", "物理/物化生/不限", "608分", "无"],
            [5, "宁波诺丁汉大学", "独立法人", "03中外合办", "电气/计算机/国际商务", "物理/物数/不限", "604分", "10979"],
        ],
    },
    {
        "title": "关键区（6-12） - 概率50-70%",
        "fill": "FCE5CD",
        "rows": [
            [6, "西交利物浦大学", "独立法人", "02/03中外合办", "计算机/金融数学/会计学", "物数/数学/不限", "603分", "11195"],
            [7, "苏州大学-莫纳什大学", "211", "05中外合办", "软件工程/环境工程/会计学", "物理/物化生/不限", "603分", "11195"],
            [8, "北京工业大学-都柏林", "211", "07/06中外合办", "软件工程/物联网工程", "物理/物化", "586/598分", "15084/12318"],
            [9, "中国药科大学", "211", "02中外合办", "药学", "物化", "601分", "11659"],
            [10, "南昌大学", "211", "03中外合办", "临床医学", "物化", "602分", "11426"],
            [11, "北京化工大学-伍伦贡", "211", "05中外合办", "软件工程/环境工程/会计学", "物理/物化生/不限", "592分", "13650"],
            [12, "合肥工业大学", "211", "03中外合办", "国际经济与贸易", "不限", "590分", "14102"],
        ],
    },
    {
        "title": "稳妥区（13-20） - 概率70-90%",
        "fill": "D9EAD3",
        "rows": [
            [13, "中国地质大学(武汉)", "211", "04/05中外合办", "计算机/环境工程", "物化", "580/594分", "16470"],
            [14, "西南交通大学", "211", "02/03中外合办", "电子信息/机械/土木", "物化", "577/585分", "17264"],
            [15, "北京林业大学-UBC", "211", "11中外合办", "生物工程/材料/经济学", "物化生/物化/不限", "585分", "15321"],
            [16, "中国矿业大学", "211", "04中外合办", "建筑环境", "物化", "576分", "17506"],
            [17, "河海大学", "211", "04中外合办", "环境科学", "物化", "580分", "16470"],
            [18, "中南财经政法大学", "211", "02/03中外合办", "数字经济/经济学/动画", "物化/不限", "576/597分", "17506"],
            [19, "大连海事大学", "211", "05中外合办", "机械设计/法学", "物化/不限", "583分", "15792"],
            [20, "安徽大学", "211", "01中外合办", "应用物理学", "物化", "582分", "16019"],
        ],
    },
    {
        "title": "兜底区（21-25） - 概率90-100%",
        "fill": "D9EAF7",
        "rows": [
            [21, "北京师范大学-港浸会UIC", "独立法人", "02/03中外合办", "计算机/统计/经济", "物数/数学/不限", "578/593分", "17004"],
            [22, "哈尔滨工程大学", "211", "11/12中外合办", "轮机工程/船舶", "物化", "579/602分", "16724"],
            [23, "东北林业大学", "211", "03中外合办", "计算机/生物技术/化学", "物化", "575分", "17754"],
            [24, "温州肯恩大学", "独立法人", "01中外合办", "计算机/心理学/英语", "物数/不限", "566分", "19949"],
            [25, "西北农林科技大学", "985", "05中外合办", "食品科学", "物化", "586分", "15084"],
        ],
    },
    {
        "title": "绝对兜底（26-30）",
        "fill": "EADCF8",
        "rows": [
            [26, "北京信息科技大学", "", "06中外合办", "数据科学/机械/电气", "物化", "532分", "28886"],
            [27, "首都经济贸易大学", "", "09中外合办", "统计学", "物化", "546分", "25137"],
            [28, "", "", "", "", "", "", ""],
            [29, "", "", "", "", "", "", ""],
            [30, "", "", "", "", "", "", ""],
        ],
    },
]


def set_doc_font(document: Document) -> None:
    styles = document.styles
    for style_name in ("Normal", "Title"):
        style = styles[style_name]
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


def set_cell_text(cell, text, font_size: float = 7.5, bold: bool = False, align=WD_ALIGN_PARAGRAPH.CENTER) -> None:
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


def add_title(document: Document, page_label: str) -> None:
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(2)
    run = title.add_run("北京高考中外合办项目志愿填报表（打印版）")
    run.bold = True
    run.font.name = FONT_NAME
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
    run.font.size = Pt(14)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(5)
    run = subtitle.add_run(page_label)
    run.font.name = FONT_NAME
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
    run.font.size = Pt(8)


def add_header_row(table) -> None:
    header_cells = table.rows[0].cells
    for index, header in enumerate(HEADERS):
        header_cells[index].width = Cm(COLUMN_WIDTHS[index])
        set_cell_text(header_cells[index], header, font_size=7.5, bold=True)
        set_cell_shading(header_cells[index], "D9D9D9")


def add_batch_row(table, title: str, fill: str) -> None:
    row = table.add_row()
    merged = row.cells[0]
    for cell in row.cells[1:]:
        merged = merged.merge(cell)
    set_cell_text(merged, title, font_size=8, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT)
    set_cell_shading(merged, fill)


def add_data_row(table, row_data) -> None:
    cells = table.add_row().cells
    for index, value in enumerate(row_data):
        cells[index].width = Cm(COLUMN_WIDTHS[index])
        align = WD_ALIGN_PARAGRAPH.LEFT if index in (1, 4, 5) else WD_ALIGN_PARAGRAPH.CENTER
        set_cell_text(cells[index], value, font_size=7.3, align=align)


def iter_page_batches(start: int, end: int):
    for batch in BATCHES:
        selected = [row for row in batch["rows"] if start <= int(row[0]) <= end]
        if selected:
            yield batch["title"], batch["fill"], selected


def add_form_table(document: Document, start: int, end: int) -> None:
    table = document.add_table(rows=1, cols=len(HEADERS))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    add_header_row(table)

    for title, fill, rows in iter_page_batches(start, end):
        add_batch_row(table, title, fill)
        for row in rows:
            add_data_row(table, row)


def add_signature_area(document: Document) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(8)
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run("考生确认签名：____________________    日期：______年____月____日")
    run.font.name = FONT_NAME
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
    run.font.size = Pt(10)

    note = document.add_paragraph()
    note.paragraph_format.space_before = Pt(0)
    note.paragraph_format.space_after = Pt(0)
    run = note.add_run("以上信息仅供参考，以北京教育考试院正式公布的招生专业目录为准")
    run.font.name = FONT_NAME
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
    run.font.size = Pt(8)


def configure_page(document: Document) -> None:
    section = document.sections[0]
    section.orientation = WD_ORIENT.PORTRAIT
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.15)
    section.bottom_margin = Cm(1.0)
    section.left_margin = Cm(0.9)
    section.right_margin = Cm(0.9)


def main() -> int:
    document = Document()
    configure_page(document)
    set_doc_font(document)

    add_title(document, "第1页：志愿1-15")
    add_form_table(document, 1, 15)
    add_signature_area(document)

    document.add_page_break()

    add_title(document, "第2页：志愿16-30")
    add_form_table(document, 16, 30)
    add_signature_area(document)

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    document.save(OUTPUT_PATH)
    print(OUTPUT_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
