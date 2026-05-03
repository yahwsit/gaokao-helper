"""
Flask Web 应用主入口。

本模块负责实现高考报名辅助系统第二期的本地 Web 界面与 API 服务，
并复用第一期已经完成的数据库与筛选逻辑。

设计说明：
1. 通过 `python backend/app.py` 直接启动 Flask 开发服务器。
2. 页面模板与静态资源统一放在项目根目录下的 `frontend/` 中。
3. 所有接口均返回 JSON，便于前端通过原生 JavaScript 发起 AJAX 调用。
4. 复用 `backend.filter.ProgramFilter` 中已经验证过的选科匹配、分数匹配规则，
   避免命令行版本与 Web 版本出现业务规则偏差。
"""

import os
import sys
from datetime import datetime
from io import BytesIO
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Set, Tuple

from flask import Flask, jsonify, render_template, request, send_file


# 将项目根目录加入模块搜索路径，保证直接运行当前文件时可以正常导入项目模块。
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(CURRENT_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from backend.database import get_connection
from backend.filter import ProgramFilter


# 选考科目固定选项。
SUBJECT_OPTIONS = ["物理", "化学", "生物", "历史", "政治", "地理"]

# 匹配类型固定顺序，既用于排序，也用于页面分组展示。
MATCH_TYPE_ORDER = ["稳妥", "冲刺", "保底", "无分数"]

# 匹配类型颜色映射，供前端直接读取。
MATCH_TYPE_COLORS = {
    "稳妥": "#4CAF50",
    "冲刺": "#FF9800",
    "保底": "#2196F3",
    "无分数": "#9E9E9E",
}

# 首页层次筛选固定选项。
LEVEL_FILTER_OPTIONS = ["985", "211", "双一流", "独立法人", "普通本科"]

# 概率等级颜色映射，供前端概率页和统计页统一使用。
PROBABILITY_LEVEL_COLORS = {
    "高": "#2E8B57",
    "中": "#F39C12",
    "低": "#D64541",
}

# 分数分布区间配置，供统计页和概率汇总共用。
SCORE_RANGE_BUCKETS = [
    {"label": "530-550", "min": 530, "max": 549},
    {"label": "550-570", "min": 550, "max": 569},
    {"label": "570-590", "min": 570, "max": 589},
    {"label": "590-610", "min": 590, "max": 609},
    {"label": "610-630", "min": 610, "max": 629},
    {"label": "630-655", "min": 630, "max": 655},
]


# 创建 Flask 应用，并显式指定模板与静态资源目录。
app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "frontend", "templates"),
    static_folder=os.path.join(BASE_DIR, "frontend", "static"),
)


def get_program_filter() -> ProgramFilter:
    """
    创建筛选引擎实例。

    参数说明：
    - 无。

    返回值说明：
    - 返回 `ProgramFilter` 实例。

    关键逻辑说明：
    - `ProgramFilter` 内部持有数据库连接，因此每次请求创建一个独立实例，
      使用完毕后由调用方负责关闭连接，避免连接长期挂起。
    """

    return ProgramFilter()


def close_program_filter(program_filter: ProgramFilter) -> None:
    """
    安全关闭筛选引擎持有的数据库连接。

    参数说明：
    - program_filter: 已创建的筛选引擎实例。

    返回值说明：
    - 无。

    关键逻辑说明：
    - 命令行版本没有显式暴露关闭函数，Web 版本这里统一补一个安全关闭入口。
    """

    try:
        program_filter.connection.close()
    except Exception:
        # 连接已关闭或关闭失败时不再继续抛错，避免影响主流程。
        pass


def parse_csv_text(text: Optional[str]) -> List[str]:
    """
    将逗号分隔文本解析为字符串列表。

    参数说明：
    - text: 可能为空的逗号分隔字符串，例如 `物理,化学,生物`。

    返回值说明：
    - 返回去重前、去空白后的列表，保留原有顺序。

    关键逻辑说明：
    - 学生信息、偏好省份、选考科目都使用了类似的存储格式。
    - Web 层统一由该函数负责基础解析，避免重复写拆分逻辑。
    """

    if not text:
        return []
    return [item.strip() for item in text.split(",") if item and item.strip()]


def parse_subject_set(subjects: Optional[List[str]]) -> Set[str]:
    """
    将前端传入的选科列表规范化为集合。

    参数说明：
    - subjects: 选科列表，元素可能含有空白或非法值。

    返回值说明：
    - 返回仅包含受支持选科的集合。

    关键逻辑说明：
    - 只保留系统支持的六门科目，避免异常值影响筛选结果。
    """

    if not subjects:
        return set()
    return {subject.strip() for subject in subjects if subject.strip() in SUBJECT_OPTIONS}


def calculate_estimated_score(estimated_min: Optional[int], estimated_max: Optional[int]) -> Optional[int]:
    """
    根据分数区间计算中间参考分。

    参数说明：
    - estimated_min: 预估最低分。
    - estimated_max: 预估最高分。

    返回值说明：
    - 若上下限齐全，则返回二者平均值的整数结果。
    - 若只提供单侧数值，则返回已有数值。
    - 若都为空，则返回 None。

    关键逻辑说明：
    - 第一期开启筛选时使用 `estimated_score` 作为比较核心分数，
      因此 Web 端新增与编辑考生时也需要同步维护该字段。
    """

    if estimated_min is None and estimated_max is None:
        return None
    if estimated_min is None:
        return estimated_max
    if estimated_max is None:
        return estimated_min
    return int((estimated_min + estimated_max) / 2)


def normalize_int(value: object) -> Optional[int]:
    """
    将输入值规范化为整数。

    参数说明：
    - value: 表单、JSON、数据库之外的任意输入值。

    返回值说明：
    - 可转换时返回整数。
    - 空字符串、None 或无法转换时返回 None。

    关键逻辑说明：
    - 前端输入框在未填写时经常传回空字符串，不能直接 `int()` 转换。
    """

    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def format_tuition(tuition: Optional[int]) -> str:
    """
    将学费数值格式化为前端展示文本。

    参数说明：
    - tuition: 学费整数，单位为元/年。

    返回值说明：
    - 有值时返回带千分位的中文文本。
    - 无值时返回 `不限/未知` 风格文本中的 `未知`。

    关键逻辑说明：
    - 页面多处需要展示学费，因此在后端统一转换，减少前端重复处理。
    """

    if tuition is None:
        return "未知"
    return f"{tuition:,} 元/年"


def normalize_program_level(program: Dict[str, object]) -> str:
    """
    将项目层次归一化为首页筛选使用的五类。

    参数说明：
    - program: 项目基础信息。

    返回值说明：
    - 返回 `985 / 211 / 双一流 / 独立法人 / 普通本科` 之一。
    """

    if int(program.get("is_independent") or 0) == 1:
        return "独立法人"

    tier = (program.get("tier") or "").strip()
    if tier in {"985", "211", "双一流"}:
        return tier
    return "普通本科"


