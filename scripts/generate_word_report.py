"""
生成 2025 年北京高考中外合办项目 Word 推荐报告。

本脚本负责从 data/gaokao.db 读取项目、专业和录取分数数据，
并使用 python-docx 生成可直接打印分享的 Word 文档。
"""

import argparse
import copy
import os
import sys
from typing import Iterable, List, Optional, Sequence

try:
    import yaml
except ImportError:  # pragma: no cover - depends on local environment
    yaml = None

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
DEFAULT_CONFIG_PATH = os.path.join(BASE_DIR, "config", "report_config.yaml")

DEFAULT_REPORT_CONFIG = {
    "report": {
        "title": "2025年北京高考中外合办项目志愿推荐报告（第十一期数据版）",
        "description": "基于物化生组合考生550-600分",
    },
    "student": {
        "subjects": ["物理", "化学", "生物"],
        "score_range": "550-600分",
        "language": "英语",
        "province": "北京",
    },
    "filter": {
        "min_score": 500,
        "max_score": 600,
        "excluded_provinces": [
            "河南",
            "河南省",
            "安徽",
            "安徽省",
            "黑龙江",
            "黑龙江省",
            "吉林",
            "吉林省",
            "辽宁",
            "辽宁省",
            "山西",
            "山西省",
            "河北",
            "河北省",
            "广西",
            "广西省",
            "广西壮族自治区",
        ],
        "excluded_school_keywords": [
            "河南",
            "中原工学院",
            "安徽",
            "合肥工业大学",
            "哈尔滨",
            "东北",
            "吉林",
            "长春",
            "大连",
            "辽宁",
            "沈阳",
            "锦州",
            "山西",
            "河北",
            "广西",
            "传媒",
            "艺术",
            "音乐学院",
            "美术学院",
        ],
    },
}

# 本期固定考生画像，用于报告说明和选科匹配。
STUDENT_SUBJECT_LIST = ["物理", "化学", "生物"]
STUDENT_SUBJECTS = {"物理", "化学", "生物"}
STUDENT_SCORE_RANGE = "550-600分"
STUDENT_LANGUAGE = "英语"
STUDENT_PROVINCE = "北京"

# 本期明确排除的办学所在地。
EXCLUDED_PROVINCES = {
    "河南",
    "河南省",
    "安徽",
    "安徽省",
    "黑龙江",
    "黑龙江省",
    "吉林",
    "吉林省",
    "辽宁",
    "辽宁省",
    "山西",
    "山西省",
    "河北",
    "河北省",
    "广西",
    "广西省",
    "广西壮族自治区",
}

# 本期明确排除的院校名称关键词。部分数据库记录的 province 字段是投档省份口径，
# 因此地区排除也需要同时看项目名称和中方院校名称。
EXCLUDED_SCHOOL_KEYWORDS = (
    "河南",
    "中原工学院",
    "安徽",
    "合肥工业大学",
    "哈尔滨",
    "东北",
    "吉林",
    "长春",
    "大连",
    "辽宁",
    "沈阳",
    "锦州",
    "山西",
    "河北",
    "广西",
    "传媒",
    "艺术",
    "音乐学院",
    "美术学院",
)
_EXCLUDED_MAJOR_KEYWORDS = ()
REPORT_TITLE = DEFAULT_REPORT_CONFIG["report"]["title"]
REPORT_DESCRIPTION = DEFAULT_REPORT_CONFIG["report"]["description"]
FILTER_MIN_SCORE = DEFAULT_REPORT_CONFIG["filter"]["min_score"]
FILTER_MAX_SCORE = DEFAULT_REPORT_CONFIG["filter"]["max_score"]

# 报告各表格的统一字段顺序。
STANDARD_HEADERS = [
    "项目名称",
    "中方院校",
    "外方院校",
    "层次",
    "独立法人",
    "分数",
    "学费",
    "可报专业",
    "选科要求",
]