def serialize_student(row: Dict[str, object]) -> Dict[str, object]:
    """
    将数据库中的考生记录转换为前端友好的 JSON 结构。

    参数说明：
    - row: 数据库查询得到的考生字典。

    返回值说明：
    - 返回已经补充列表字段与默认值的考生字典。

    关键逻辑说明：
    - 数据库中 `selected_subjects`、`preferred_provinces` 存储为字符串，
      前端表单更适合直接接收数组形式。
    """

    return {
        "id": row.get("id"),
        "name": row.get("name") or "",
        "estimated_min": row.get("estimated_min"),
        "estimated_max": row.get("estimated_max"),
        "estimated_score": row.get("estimated_score"),
        "selected_subjects": parse_csv_text(row.get("selected_subjects")),
        "selected_subjects_text": row.get("selected_subjects") or "",
        "language": row.get("language") or "",
        "preferred_provinces": parse_csv_text(row.get("preferred_provinces")),
        "preferred_provinces_text": row.get("preferred_provinces") or "",
        "max_tuition": row.get("max_tuition"),
        "created_at": row.get("created_at"),
    }


def fetch_all_students() -> List[Dict[str, object]]:
    """
    读取全部考生列表。

    参数说明：
    - 无。

    返回值说明：
    - 返回按 `id` 倒序排列的考生列表。

    关键逻辑说明：
    - 首页默认取最新创建的一名考生作为“当前考生”。
    - 考生管理页则直接展示完整列表。
    """

    connection = get_connection()
    try:
        rows = connection.execute(
            """
            SELECT *
            FROM students
            ORDER BY id DESC
            """
        ).fetchall()
        return [serialize_student(dict(row)) for row in rows]
    finally:
        connection.close()


def fetch_current_student() -> Optional[Dict[str, object]]:
    """
    读取当前默认考生。

    参数说明：
    - 无。

    返回值说明：
    - 若存在考生，则返回最新一条考生记录。
    - 若暂无考生，则返回 None。

    关键逻辑说明：
    - 第二期首页要求展示当前考生信息卡片，这里统一约定使用最新记录。
    """

    students = fetch_all_students()
    return students[0] if students else None


def fetch_data_overview() -> Dict[str, int]:
    """
    读取首页需要的数据概览统计。

    参数说明：
    - 无。

    返回值说明：
    - 返回项目总数、专业总数、分数记录总数的字典。

    关键逻辑说明：
    - 该统计较轻量，直接使用三个聚合查询即可。
    """

    connection = get_connection()
    try:
        program_count = connection.execute("SELECT COUNT(*) AS count_value FROM programs").fetchone()["count_value"]
        major_count = connection.execute("SELECT COUNT(*) AS count_value FROM majors").fetchone()["count_value"]
        score_count = connection.execute("SELECT COUNT(*) AS count_value FROM admission_scores").fetchone()["count_value"]
        return {
            "program_count": int(program_count),
            "major_count": int(major_count),
            "score_count": int(score_count),
        }
    finally:
        connection.close()


def fetch_provinces() -> List[str]:
    """
    读取数据库中出现过的全部项目省份。

    参数说明：
    - 无。

    返回值说明：
    - 返回按中文排序后的省份列表。

    关键逻辑说明：
    - 首页筛选面板的省份偏好选项直接来自数据库实际值，避免手工维护。
    """

    connection = get_connection()
    try:
        rows = connection.execute(
            """
            SELECT DISTINCT province
            FROM programs
            WHERE province IS NOT NULL
              AND TRIM(province) <> ''
            ORDER BY province
            """
        ).fetchall()
        return [row["province"] for row in rows]
    finally:
        connection.close()


def pick_student_for_analysis(student_id: Optional[int]) -> Optional[Dict[str, object]]:
    """
    根据传入的考生 ID 选择用于详情分析的考生。

    参数说明：
    - student_id: 可选的考生主键。

    返回值说明：
    - 若找到对应考生则返回该考生。
    - 若未提供或找不到，则回退到最新考生。

    关键逻辑说明：
    - 项目详情页默认基于“当前考生”做分析，但保留通过参数切换考生的能力。
    """

    connection = get_connection()
    try:
        row = None
        if student_id is not None:
            row = connection.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        if row is None:
            row = connection.execute(
                """
                SELECT *
                FROM students
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        return serialize_student(dict(row)) if row else None
    finally:
        connection.close()


def build_program_output(
    program_filter: ProgramFilter,
    program: Dict[str, object],
    matched_majors: List[Dict[str, object]],
    all_majors: List[Dict[str, object]],
    score_record: Optional[Dict[str, object]],
    match_type: str,
) -> Dict[str, object]:
    """
    组装单个项目的前端展示结构。

    参数说明：
    - program_filter: 筛选器实例，用于复用展示辅助函数。
    - program: 项目基础信息。
    - matched_majors: 与当前条件匹配的专业列表。
    - all_majors: 项目下全部专业列表。
    - score_record: 选中的参考分数记录，可为空。
    - match_type: 已计算好的匹配类型。

    返回值说明：
    - 返回前端项目卡片与 API 公用的数据字典。

    关键逻辑说明：
    - 首页卡片展示字段较多，统一在后端完成格式化与结构拼装，
      可以让前端模板逻辑更单纯。
    """

    return {
        "id": program.get("id"),
        "name": program.get("name"),
        "chinese_partner": program.get("chinese_partner"),
        "foreign_partner": program.get("foreign_partner"),
        "partner_country": program.get("partner_country"),
        "province": program.get("province"),
        "city": program.get("city"),
        "tier": program.get("tier"),
        "level_category": normalize_program_level(program),
        "program_type": program.get("program_type"),
        "duration": program.get("duration"),
        "degree_type": program.get("degree_type"),
        "language": program.get("language"),
        "tuition": program.get("tuition"),
        "tuition_text": format_tuition(program.get("tuition")),
        "website": program.get("website"),
        "approval_number": program.get("approval_number"),
        "notes": program.get("notes"),
        "is_independent": int(program.get("is_independent") or 0),
        "independent_note": program.get("independent_note"),
        "match_type": match_type,
        "match_color": MATCH_TYPE_COLORS[match_type],
        "match_detail": program_filter.build_match_detail(
            match_type,
            len(matched_majors),
            len(all_majors),
        ),
        "matched_major_count": len(matched_majors),
        "total_major_count": len(all_majors),
        "matched_majors": matched_majors,
        "matched_major_names": [major.get("name") for major in matched_majors],
        "score_record": score_record,
        "score_summary": {
            "year": score_record.get("year") if score_record else None,
            "province": score_record.get("province") if score_record else None,
            "batch": score_record.get("batch") if score_record else None,
            "min_score": score_record.get("min_score") if score_record else None,
            "avg_score": score_record.get("avg_score") if score_record else None,
            "min_rank": score_record.get("min_rank") if score_record else None,
        },
    }


def filter_programs_for_web(payload: Dict[str, object]) -> Tuple[List[Dict[str, object]], Dict[str, object]]:
    """
    按 Web 端筛选条件执行项目过滤。

    参数说明：
    - payload: 前端 POST 传入的筛选参数字典。

    返回值说明：
    - 返回二元组：
      1. 符合条件的项目列表。
      2. 规范化后的筛选条件字典，便于前端回显。

    关键逻辑说明：
    - 先复用第一期筛选器完成“选科 + 分数”的核心匹配。
    - 再叠加本期新增的省份、学费、匹配类型过滤。
    - 使用 `estimated_min/estimated_max` 中间值作为本次筛选分数。
    """

    estimated_min = normalize_int(payload.get("estimated_min"))
    estimated_max = normalize_int(payload.get("estimated_max"))
    estimated_score = calculate_estimated_score(estimated_min, estimated_max)
    subjects = sorted(parse_subject_set(payload.get("subjects")))
    provinces = [item.strip() for item in (payload.get("provinces") or []) if item and item.strip()]
    max_tuition = normalize_int(payload.get("max_tuition"))
    match_types = [item for item in (payload.get("match_types") or []) if item in MATCH_TYPE_ORDER]
    if "level_filters" in payload:
        level_filters = [item for item in (payload.get("level_filters") or []) if item in LEVEL_FILTER_OPTIONS]
    else:
        level_filters = LEVEL_FILTER_OPTIONS[:]

    normalized_filters = {
        "estimated_min": estimated_min,
        "estimated_max": estimated_max,
        "estimated_score": estimated_score,
        "subjects": subjects,
        "provinces": provinces,
        "max_tuition": max_tuition,
        "match_types": match_types or MATCH_TYPE_ORDER[:],
        "level_filters": level_filters,
    }

    if estimated_score is None:
        return [], normalized_filters

    student = {
        "estimated_score": estimated_score,
        "selected_subjects": ",".join(subjects),
    }

    program_filter = get_program_filter()
    try:
        programs = program_filter.fetch_program_rows()
        majors_by_program = program_filter.fetch_majors_by_program()
        scores_by_program = program_filter.fetch_scores_by_program()
        student_subjects = program_filter.parse_subjects(student["selected_subjects"])
        results: List[Dict[str, object]] = []

        for program in programs:
            if normalize_program_level(program) not in level_filters:
                continue

            if provinces and (program.get("province") not in provinces):
                continue

            tuition = program.get("tuition")
            if max_tuition is not None and tuition is not None and int(tuition) > max_tuition:
                continue

            all_majors = majors_by_program.get(program["id"], [])
            matched_majors = [
                major
                for major in all_majors
                if program_filter.is_major_subject_matched(
                    major.get("subject_requirements"),
                    student_subjects,
                )
            ]

            # 保持与命令行版本一致：存在专业时必须至少命中一个专业才能展示。
            if all_majors and not matched_majors:
                continue

            score_record = program_filter.choose_best_score_record(
                scores_by_program.get(program["id"], []),
                estimated_score,
            )

            if score_record is None:
                match_type = "无分数"
            else:
                match_type = program_filter.get_program_score_level(
                    estimated_score,
                    score_record.get("min_score"),
                    score_record.get("avg_score"),
                )
                if match_type is None:
                    continue

            if match_types and match_type not in match_types:
                continue

            results.append(
                build_program_output(
                    program_filter=program_filter,
                    program=program,
                    matched_majors=matched_majors,
                    all_majors=all_majors,
                    score_record=score_record,
                    match_type=match_type,
                )
            )

        results.sort(
            key=lambda item: (
                ProgramFilter.CATEGORY_PRIORITY[item["match_type"]],
                -item["matched_major_count"],
                item["name"] or "",
            )
        )
        return results, normalized_filters
    finally:
        close_program_filter(program_filter)


def build_export_major_text(item: Dict[str, object]) -> str:
    """
    生成志愿表中的专业展示文本。

    参数说明：
    - item: 单个筛选结果。

    返回值说明：
    - 返回压缩后的专业名称文本。
    """

    major_names = [name for name in item.get("matched_major_names", []) if name]
    if not major_names:
        return "暂无专业信息"
    text = "、".join(major_names)
    return text if len(text) <= 80 else f"{text[:80]}..."


def build_export_requirement_text(item: Dict[str, object]) -> str:
    """
    生成志愿表中的选科要求文本。
    """

    requirements = []
    for major in item.get("matched_majors", []) or []:
        requirement = (major.get("subject_requirements") or "不限").strip() or "不限"
        if requirement not in requirements:
            requirements.append(requirement)
    return "、".join(requirements) if requirements else "不限"


def build_volunteer_document(results: List[Dict[str, object]], normalized_filters: Dict[str, object]) -> BytesIO:
    """
    根据当前筛选结果生成 Word 志愿表。

    参数说明：
    - results: 当前筛选结果。
    - normalized_filters: 标准化后的筛选条件。

    返回值说明：
    - 返回已经写入文档内容的 BytesIO。
    """

    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt

    headers = ["序号", "项目名称", "中方院校", "层次", "独立法人", "分数", "位次", "学费", "可报专业", "选科要求"]
    widths = [1.0, 4.2, 3.0, 1.35, 1.35, 1.2, 1.5, 2.0, 4.2, 2.4]

    document = Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width = Cm(29.7)
    section.page_height = Cm(21)
    section.top_margin = Cm(1.1)
    section.bottom_margin = Cm(1.0)
    section.left_margin = Cm(0.8)
    section.right_margin = Cm(0.8)

    for style_name in ("Normal", "Title"):
        style = document.styles[style_name]
        style.font.name = "Microsoft YaHei"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title.add_run("中外合作办学项目志愿筛选表")
    title_run.bold = True
    title_run.font.size = Pt(16)
    title_run.font.name = "Microsoft YaHei"
    title_run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    summary = document.add_paragraph()
    summary.alignment = WD_ALIGN_PARAGRAPH.CENTER
    summary_text = (
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')} | "
        f"参考分：{normalized_filters.get('estimated_score') or '未提供'} | "
        f"结果数：{len(results)}"
    )
    summary.add_run(summary_text).font.size = Pt(9)

    table = document.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = False

    header_cells = table.rows[0].cells
    for index, header in enumerate(headers):
        header_cells[index].width = Cm(widths[index])
        paragraph = header_cells[index].paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = paragraph.add_run(header)
        run.bold = True
        run.font.size = Pt(8)
        run.font.name = "Microsoft YaHei"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    for index, item in enumerate(results, start=1):
        score_summary = item.get("score_summary") or {}
        row_values = [
            index,
            item.get("name") or "",
            item.get("chinese_partner") or "",
            item.get("level_category") or item.get("tier") or "",
            "是" if item.get("is_independent") else "否",
            score_summary.get("min_score") or "",
            score_summary.get("min_rank") or "",
            item.get("tuition_text") or "",
            build_export_major_text(item),
            build_export_requirement_text(item),
        ]
        cells = table.add_row().cells
        for cell_index, value in enumerate(row_values):
            cells[cell_index].width = Cm(widths[cell_index])
            paragraph = cells[cell_index].paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT if cell_index in (1, 2, 8, 9) else WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.add_run(str(value))
            run.font.size = Pt(7)
            run.font.name = "Microsoft YaHei"
            run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    output = BytesIO()
    document.save(output)
    output.seek(0)
    return output


def fetch_program_detail(program_id: int, student_id: Optional[int] = None) -> Optional[Dict[str, object]]:
    """
    读取单个项目详情，并生成与当前考生的匹配分析。

    参数说明：
    - program_id: 项目主键 ID。
    - student_id: 可选，指定用于分析的考生 ID。

    返回值说明：
    - 若项目存在，则返回完整详情字典。
    - 若项目不存在，则返回 None。

    关键逻辑说明：
    - 详情页既要展示项目所有字段，也要展示专业列表、录取分数和考生匹配分析。
    - 匹配分析仍复用第一期规则，确保首页和详情页逻辑一致。
    """

    program_filter = get_program_filter()
    try:
        row = program_filter.connection.execute(
            "SELECT * FROM programs WHERE id = ?",
            (program_id,),
        ).fetchone()
        if row is None:
            return None

        program = dict(row)
        majors = [
            dict(item)
            for item in program_filter.connection.execute(
                """
                SELECT *
                FROM majors
                WHERE program_id = ?
                ORDER BY id
                """,
                (program_id,),
            ).fetchall()
        ]
        scores = [
            dict(item)
            for item in program_filter.connection.execute(
                """
                SELECT *
                FROM admission_scores
                WHERE program_id = ?
                ORDER BY year DESC, id DESC
                """,
                (program_id,),
            ).fetchall()
        ]

        student = pick_student_for_analysis(student_id)
        analysis = None

        if student is not None:
            student_subjects = program_filter.parse_subjects(student.get("selected_subjects_text"))
            matched_majors = []
            unmatched_majors = []

            for major in majors:
                if program_filter.is_major_subject_matched(major.get("subject_requirements"), student_subjects):
                    matched_majors.append(major)
                else:
                    unmatched_majors.append(major)

            reference_score = student.get("estimated_score")
            best_score = None
            score_match_type = "无分数"
            if reference_score is not None:
                best_score = program_filter.choose_best_score_record(scores, int(reference_score))
                if best_score is not None:
                    score_match_type = program_filter.get_program_score_level(
                        int(reference_score),
                        best_score.get("min_score"),
                        best_score.get("avg_score"),
                    ) or "未达线"

            analysis = {
                "student": student,
                "matched_major_count": len(matched_majors),
                "total_major_count": len(majors),
                "matched_majors": matched_majors,
                "unmatched_majors": unmatched_majors,
                "score_match_type": score_match_type,
                "score_match_color": MATCH_TYPE_COLORS.get(score_match_type, "#E53935"),
                "best_score_record": best_score,
            }

        return {
            "program": {
                **program,
                "tuition_text": format_tuition(program.get("tuition")),
            },
            "majors": majors,
            "scores": scores,
            "analysis": analysis,
        }
    finally:
        close_program_filter(program_filter)


def build_distribution(items: List[Optional[str]], unknown_label: str = "未标注") -> List[Dict[str, object]]:
    """
    将字符串列表统计为名称-数量分布。

    参数说明：
    - items: 待统计的字符串列表，允许包含空值。
    - unknown_label: 空值时使用的占位名称。

    返回值说明：
    - 返回按数量降序、名称升序排列的统计结果列表。

    关键逻辑说明：
    - 省份、国家、层次、专业门类等统计场景都可以复用这一逻辑。
    """

    counter = Counter(item or unknown_label for item in items)
    return [
        {"name": name, "count": count}
        for name, count in sorted(counter.items(), key=lambda pair: (-pair[1], pair[0]))
    ]


def build_tuition_distribution(rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    """
    统计学费区间分布。

    参数说明：
    - rows: 项目记录列表。

    返回值说明：
    - 返回多个固定区间及其数量。

    关键逻辑说明：
    - 使用固定区间可以让前端无需额外解释坐标轴，直接展示文字标签即可。
    """

    buckets = [
        {"label": "3万元以下", "min": None, "max": 29999, "count": 0},
        {"label": "3万-5万元", "min": 30000, "max": 49999, "count": 0},
        {"label": "5万-8万元", "min": 50000, "max": 79999, "count": 0},
        {"label": "8万-10万元", "min": 80000, "max": 99999, "count": 0},
        {"label": "10万元以上", "min": 100000, "max": None, "count": 0},
        {"label": "未提供", "min": None, "max": None, "count": 0},
    ]

    for row in rows:
        tuition = row.get("tuition")
        if tuition is None:
            buckets[-1]["count"] += 1
            continue

        for bucket in buckets[:-1]:
            min_value = bucket["min"]
            max_value = bucket["max"]
            is_min_ok = True if min_value is None else tuition >= min_value
            is_max_ok = True if max_value is None else tuition <= max_value
            if is_min_ok and is_max_ok:
                bucket["count"] += 1
                break

    return [{"name": bucket["label"], "count": bucket["count"]} for bucket in buckets]


def fetch_student_by_id(student_id: int) -> Optional[Dict[str, object]]:
    """
    根据主键读取单个考生。

    参数说明：
    - student_id: 考生主键 ID。

    返回值说明：
    - 找到时返回序列化后的考生字典。
    - 未找到时返回 None。

    关键逻辑说明：
    - 概率分析接口需要明确按指定考生计算，因此这里提供独立读取函数，
      避免在多个接口中重复编写同样的数据库访问代码。
    """

    connection = get_connection()
    try:
        row = connection.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        return serialize_student(dict(row)) if row else None
    finally:
        connection.close()


def group_scores_by_year(score_rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    """
    将项目分数记录按年份聚合为趋势数据。

    参数说明：
    - score_rows: 某个项目的全部录取分数字典列表。

    返回值说明：
    - 返回按年份升序排列的列表，每项包含 `year`、`min`、`avg`。

    关键逻辑说明：
    - 同一项目在同一年可能存在多条专业分数记录。
    - 为了绘制项目趋势图，这里按年计算“该年最低分的平均值”和“该年平均分的平均值”，
      让单年多专业数据可以被压缩成一条趋势线。
    """

    score_map: Dict[int, Dict[str, List[int]]] = {}
    for row in score_rows:
        year = row.get("year")
        if year is None:
            continue

        if year not in score_map:
            score_map[year] = {"min_scores": [], "avg_scores": []}

        if row.get("min_score") is not None:
            score_map[year]["min_scores"].append(int(row["min_score"]))
        if row.get("avg_score") is not None:
            score_map[year]["avg_scores"].append(int(row["avg_score"]))

    grouped_rows: List[Dict[str, object]] = []
    for year in sorted(score_map.keys()):
        min_scores = score_map[year]["min_scores"]
        avg_scores = score_map[year]["avg_scores"]
        grouped_rows.append(
            {
                "year": year,
                "min": round(sum(min_scores) / len(min_scores)) if min_scores else None,
                "avg": round(sum(avg_scores) / len(avg_scores)) if avg_scores else None,
            }
        )
    return grouped_rows


def analyze_score_trend(year_scores: List[Dict[str, object]]) -> str:
    """
    根据近年最低分变化判断项目分数趋势。

    参数说明：
    - year_scores: 按年份升序排列的趋势数据列表，每项至少包含 `min`。

    返回值说明：
    - 返回 `上升 / 下降 / 稳定 / 波动` 之一。

    关键逻辑说明：
    - “连续 2 年上升/下降”按相邻年份最低分连续同向变动判断。
    - “稳定”按全部年份最低分最大值与最小值差不超过 5 分判断。
    - 其余场景统一归入“波动”。
    """

    min_scores = [item.get("min") for item in year_scores if item.get("min") is not None]
    if len(min_scores) < 2:
        return "稳定"

    if len(min_scores) >= 3:
        if min_scores[-3] > min_scores[-2] > min_scores[-1]:
            return "下降"
        if min_scores[-3] < min_scores[-2] < min_scores[-1]:
            return "上升"

    if max(min_scores) - min(min_scores) <= 5:
        return "稳定"
    return "波动"


def calculate_base_probability(student_score: int, latest_min_score: Optional[int], latest_avg_score: Optional[int]) -> Tuple[int, str]:
    """
    根据分数差值规则计算基础概率百分比与原因区间描述。

    参数说明：
    - student_score: 考生预估参考分。
    - latest_min_score: 项目最新年份参考最低分。
    - latest_avg_score: 项目最新年份参考平均分，可为空。

    返回值说明：
    - 返回二元组：
      1. 基础概率百分比整数。
      2. 说明当前分数区间的中文描述。

    关键逻辑说明：
    - 严格按题目要求使用“平均分 + 10 / 最低分 + 10 / 最低分 / 最低分 - 10”四个阈值。
    - 平均分缺失时退化为使用最低分作为参考平均分，保证历史缺失数据仍可计算。
    """

    if latest_min_score is None:
        return 35, "该项目缺少完整录取分数，只能给出保守估计"

    comparison_avg = latest_avg_score if latest_avg_score is not None else latest_min_score

    if student_score >= comparison_avg + 10:
        return 88, "考生分数明显高于近年平均分，属于相对稳妥区间"
    if student_score >= latest_min_score + 10:
        return 72, "考生分数高于近年最低分 10 分以上，属于较有把握区间"
    if student_score >= latest_min_score:
        return 52, "考生分数达到近年最低分，属于冲刺区间"
    if student_score >= latest_min_score - 10:
        return 28, "考生分数略低于近年最低分，属于边缘冲刺区间"
    return 12, "考生分数低于近年最低分 10 分以上，录取风险较高"


def adjust_probability_by_major_match(base_percentage: int, matched_major_count: int, total_major_count: int) -> Tuple[int, str]:
    """
    按选科匹配率修正概率百分比。

    参数说明：
    - base_percentage: 按分数差值得到的基础概率。
    - matched_major_count: 选科匹配专业数量。
    - total_major_count: 项目总专业数量。

    返回值说明：
    - 返回二元组：
      1. 修正后的概率百分比。
      2. 匹配率说明文本。

    关键逻辑说明：
    - 匹配率 >= 50% 时加 10 分。
    - 匹配率 < 30% 时减 10 分。
    - 若项目没有专业数据，则不额外增减，避免对数据缺失项目过度惩罚。
    """

    if total_major_count <= 0:
        return max(1, min(99, base_percentage)), "项目暂无专业数据，未做选科匹配修正"

    match_ratio = matched_major_count / total_major_count
    if match_ratio >= 0.5:
        return min(99, base_percentage + 10), f"选科匹配率 {round(match_ratio * 100)}%，概率上调 10%"
    if match_ratio < 0.3:
        return max(1, base_percentage - 10), f"选科匹配率 {round(match_ratio * 100)}%，概率下调 10%"
    return max(1, min(99, base_percentage)), f"选科匹配率 {round(match_ratio * 100)}%，概率不做修正"


def get_probability_level(percentage: int) -> str:
    """
    根据概率百分比映射为高、中、低三级标签。

    参数说明：
    - percentage: 已完成修正的概率百分比。

    返回值说明：
    - 返回 `高 / 中 / 低` 之一。

    关键逻辑说明：
    - 百分比本身保留更细粒度信息，页面展示与统计聚合则使用三级标签。
    """

    if percentage >= 70:
        return "高"
    if percentage >= 40:
        return "中"
    return "低"


def build_probability_reason(
    student_score: int,
    latest_min_score: Optional[int],
    latest_avg_score: Optional[int],
    score_reason: str,
    match_reason: str,
    trend: str,
) -> str:
    """
    生成单个项目的概率分析说明文本。

    参数说明：
    - student_score: 考生预估参考分。
    - latest_min_score: 最新年份最低分。
    - latest_avg_score: 最新年份平均分。
    - score_reason: 分数区间原因描述。
    - match_reason: 选科修正原因描述。
    - trend: 项目趋势结论。

    返回值说明：
    - 返回适合前端直接展示的完整中文说明。

    关键逻辑说明：
    - 说明文本需同时覆盖“分数差值依据 + 选科匹配修正 + 录取趋势判断”，
      让用户知道概率结果不是单一分数阈值推出来的。
    """

    if latest_min_score is None:
        score_summary = f"考生参考分为 {student_score} 分"
    else:
        if latest_avg_score is None:
            score_summary = f"考生 {student_score} 分，对比近年最低分 {latest_min_score} 分"
        else:
            score_summary = (
                f"考生 {student_score} 分，对比近年最低分 {latest_min_score} 分、"
                f"平均分 {latest_avg_score} 分"
            )

    return f"{score_summary}；{score_reason}；{match_reason}；项目趋势为{trend}"


def fetch_program_probability_analysis(
    student_id: int,
    program_ids: Optional[List[int]] = None,
) -> Dict[str, object]:
    """
    按指定考生计算项目录取概率分析结果。

    参数说明：
    - student_id: 需要参与分析的考生主键 ID。
    - program_ids: 可选项目 ID 列表；为空时自动计算全部“画像匹配项目”。

    返回值说明：
    - 返回包含考生信息、项目概率列表和概率汇总的字典。

    关键逻辑说明：
    - 若未显式传入 `program_ids`，则按考生选科、省份偏好、最高学费筛出候选项目。
    - 显式传入 `program_ids` 时，即使选科匹配较低也会参与计算，便于单项目单独查看概率。
    """

    student = fetch_student_by_id(student_id)
    if student is None:
        raise ValueError("未找到指定考生。")

    student_score = student.get("estimated_score")
    if student_score is None:
        raise ValueError("当前考生缺少预估参考分，无法进行概率分析。")

    normalized_program_ids = [int(item) for item in (program_ids or []) if normalize_int(item) is not None]
    preferred_provinces = set(student.get("preferred_provinces") or [])
    max_tuition = student.get("max_tuition")

    program_filter = get_program_filter()
    try:
        programs = program_filter.fetch_program_rows()
        majors_by_program = program_filter.fetch_majors_by_program()
        scores_by_program = program_filter.fetch_scores_by_program()
        student_subjects = program_filter.parse_subjects(student.get("selected_subjects_text"))

        probability_items: List[Dict[str, object]] = []
        for program in programs:
            program_id = int(program["id"])

            if normalized_program_ids and program_id not in normalized_program_ids:
                continue

            if not normalized_program_ids:
                if preferred_provinces and program.get("province") not in preferred_provinces:
                    continue
                tuition = program.get("tuition")
                if max_tuition is not None and tuition is not None and int(tuition) > int(max_tuition):
                    continue

            all_majors = majors_by_program.get(program_id, [])
            matched_majors = [
                major
                for major in all_majors
                if program_filter.is_major_subject_matched(major.get("subject_requirements"), student_subjects)
            ]

            if not normalized_program_ids and all_majors and not matched_majors:
                continue

            score_rows = scores_by_program.get(program_id, [])
            year_scores = group_scores_by_year(score_rows)
            latest_score = year_scores[-1] if year_scores else {"min": None, "avg": None}
            trend = analyze_score_trend(year_scores)
            base_percentage, score_reason = calculate_base_probability(
                int(student_score),
                latest_score.get("min"),
                latest_score.get("avg"),
            )
            final_percentage, match_reason = adjust_probability_by_major_match(
                base_percentage,
                len(matched_majors),
                len(all_majors),
            )
            probability_level = get_probability_level(final_percentage)

            probability_items.append(
                {
                    "program_id": program_id,
                    "program_name": program.get("name"),
                    "estimated_score": int(student_score),
                    "probability": {
                        "level": probability_level,
                        "percentage": final_percentage,
                        "reason": build_probability_reason(
                            int(student_score),
                            latest_score.get("min"),
                            latest_score.get("avg"),
                            score_reason,
                            match_reason,
                            trend,
                        ),
                        "trend": trend,
                        "year_scores": year_scores,
                        "color": PROBABILITY_LEVEL_COLORS[probability_level],
                    },
                    "location": {
                        "province": program.get("province"),
                        "city": program.get("city"),
                    },
                    "school": {
                        "chinese_partner": program.get("chinese_partner"),
                        "foreign_partner": program.get("foreign_partner"),
                        "partner_country": program.get("partner_country"),
                    },
                    "matched_majors": [major.get("name") for major in matched_majors],
                    "matched_major_count": len(matched_majors),
                    "total_major_count": len(all_majors),
                    "match_ratio": round((len(matched_majors) / len(all_majors)) * 100) if all_majors else 0,
                }
            )

        probability_items.sort(
            key=lambda item: (
                {"高": 0, "中": 1, "低": 2}[item["probability"]["level"]],
                -item["probability"]["percentage"],
                item["program_name"] or "",
            )
        )

        summary_counter = Counter(item["probability"]["level"] for item in probability_items)
        overall_message = "暂无可分析项目。"
        if probability_items:
            average_probability = round(
                sum(item["probability"]["percentage"] for item in probability_items) / len(probability_items)
            )
            overall_message = (
                f"共分析 {len(probability_items)} 个项目，平均录取概率约 {average_probability}% ，"
                f"其中高概率 {summary_counter.get('高', 0)} 个。"
            )

        return {
            "student": student,
            "programs": probability_items,
            "summary": {
                "high": summary_counter.get("高", 0),
                "medium": summary_counter.get("中", 0),
                "low": summary_counter.get("低", 0),
                "total": len(probability_items),
                "message": overall_message,
            },
        }
    finally:
        close_program_filter(program_filter)


def build_score_distribution(scores: List[Dict[str, object]]) -> List[Dict[str, object]]:
    """
    统计录取最低分的区间分布。

    参数说明：
    - scores: 全部录取分数字典列表。

    返回值说明：
    - 返回固定分数区间对应的数量列表。

    关键逻辑说明：
    - 这里统一使用 `min_score` 作为分布口径，贴合“录取线分布”的业务理解。
    """

    distribution = []
    for bucket in SCORE_RANGE_BUCKETS:
        count = 0
        for row in scores:
            min_score = row.get("min_score")
            if min_score is None:
                continue
            if bucket["min"] <= int(min_score) <= bucket["max"]:
                count += 1
        distribution.append({"range": bucket["label"], "count": count})
    return distribution


def build_yearly_score_trend(scores: List[Dict[str, object]]) -> Dict[str, object]:
    """
    统计近年整体录取最低分和平均分变化趋势。

    参数说明：
    - scores: 全部录取分数字典列表。

    返回值说明：
    - 返回年份列表、平均最低分列表、平均分列表组成的字典。

    关键逻辑说明：
    - 当前项目体量不大，直接按年份聚合平均值即可满足第三期趋势图需求。
    """

    year_map: Dict[int, Dict[str, List[int]]] = {}
    for row in scores:
        year = row.get("year")
        if year is None:
            continue
        if year not in year_map:
            year_map[year] = {"min_scores": [], "avg_scores": []}
        if row.get("min_score") is not None:
            year_map[year]["min_scores"].append(int(row["min_score"]))
        if row.get("avg_score") is not None:
            year_map[year]["avg_scores"].append(int(row["avg_score"]))

    years = sorted(year_map.keys())
    avg_min_scores = [
        round(sum(year_map[year]["min_scores"]) / len(year_map[year]["min_scores"]))
        if year_map[year]["min_scores"]
        else 0
        for year in years
    ]
    avg_avg_scores = [
        round(sum(year_map[year]["avg_scores"]) / len(year_map[year]["avg_scores"]))
        if year_map[year]["avg_scores"]
        else 0
        for year in years
    ]
    return {
        "years": years,
        "avg_min_scores": avg_min_scores,
        "avg_avg_scores": avg_avg_scores,
    }


def build_score_band_trends(scores: List[Dict[str, object]]) -> Dict[str, object]:
    """
    统计各分数段在不同年份的数量变化。

    参数说明：
    - scores: 全部录取分数字典列表。

    返回值说明：
    - 返回包含年份列表和各区间年度计数的字典。

    关键逻辑说明：
    - 统计页的“分数趋势图”需要查看不同分数段的年度变化，
      因此这里返回适合 Chart.js 多折线图的结构。
    """

    years = sorted({int(row["year"]) for row in scores if row.get("year") is not None})
    series = []
    for bucket in SCORE_RANGE_BUCKETS:
        counts = []
        for year in years:
            year_count = 0
            for row in scores:
                min_score = row.get("min_score")
                if row.get("year") != year or min_score is None:
                    continue
                if bucket["min"] <= int(min_score) <= bucket["max"]:
                    year_count += 1
            counts.append(year_count)
        series.append({"range": bucket["label"], "counts": counts})
    return {"years": years, "series": series}


def fetch_admission_trend_stats() -> Dict[str, object]:
    """
    汇总全部项目的录取趋势统计。

    参数说明：
    - 无。

    返回值说明：
    - 返回整体年度均值和项目趋势数量统计。

    关键逻辑说明：
    - 该接口既服务概率页底部总览，也可被外部单独调用进行趋势分析。
    """

    connection = get_connection()
    try:
        scores = [dict(row) for row in connection.execute("SELECT * FROM admission_scores ORDER BY year, id").fetchall()]
        yearly_trend = build_yearly_score_trend(scores)

        scores_by_program: Dict[int, List[Dict[str, object]]] = defaultdict(list)
        for row in scores:
            scores_by_program[int(row["program_id"])].append(row)

        trend_counter = Counter()
        for program_scores in scores_by_program.values():
            trend_counter[analyze_score_trend(group_scores_by_year(program_scores))] += 1

        return {
            "years": yearly_trend["years"],
            "overall_avg_min": yearly_trend["avg_min_scores"],
            "overall_avg_avg": yearly_trend["avg_avg_scores"],
            "rising_count": trend_counter.get("上升", 0),
            "falling_count": trend_counter.get("下降", 0),
            "stable_count": trend_counter.get("稳定", 0),
            "volatile_count": trend_counter.get("波动", 0),
        }
    finally:
        connection.close()


def fetch_stats_data() -> Dict[str, object]:
    """
    读取统计页所需的所有聚合数据。

    参数说明：
    - 无。

    返回值说明：
    - 返回统计页和首页概览共用的聚合数据字典。

    关键逻辑说明：
    - 当前数据量较小，直接一次性读入并在 Python 层聚合，代码更直观易维护。
    """

    connection = get_connection()
    try:
        programs = [dict(row) for row in connection.execute("SELECT * FROM programs ORDER BY id").fetchall()]
        majors = [dict(row) for row in connection.execute("SELECT * FROM majors ORDER BY id").fetchall()]
        scores = [dict(row) for row in connection.execute("SELECT * FROM admission_scores ORDER BY id").fetchall()]

        province_distribution = build_distribution([row.get("province") for row in programs])
        country_distribution = build_distribution([row.get("partner_country") for row in programs])
        tier_distribution = build_distribution([row.get("tier") for row in programs])
        category_distribution = build_distribution([row.get("category") for row in majors])
        tuition_distribution = build_tuition_distribution(programs)
        score_distribution = build_score_distribution(scores)
        yearly_trend = build_yearly_score_trend(scores)
        score_band_trends = build_score_band_trends(scores)

        current_student = fetch_current_student()
        probability_summary = {"high": 0, "medium": 0, "low": 0}
        if current_student and current_student.get("id") is not None:
            probability_data = fetch_program_probability_analysis(int(current_student["id"]))
            probability_summary = {
                "high": probability_data["summary"]["high"],
                "medium": probability_data["summary"]["medium"],
                "low": probability_data["summary"]["low"],
            }

        return {
            "overview": {
                "program_count": len(programs),
                "major_count": len(majors),
                "score_count": len(scores),
            },
            "province_distribution": province_distribution,
            "country_distribution": country_distribution,
            "tier_distribution": tier_distribution,
            "tuition_distribution": tuition_distribution,
            "category_distribution": category_distribution,
            "score_distribution": score_distribution,
            "yearly_trend": yearly_trend,
            "score_band_trends": score_band_trends,
            "probability_summary": probability_summary,
        }
    finally:
        connection.close()


def validate_student_payload(payload: Dict[str, object]) -> Tuple[Optional[Dict[str, object]], Optional[str]]:
    """
    校验并规范化考生新增或编辑请求数据。

    参数说明：
    - payload: 前端传入的原始 JSON 数据。

    返回值说明：
    - 返回二元组：
      1. 校验通过后的考生字典。
      2. 失败时的错误信息；成功时为 None。

    关键逻辑说明：
    - 考生信息会被首页、详情页、筛选页共同使用，必须在入口处统一清洗。
    """

    name = (payload.get("name") or "").strip()
    estimated_min = normalize_int(payload.get("estimated_min"))
    estimated_max = normalize_int(payload.get("estimated_max"))
    language = (payload.get("language") or "").strip()
    selected_subjects = sorted(parse_subject_set(payload.get("selected_subjects")))
    preferred_provinces = [item.strip() for item in (payload.get("preferred_provinces") or []) if item and item.strip()]
    max_tuition = normalize_int(payload.get("max_tuition"))

    if not name:
        return None, "考生姓名不能为空。"
    if estimated_min is None or estimated_max is None:
        return None, "请完整填写预估分数范围。"
    if estimated_min > estimated_max:
        return None, "预估最低分不能高于预估最高分。"
    if not selected_subjects:
        return None, "请至少选择一门选考科目。"
    if not language:
        return None, "外语语种不能为空。"

    return (
        {
            "name": name,
            "estimated_min": estimated_min,
            "estimated_max": estimated_max,
            "estimated_score": calculate_estimated_score(estimated_min, estimated_max),
            "selected_subjects": ",".join(selected_subjects),
            "language": language,
            "preferred_provinces": ",".join(preferred_provinces),
            "max_tuition": max_tuition,
        },
        None,
    )


@app.route("/")
def index() -> str:
    """
    首页路由。

    参数说明：
    - 无。

    返回值说明：
    - 返回首页 HTML。

    关键逻辑说明：
    - 具体数据通过前端 AJAX 拉取，模板只负责输出基础壳结构。
    """

    return render_template("index.html", page_title="筛选仪表板")


@app.route("/program/<int:program_id>")
def program_detail_page(program_id: int) -> str:
    """
    项目详情页路由。

    参数说明：
    - program_id: 项目主键 ID。

    返回值说明：
    - 返回项目详情页 HTML。

    关键逻辑说明：
    - 页面加载后由前端根据当前项目 ID 请求详情接口。
    """

    return render_template("program_detail.html", page_title="项目详情", program_id=program_id)


@app.route("/students")
def students_page() -> str:
    """
    考生管理页路由。

    参数说明：
    - 无。

    返回值说明：
    - 返回考生管理页 HTML。
    """

    return render_template("students.html", page_title="考生管理")


@app.route("/stats")
def stats_page() -> str:
    """
    数据统计页路由。

    参数说明：
    - 无。

    返回值说明：
    - 返回统计页 HTML。
    """

    return render_template("stats.html", page_title="数据统计")


@app.route("/probability")
def probability_page() -> str:
    """
    录取概率分析页路由。

    参数说明：
    - 无。

    返回值说明：
    - 返回概率分析页 HTML。

    关键逻辑说明：
    - 页面加载后由前端读取 URL 查询参数，并动态请求概率分析接口。
    """

    return render_template("probability.html", page_title="录取概率分析")


@app.route("/api/filter", methods=["POST"])
def api_filter():
    """
    筛选接口。

    参数说明：
    - 请求体 JSON：
      `estimated_min`、`estimated_max`、`subjects`、`provinces`、
      `max_tuition`、`match_types`。

    返回值说明：
    - 返回筛选结果列表与回显条件。

    关键逻辑说明：
    - 由首页筛选面板通过 AJAX 调用。
    """

    payload = request.get_json(silent=True) or {}
    results, normalized_filters = filter_programs_for_web(payload)
    grouped = defaultdict(list)
    for item in results:
        grouped[item["match_type"]].append(item)

    return jsonify(
        {
            "filters": normalized_filters,
            "results": results,
            "grouped_results": {match_type: grouped.get(match_type, []) for match_type in MATCH_TYPE_ORDER},
            "total_count": len(results),
        }
    )


@app.route("/api/export_volunteer", methods=["POST"])
def export_volunteer():
    """
    导出当前筛选结果为 Word 志愿表。

    参数说明：
    - 请求体 JSON 与 `/api/filter` 保持一致。

    返回值说明：
    - 返回生成好的 docx 文件。
    """

    payload = request.get_json(silent=True) or {}
    try:
        results, normalized_filters = filter_programs_for_web(payload)
        document_stream = build_volunteer_document(results, normalized_filters)
    except ImportError:
        return jsonify({"error": "当前环境缺少 python-docx，请先安装后再导出 Word。"}), 500

    filename = f"志愿筛选表_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
    return send_file(
        document_stream,
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        as_attachment=True,
        download_name=filename,
    )


@app.route("/api/program/<int:program_id>")
def api_program_detail(program_id: int):
    """
    项目详情接口。

    参数说明：
    - 路径参数 `program_id`: 项目主键 ID。
    - 查询参数 `student_id`: 可选，用于指定分析考生。

    返回值说明：
    - 项目存在时返回完整详情 JSON。
    - 不存在时返回 404 JSON。
    """

    student_id = normalize_int(request.args.get("student_id"))
    detail = fetch_program_detail(program_id, student_id=student_id)
    if detail is None:
        return jsonify({"error": "未找到指定项目。"}), 404
    return jsonify(detail)


@app.route("/api/stats")
def api_stats():
    """
    统计接口。

    参数说明：
    - 无。

    返回值说明：
    - 返回各维度统计结果。
    """

    return jsonify(fetch_stats_data())


@app.route("/api/probability", methods=["POST"])
def api_probability():
    """
    录取概率分析接口。

    参数说明：
    - 请求体 JSON：
      `student_id` 为必填；
      `program_ids` 为可选项目 ID 数组。

    返回值说明：
    - 成功时返回考生信息、项目概率分析列表和概率汇总。
    - 失败时返回错误信息及对应状态码。

    关键逻辑说明：
    - 本接口是第三期核心能力入口，统一复用后端概率分析引擎。
    """

    payload = request.get_json(silent=True) or {}
    student_id = normalize_int(payload.get("student_id"))
    if student_id is None:
        return jsonify({"error": "student_id 不能为空。"}), 400

    raw_program_ids = payload.get("program_ids") or []
    if not isinstance(raw_program_ids, list):
        return jsonify({"error": "program_ids 必须是数组。"}), 400

    program_ids = [normalize_int(item) for item in raw_program_ids]
    program_ids = [item for item in program_ids if item is not None]

    try:
        return jsonify(fetch_program_probability_analysis(student_id, program_ids=program_ids))
    except ValueError as error:
        return jsonify({"error": str(error)}), 400


@app.route("/api/admission_trends")
def api_admission_trends():
    """
    录取趋势统计接口。

    参数说明：
    - 无。

    返回值说明：
    - 返回整体录取线年度趋势和项目趋势分类数量。
    """

    return jsonify(fetch_admission_trend_stats())


@app.route("/api/students")
def api_students():
    """
    考生列表接口。

    参数说明：
    - 无。

    返回值说明：
    - 返回全部考生列表。
    """

    return jsonify({"students": fetch_all_students()})


@app.route("/api/student", methods=["POST"])
def api_create_student():
    """
    新增考生接口。

    参数说明：
    - 请求体 JSON：考生信息。

    返回值说明：
    - 成功时返回新考生 ID 与成功状态。
    - 失败时返回错误信息与 400 状态码。
    """

    payload = request.get_json(silent=True) or {}
    cleaned_data, error_message = validate_student_payload(payload)
    if error_message:
        return jsonify({"success": False, "error": error_message}), 400

    connection = get_connection()
    try:
        cursor = connection.execute(
            """
            INSERT INTO students (
                name,
                estimated_min,
                estimated_max,
                estimated_score,
                selected_subjects,
                language,
                preferred_provinces,
                max_tuition
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cleaned_data["name"],
                cleaned_data["estimated_min"],
                cleaned_data["estimated_max"],
                cleaned_data["estimated_score"],
                cleaned_data["selected_subjects"],
                cleaned_data["language"],
                cleaned_data["preferred_provinces"],
                cleaned_data["max_tuition"],
            ),
        )
        connection.commit()
        return jsonify({"success": True, "student_id": cursor.lastrowid})
    finally:
        connection.close()