# 重点关注表格使用同一套 9 列表头，往年分数对应年份合并显示在“分数”列。
HISTORICAL_HEADERS = [
    "项目名称",
    "中方院校",
    "外方院校",
    "层次",
    "独立法人",
    "分数",
    "学费",
    "可报专业",
    "选科要求",
]


def parse_csv_values(value: Optional[str]) -> Optional[List[str]]:
    """
    将 CLI 中的逗号分隔参数转换为列表。
    """

    if value is None:
        return None
    return [item.strip() for item in value.split(",") if item and item.strip()]


def merge_config(base: dict, override: dict) -> dict:
    """
    递归合并配置字典，后者覆盖前者。
    """

    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge_config(merged[key], value)
        elif value is not None:
            merged[key] = value
    return merged


def load_yaml_config(config_path: str) -> dict:
    """
    从 YAML 文件读取配置；文件不存在时只警告，不中断报告生成。
    """

    if not os.path.exists(config_path):
        print(f"警告：配置文件不存在，使用默认配置：{config_path}")
        return {}
    if yaml is None:
        print("警告：未安装 PyYAML，无法读取 YAML 配置文件，使用默认配置。")
        return {}

    with open(config_path, "r", encoding="utf-8") as file:
        loaded = yaml.safe_load(file) or {}
    if not isinstance(loaded, dict):
        print(f"警告：配置文件内容不是 YAML 字典，使用默认配置：{config_path}")
        return {}
    return loaded


def expand_province_names(provinces: Sequence[str]) -> List[str]:
    """
    补齐省、自治区常见全称，保证“河北”也会排除“河北省”。
    """

    autonomous_regions = {
        "广西": "广西壮族自治区",
        "内蒙古": "内蒙古自治区",
        "宁夏": "宁夏回族自治区",
        "新疆": "新疆维吾尔自治区",
        "西藏": "西藏自治区",
    }
    direct_admin_cities = {"北京", "天津", "上海", "重庆"}

    expanded = set()
    for province in provinces:
        if not province:
            continue
        name = str(province).strip()
        if not name:
            continue
        expanded.add(name)

        short_name = name
        for suffix in ("维吾尔自治区", "壮族自治区", "回族自治区", "自治区", "省", "市"):
            if short_name.endswith(suffix):
                short_name = short_name[: -len(suffix)]
                break

        if short_name:
            expanded.add(short_name)
            if short_name in autonomous_regions:
                expanded.add(autonomous_regions[short_name])
            elif short_name in direct_admin_cities:
                expanded.add(f"{short_name}市")
            else:
                expanded.add(f"{short_name}省")

    return sorted(expanded)


def normalize_config(config: dict) -> dict:
    """
    规范化配置类型，便于后续统一使用。
    """

    normalized = merge_config(DEFAULT_REPORT_CONFIG, config)
    student = normalized["student"]
    filters = normalized["filter"]

    student["subjects"] = [str(item).strip() for item in student.get("subjects", []) if str(item).strip()]
    filters["excluded_provinces"] = expand_province_names(filters.get("excluded_provinces", []))
    filters["excluded_school_keywords"] = [
        str(item).strip()
        for item in filters.get("excluded_school_keywords", [])
        if str(item).strip()
    ]

    for key in ("min_score", "max_score"):
        value = filters.get(key)
        filters[key] = int(value) if value is not None else None

    return normalized