@app.route("/api/student/<int:student_id>", methods=["PUT"])
def api_update_student(student_id: int):
    """
    编辑考生接口。

    参数说明：
    - 路径参数 `student_id`: 需要更新的考生主键 ID。
    - 请求体 JSON：更新后的考生信息。

    返回值说明：
    - 成功时返回 `success: true`。
    - 失败时返回错误信息和对应状态码。
    """

    payload = request.get_json(silent=True) or {}
    cleaned_data, error_message = validate_student_payload(payload)
    if error_message:
        return jsonify({"success": False, "error": error_message}), 400

    connection = get_connection()
    try:
        existing = connection.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
        if existing is None:
            return jsonify({"success": False, "error": "未找到指定考生。"}), 404

        connection.execute(
            """
            UPDATE students
            SET name = ?,
                estimated_min = ?,
                estimated_max = ?,
                estimated_score = ?,
                selected_subjects = ?,
                language = ?,
                preferred_provinces = ?,
                max_tuition = ?
            WHERE id = ?
            """,
            (
                cleaned_data["name"],
                cleaned_data["estimated_min"],
                cleaned_data["estimated_max"],
                cleaned_data["estimated_score"],
                cleaned_data["selected_subjects"],
                cleaned_data["language"],
                cleaned_data["preferred_provinces"],
                cleaned_data["max_tuition"],
                student_id,
            ),
        )
        connection.commit()
        return jsonify({"success": True})
    finally:
        connection.close()


@app.route("/api/provinces")
def api_provinces():
    """
    省份选项接口。

    参数说明：
    - 无。

    返回值说明：
    - 返回数据库中所有省份列表。
    """

    return jsonify({"provinces": fetch_provinces()})


@app.route("/api/subject_options")
def api_subject_options():
    """
    选考科目接口。

    参数说明：
    - 无。

    返回值说明：
    - 返回固定六门科目列表。
    """

    return jsonify(SUBJECT_OPTIONS)


def main() -> None:
    """
    Flask 应用启动入口。

    参数说明：
    - 无。

    返回值说明：
    - 无。

    关键逻辑说明：
    - 默认监听 `127.0.0.1:5000`，满足题目给定的运行方式要求。
    - `debug=True` 便于本地开发阶段快速刷新和定位问题。
    """

    app.run(host="127.0.0.1", port=5000, debug=True)


if __name__ == "__main__":
    main()