def build_arg_parser() -> argparse.ArgumentParser:
    """
    创建报告生成脚本的命令行参数解析器。
    """

    parser = argparse.ArgumentParser(description="生成北京高考中外合办项目 Word 推荐报告")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH, help="YAML 配置文件路径")
    parser.add_argument("--output", help="输出 Word 文件路径")
    parser.add_argument("--title", help="报告标题")
    parser.add_argument("--description", help="报告说明")
    parser.add_argument("--student-subjects", help="考生选科，逗号分隔，例如：物理,化学")
    parser.add_argument("--student-score-range", help="考生分数段说明，例如：550-600分")
    parser.add_argument("--student-language", help="考生外语语种")
    parser.add_argument("--student-province", help="考生省份")
    parser.add_argument("--min-score", type=int, help="最低分下限")
    parser.add_argument("--max-score", type=int, help="最低分上限")
    parser.add_argument("--exclude-provinces", help="排除省份，逗号分隔")
    parser.add_argument("--exclude-school-keywords", help="排除院校关键词，逗号分隔")
    parser.add_argument("--include-school-keywords", help="从排除关键词中移除指定关键词，逗号分隔")
    parser.add_argument("--print-config", action="store_true", help="打印当前生效配置摘要")
    return parser


def apply_cli_overrides(config: dict, args: argparse.Namespace) -> dict:
    """
    将 CLI 参数覆盖到配置中。
    """

    overrides = {"report": {}, "student": {}, "filter": {}}
    if args.title is not None:
        overrides["report"]["title"] = args.title
    if args.description is not None:
        overrides["report"]["description"] = args.description
    if args.student_subjects is not None:
        overrides["student"]["subjects"] = parse_csv_values(args.student_subjects)
    if args.student_score_range is not None:
        overrides["student"]["score_range"] = args.student_score_range
    if args.student_language is not None:
        overrides["student"]["language"] = args.student_language
    if args.student_province is not None:
        overrides["student"]["province"] = args.student_province
    if args.min_score is not None:
        overrides["filter"]["min_score"] = args.min_score
    if args.max_score is not None:
        overrides["filter"]["max_score"] = args.max_score
    if args.exclude_provinces is not None:
        overrides["filter"]["excluded_provinces"] = parse_csv_values(args.exclude_provinces)
    if args.exclude_school_keywords is not None:
        overrides["filter"]["excluded_school_keywords"] = parse_csv_values(args.exclude_school_keywords)

    merged = merge_config(config, overrides)
    if args.include_school_keywords is not None:
        included_keywords = set(parse_csv_values(args.include_school_keywords) or [])
        merged["filter"]["excluded_school_keywords"] = [
            keyword
            for keyword in merged["filter"].get("excluded_school_keywords", [])
            if keyword not in included_keywords
        ]
    return merged


def set_runtime_config(config: dict, output_path: Optional[str] = None) -> None:
    """
    将生效配置写回脚本原有全局变量，保持现有函数读取方式兼容。
    """

    global REPORT_PATH
    global REPORT_TITLE
    global REPORT_DESCRIPTION
    global STUDENT_SUBJECT_LIST
    global STUDENT_SUBJECTS
    global STUDENT_SCORE_RANGE
    global STUDENT_LANGUAGE
    global STUDENT_PROVINCE
    global EXCLUDED_PROVINCES
    global EXCLUDED_SCHOOL_KEYWORDS
    global FILTER_MIN_SCORE
    global FILTER_MAX_SCORE

    report = config["report"]
    student = config["student"]
    filters = config["filter"]

    if output_path:
        REPORT_PATH = output_path if os.path.isabs(output_path) else os.path.join(BASE_DIR, output_path)
    global _EXCLUDED_MAJOR_KEYWORDS
    REPORT_TITLE = report["title"]
    REPORT_DESCRIPTION = report["description"]
    STUDENT_SUBJECT_LIST = student["subjects"]
    STUDENT_SUBJECTS = set(STUDENT_SUBJECT_LIST)
    STUDENT_SCORE_RANGE = student["score_range"]
    STUDENT_LANGUAGE = student["language"]
    STUDENT_PROVINCE = student["province"]
    EXCLUDED_PROVINCES = set(filters["excluded_provinces"])
    _EXCLUDED_MAJOR_KEYWORDS = tuple(filters.get("excluded_major_keywords", []))
    EXCLUDED_SCHOOL_KEYWORDS = tuple(filters.get("excluded_school_keywords", []))
    FILTER_MIN_SCORE = filters["min_score"]
    FILTER_MAX_SCORE = filters["max_score"]


def print_config_summary(config: dict) -> None:
    """
    打印当前生效配置摘要，方便核对 CLI 覆盖结果。
    """

    print("当前生效配置：")
    print(f"- 报告标题：{config['report']['title']}")
    print(f"- 报告说明：{config['report']['description']}")
    print(f"- 考生画像：{config['student']['province']} / {config['student']['score_range']} / "
          f"{'、'.join(config['student']['subjects'])} / {config['student']['language']}")
    print(f"- 分数范围：{config['filter']['min_score']}-{config['filter']['max_score']}")
    print(f"- 排除省份：{', '.join(config['filter']['excluded_provinces'])}")
    print(f"- 排除院校关键词：{', '.join(config['filter']['excluded_school_keywords'])}")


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


def set_cell_text(cell, text: object, bold: bool = False, font_size: int = 8) -> None:
    """
    写入单元格文本并统一设置中文字体。

    参数说明：
    - cell: python-docx 的单元格对象。
    - text: 要写入的文本或数值，None 会被转换为空字符串。
    - bold: 是否加粗显示。
    - font_size: 字号，9 列推荐表默认使用 7pt 提高横向容纳能力。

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
            run.font.size = Pt(font_size)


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
    - 独立法人优先显示"独立法人"。
    - 985、211 保持原样。
    - 双一流单独显示"双一流"。
    - 其他空值或未知值统一显示"普通本科"。
    """

    if is_independent:
        return "独立法人"
    if tier in {"985", "211", "双一流"}:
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
    - 多个科目要求只要命中考生选科中的一项即视为匹配，例如“物理,数学”可被物化生覆盖。
    - 数据中若只出现“历史”“政治”“工作经验”等不属于考生选科的要求，则不视为匹配。
    """

    subjects = parse_subject_requirements(requirement_text)
    if not subjects or subjects == ["不限"]:
        return True
    if "不限" in subjects:
        return True
    return bool(set(subjects) & STUDENT_SUBJECTS)


def _is_major_excluded(major_name: str, excluded_keywords: tuple = ()) -> bool:
    """
    判断专业名称是否包含排除关键词。
    """
    if not major_name or not excluded_keywords:
        return False
    for keyword in excluded_keywords:
        if keyword in major_name:
            return True
    return False


def register_subject_match_function(connection) -> None:
    """
    将现有 Python 选科匹配逻辑注册到 SQLite，供专业聚合查询复用。
    """

    connection.create_function(
        "subject_requirement_matched",
        1,
        lambda requirement_text: 1 if is_subject_requirement_matched(requirement_text) else 0,
    )


def fetch_matching_program_ids(connection) -> set:
    """
    读取选科匹配物化生且专业名称不含排除关键词的项目 ID。

    参数说明：
    - connection: SQLite 数据库连接。

    返回值说明：
    - 返回符合选科要求且专业未被排除的 program_id 集合。

    关键逻辑说明：
    - 如果项目没有专业记录，说明数据库暂缺专业选科明细，本报告保守纳入。
    - 如果项目存在专业记录，则只要有一个专业同时满足选科匹配且名称不含排除关键词，就认为该项目可推荐。
    """

    rows = connection.execute(
        """
        SELECT p.id AS program_id, m.subject_requirements, m.name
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
            program_requirements[program_id].append({
                "requirements": row["subject_requirements"],
                "name": row["name"] or "",
            })

    matching_ids = set()
    for program_id, majors in program_requirements.items():
        if not majors:
            matching_ids.add(program_id)
            continue
        for major in majors:
            if not is_subject_requirement_matched(major["requirements"]):
                continue
            if _is_major_excluded(major["name"], _EXCLUDED_MAJOR_KEYWORDS):
                continue
            matching_ids.add(program_id)
            break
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


def build_exclusion_sql(alias: str = "p") -> str:
    """
    生成本期地区和传媒艺术类院校排除条件，以及专业关键词排除条件。

    参数说明：
    - alias: programs 表在 SQL 中使用的别名。

    返回值说明：
    - 返回可直接拼入 WHERE 子句的 SQL 片段。
    """

    exclusion_conditions = []

    def sql_quote(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    if EXCLUDED_PROVINCES:
        province_placeholders = ", ".join(sql_quote(province) for province in sorted(EXCLUDED_PROVINCES))
        exclusion_conditions.append(f"AND (COALESCE({alias}.province, '') NOT IN ({province_placeholders}))")

    school_fields = [f"{alias}.name", f"{alias}.chinese_partner"]
    keyword_conditions = []
    for field in school_fields:
        for keyword in EXCLUDED_SCHOOL_KEYWORDS:
            escaped_keyword = keyword.replace("'", "''")
            keyword_conditions.append(f"COALESCE({field}, '') LIKE '%{escaped_keyword}%'")
    if keyword_conditions:
        exclusion_conditions.append(f"AND NOT ({' OR '.join(keyword_conditions)})")

    if _EXCLUDED_MAJOR_KEYWORDS:
        major_clauses = []
        for keyword in _EXCLUDED_MAJOR_KEYWORDS:
            escaped_keyword = keyword.replace("'", "''")
            major_clauses.append(f"m.name LIKE '%{escaped_keyword}%'")
        exclusion_conditions.append(
            f"AND NOT EXISTS ("
            f"SELECT 1 FROM majors m WHERE m.program_id = {alias}.id "
            f"AND ({' OR '.join(major_clauses)})"
            f")"
        )

    return "\n                ".join(exclusion_conditions)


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

    score_conditions = ["report_score IS NOT NULL"]
    parameters: List[int] = []

    if min_score is not None:
        score_conditions.append("report_score >= ?")
        parameters.append(min_score)
    if max_score is not None:
        score_conditions.append("report_score <= ?")
        parameters.append(max_score)

    rows = connection.execute(
        f"""
        WITH score_summary AS (
            SELECT
                program_id,
                MIN(min_score) AS report_score
            FROM admission_scores
            WHERE year = 2025
                AND province = '北京'
                AND min_score IS NOT NULL
            GROUP BY program_id
        ),
        matched_major_summary AS (
            SELECT
                m.program_id,
                GROUP_CONCAT(m.name, '、') AS matched_majors,
                GROUP_CONCAT(
                    COALESCE(NULLIF(TRIM(m.subject_requirements), ''), '不限'),
                    '、'
                ) AS requirements
            FROM majors m
            WHERE subject_requirement_matched(m.subject_requirements) = 1
            GROUP BY m.program_id
        )
        SELECT
            p.id,
            p.name,
            p.chinese_partner,
            p.foreign_partner,
            p.partner_country,
            p.is_independent,
            p.tuition,
            p.tier,
            ss.report_score AS report_score,
            COALESCE(mms.matched_majors, '') AS matched_majors,
            COALESCE(mms.requirements, '') AS requirements
        FROM programs p
        JOIN score_summary ss ON ss.program_id = p.id
        LEFT JOIN matched_major_summary mms ON mms.program_id = p.id
        WHERE
            {' AND '.join(score_conditions)}
            AND (p.program_type IS NULL OR p.program_type = '计划内本科' OR p.program_type NOT IN ('硕士'))
            {build_exclusion_sql('p')}
        ORDER BY report_score ASC, p.is_independent DESC, p.name ASC
        """,
        parameters,
    ).fetchall()
    return rows


def fetch_historical_attention_rows(connection, min_score: Optional[int], max_score: Optional[int]) -> List[object]:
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

    score_conditions = []
    parameters: List[int] = []
    if min_score is not None:
        score_conditions.append("s.min_score >= ?")
        parameters.append(min_score)
    if max_score is not None:
        score_conditions.append("s.min_score <= ?")
        parameters.append(max_score)

    rows = connection.execute(
        f"""
        WITH matched_major_summary AS (
            SELECT
                m.program_id,
                GROUP_CONCAT(m.name, '、') AS matched_majors,
                GROUP_CONCAT(
                    COALESCE(NULLIF(TRIM(m.subject_requirements), ''), '不限'),
                    '、'
                ) AS requirements
            FROM majors m
            WHERE subject_requirement_matched(m.subject_requirements) = 1
            GROUP BY m.program_id
        ),
        ranked_scores AS (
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
                COALESCE(mms.matched_majors, '') AS matched_majors,
                COALESCE(mms.requirements, '') AS requirements,
                ROW_NUMBER() OVER (
                    PARTITION BY p.id
                    ORDER BY s.year DESC, s.min_score ASC
                ) AS row_number
            FROM programs p
            JOIN admission_scores s ON s.program_id = p.id
            LEFT JOIN matched_major_summary mms ON mms.program_id = p.id
            WHERE
                s.province = '北京'
                AND s.year < 2025
                AND s.min_score IS NOT NULL
                {"AND " + " AND ".join(score_conditions) if score_conditions else ""}
                AND (p.program_type IS NULL OR p.program_type = '计划内本科' OR p.program_type NOT IN ('硕士'))
                {build_exclusion_sql('p')}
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
        ,
        parameters,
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
        normalize_level(row["tier"], row["is_independent"]),
        normalize_independent_mark(row["is_independent"]),
        str(row["report_score"]),
        format_tuition(row["tuition"]),
        row["matched_majors"],
        row["requirements"],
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
        normalize_level(row["tier"], row["is_independent"]),
        normalize_independent_mark(row["is_independent"]),
        f"{row['report_score']}（{row['score_year']}）",
        format_tuition(row["tuition"]),
        row["matched_majors"],
        row["requirements"],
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

    title = document.add_heading(REPORT_TITLE, level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in title.runs:
        run.font.name = "Microsoft YaHei"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        run.font.size = Pt(18)
        run.bold = True

    summary = document.add_paragraph()
    summary.alignment = WD_ALIGN_PARAGRAPH.CENTER
    summary.add_run(
        f"{REPORT_DESCRIPTION}。考生画像：预估分数 {STUDENT_SCORE_RANGE}；"
        f"选考科目 {'、'.join(STUDENT_SUBJECT_LIST)}；"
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
    font_size = 7 if len(headers) >= 9 else 8

    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        set_cell_text(cell, header, bold=True, font_size=font_size)
        set_cell_shading(cell, "D9EAF7")

    if rows:
        for row_index, row_data in enumerate(rows, start=1):
            for column_index, value in enumerate(row_data):
                set_cell_text(table.rows[row_index].cells[column_index], value, font_size=font_size)
    else:
        set_cell_text(table.rows[1].cells[0], "暂无匹配项目", font_size=font_size)
        for column_index in range(1, len(headers)):
            set_cell_text(table.rows[1].cells[column_index], "", font_size=font_size)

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

    safe_min = FILTER_MIN_SCORE
    safe_max = min(FILTER_MAX_SCORE, 569) if FILTER_MAX_SCORE is not None else 569
    sprint_min = max(FILTER_MIN_SCORE, 570) if FILTER_MIN_SCORE is not None else 570
    sprint_max = FILTER_MAX_SCORE
    score_range_text = (
        f"{FILTER_MIN_SCORE if FILTER_MIN_SCORE is not None else '不限'}-"
        f"{FILTER_MAX_SCORE if FILTER_MAX_SCORE is not None else '不限'}"
    )

    appendix_items = [
        "筛选范围：数据库 programs 表中的非硕士项目，包含 program_type 为“计划内本科”、空值以及其他非“硕士”口径的本科项目。",
        "地区与年份：稳妥、冲刺推荐使用 admission_scores 表中 year=2025 且 province='北京' 的项目最低录取分。",
        f"分数分组：稳妥推荐为 2025 年北京录取最低分 {safe_min if safe_min is not None else '不限'}-{safe_max} 分；冲刺推荐为 {sprint_min}-{sprint_max if sprint_max is not None else '不限'} 分；重点关注为暂无 2025 年北京分数但往年存在 {score_range_text} 分记录。",
        f"排除口径：剔除 2025 年北京最低分不在 {score_range_text} 分范围内的项目；剔除配置中的办学所在地和院校名称关键词命中的项目。",
        f"选科口径：考生选科为{'、'.join(STUDENT_SUBJECT_LIST)}；项目下至少一个专业要求为空、不限，或其要求科目可被考生选科完全覆盖，即视为匹配。",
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
        register_subject_match_function(connection)
        matching_program_ids = fetch_matching_program_ids(connection)

        safe_min_score = FILTER_MIN_SCORE
        safe_max_score = min(FILTER_MAX_SCORE, 569) if FILTER_MAX_SCORE is not None else 569
        sprint_min_score = max(FILTER_MIN_SCORE, 570) if FILTER_MIN_SCORE is not None else 570
        sprint_max_score = FILTER_MAX_SCORE

        safe_rows = filter_rows_by_subject(
            fetch_2025_rows(connection, min_score=safe_min_score, max_score=safe_max_score),
            matching_program_ids,
        )
        sprint_rows = filter_rows_by_subject(
            fetch_2025_rows(connection, min_score=sprint_min_score, max_score=sprint_max_score),
            matching_program_ids,
        )
        historical_rows = filter_rows_by_subject(
            fetch_historical_attention_rows(connection, min_score=FILTER_MIN_SCORE, max_score=FILTER_MAX_SCORE),
            matching_program_ids,
        )
    finally:
        connection.close()

    document = Document()
    configure_document(document)
    add_title(document)

    add_section_heading(
        document,
        f"一、稳妥推荐（录取分 < 570分且 ≥ {safe_min_score if safe_min_score is not None else '不限'}分）",
        f"以下项目 2025 年北京录取最低分为 {safe_min_score if safe_min_score is not None else '不限'}-{safe_max_score} 分，已按配置剔除指定地区和院校关键词，且项目选科要求与考生选科匹配。",
    )
    add_table(document, STANDARD_HEADERS, [build_standard_row(row) for row in safe_rows])

    add_section_heading(
        document,
        f"二、冲刺推荐（录取分 {sprint_min_score}-{sprint_max_score if sprint_max_score is not None else '不限'}分）",
        f"以下项目 2025 年北京录取最低分位于 {sprint_min_score}-{sprint_max_score if sprint_max_score is not None else '不限'} 分区间，适合作为分数上沿和志愿梯度中的冲刺选择。",
    )
    add_table(document, STANDARD_HEADERS, [build_standard_row(row) for row in sprint_rows])

    add_section_heading(
        document,
        f"三、重点关注推荐（暂无2025分数但有往年数据，且{FILTER_MIN_SCORE if FILTER_MIN_SCORE is not None else '不限'}-{FILTER_MAX_SCORE if FILTER_MAX_SCORE is not None else '不限'}分范围）",
        f"以下项目暂无 2025 年北京最低分记录，但往年北京最低分落在 {FILTER_MIN_SCORE if FILTER_MIN_SCORE is not None else '不限'}-{FILTER_MAX_SCORE if FILTER_MAX_SCORE is not None else '不限'} 分区间，建议后续继续跟踪招生简章和投档线更新。",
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
    - 支持通过 YAML 配置和 CLI 参数调整报告筛选规则。

    返回值说明：
    - 无。
    """

    parser = build_arg_parser()
    args = parser.parse_args()
    yaml_config = load_yaml_config(args.config)
    effective_config = normalize_config(apply_cli_overrides(merge_config(DEFAULT_REPORT_CONFIG, yaml_config), args))
    set_runtime_config(effective_config, output_path=args.output)
    if args.print_config:
        print_config_summary(effective_config)
    generate_report()


if __name__ == "__main__":
    main()
