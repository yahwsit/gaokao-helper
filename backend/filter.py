"""
核心筛选引擎。

本模块从目标数据库中读取考生信息、项目、专业、录取分数，
并按照题目给出的规则输出匹配结果。

设计要求：
1. 仅使用 Python 3 标准库。
2. 文件可单独运行。
3. 所有筛选逻辑明确封装在 ProgramFilter 类中，便于后续扩展。
"""

import os
import sys
from collections import defaultdict
from typing import Dict, List, Optional, Set


# 将项目根目录加入模块搜索路径，确保脚本可单独运行。
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(CURRENT_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from backend.database import get_connection


class ProgramFilter:
    """
    项目筛选引擎。

    类功能说明：
    - 读取考生信息。
    - 读取项目、专业、录取分数。
    - 完成选科匹配、分数匹配、结果排序。
    - 以终端可读格式打印结果。
    """

    # 分类优先级映射。
    # 数值越小，排序越靠前。
    CATEGORY_PRIORITY = {
        "稳妥": 0,
        "冲刺": 1,
        "保底": 2,
        "无分数": 3,
    }

    def __init__(self) -> None:
        """
        初始化筛选器。

        参数说明：
        - 无。

        返回值说明：
        - 无。

        关键逻辑说明：
        - 初始化数据库连接，供后续查询复用。
        """

        self.connection = get_connection()

    def load_student(self, student_id: Optional[int] = None) -> Optional[Dict[str, object]]:
        """
        读取考生信息。

        参数说明：
        - student_id: 可选，指定考生主键 ID。
          如果不传，则默认读取最新创建的一条考生记录。

        返回值说明：
        - 成功时返回字典形式的考生信息。
        - 若数据库中无考生记录，则返回 None。

        关键逻辑说明：
        - 第一阶段默认仅插入一名考生，因此按时间倒序读取即可满足任务要求。
        """

        if student_id is None:
            row = self.connection.execute(
                """
                SELECT *
                FROM students
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        else:
            row = self.connection.execute(
                "SELECT * FROM students WHERE id = ?",
                (student_id,),
            ).fetchone()

        return dict(row) if row else None

    def parse_subjects(self, subject_text: Optional[str]) -> Set[str]:
        """
        解析选科字符串为集合。

        参数说明：
        - subject_text: 逗号分隔的选科字符串，例如“物理,化学,生物”。

        返回值说明：
        - 返回去除空白后的科目集合。

        关键逻辑说明：
        - 使用集合便于后续进行交集判断。
        """

        if not subject_text:
            return set()
        return {
            item.strip()
            for item in subject_text.split(",")
            if item and item.strip()
        }

    def is_major_subject_matched(
        self,
        major_subject_requirements: Optional[str],
        student_subjects: Set[str],
    ) -> bool:
        """
        判断单个专业是否满足选科要求。

        参数说明：
        - major_subject_requirements: 专业选科要求字符串。
        - student_subjects: 考生选科集合。

        返回值说明：
        - 满足要求返回 True，否则返回 False。

        关键逻辑说明：
        - “不限”或空值直接视为匹配。
        - 否则只要求考生至少包含一门要求科目即可匹配。
        """

        if not major_subject_requirements:
            return True

        normalized_text = major_subject_requirements.strip()
        if not normalized_text or normalized_text == "不限":
            return True

        required_subjects = self.parse_subjects(normalized_text)
        return bool(required_subjects & student_subjects)

    def get_program_score_level(
        self,
        student_score: int,
        min_score: Optional[int],
        avg_score: Optional[int],
    ) -> Optional[str]:
        """
        根据分数规则判断项目匹配等级。

        参数说明：
        - student_score: 考生预估目标分。
        - min_score: 项目最低录取分。
        - avg_score: 项目平均录取分，可为空。

        返回值说明：
        - 返回“保底”“稳妥”“冲刺”之一。
        - 若低于最低分，则返回 None，表示不匹配。
        - 若该项目没有分数记录，则应由外层逻辑单独处理为“无分数”。

        关键逻辑说明：
        - 分类规则严格按照任务要求执行。
        """

        if min_score is None:
            return None

        comparison_avg = avg_score if avg_score is not None else min_score

        if student_score >= min_score + 20:
            return "保底"
        if student_score >= comparison_avg:
            return "稳妥"
        if student_score >= min_score:
            return "冲刺"
        return None

    def fetch_program_rows(self) -> List[Dict[str, object]]:
        """
        读取全部项目基础信息。

        参数说明：
        - 无。

        返回值说明：
        - 返回项目字典列表。

        关键逻辑说明：
        - programs 作为主表，后续将分别关联专业和分数进行综合筛选。
        """

        rows = self.connection.execute(
            """
            SELECT *
            FROM programs
            ORDER BY id
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def fetch_majors_by_program(self) -> Dict[int, List[Dict[str, object]]]:
        """
        按项目读取专业列表。

        参数说明：
        - 无。

        返回值说明：
        - 返回以 program_id 为键、专业字典列表为值的映射。

        关键逻辑说明：
        - 预先构建分组，避免逐项目重复查询数据库。
        """

        rows = self.connection.execute(
            """
            SELECT *
            FROM majors
            ORDER BY id
            """
        ).fetchall()

        grouped: Dict[int, List[Dict[str, object]]] = defaultdict(list)
        for row in rows:
            grouped[row["program_id"]].append(dict(row))
        return grouped

    def fetch_scores_by_program(self) -> Dict[int, List[Dict[str, object]]]:
        """
        按项目读取录取分数列表。

        参数说明：
        - 无。

        返回值说明：
        - 返回以 program_id 为键、分数字典列表为值的映射。

        关键逻辑说明：
        - 后续会从每个项目的多条分数记录中选择“最新年份且对考生最有参考价值”的记录。
        """

        rows = self.connection.execute(
            """
            SELECT *
            FROM admission_scores
            ORDER BY year DESC, id DESC
            """
        ).fetchall()

        grouped: Dict[int, List[Dict[str, object]]] = defaultdict(list)
        for row in rows:
            grouped[row["program_id"]].append(dict(row))
        return grouped

    def choose_best_score_record(
        self,
        score_rows: List[Dict[str, object]],
        student_score: int,
    ) -> Optional[Dict[str, object]]:
        """
        从项目的多条分数记录中选择一条用于展示和分级。

        参数说明：
        - score_rows: 某个项目对应的全部分数记录。
        - student_score: 考生预估目标分。

        返回值说明：
        - 返回最合适的一条分数字典。
        - 若没有任何记录，则返回 None。

        关键逻辑说明：
        - 优先使用最新年份数据。
        - 在最新年份内，优先选择“对当前考生仍匹配”的记录。
        - 若同年有多条匹配记录，则选择与考生分差最接近的一条，便于展示更有参考意义的数据。
        - 若最新年份没有任何匹配记录，也仍返回最新年份中最低分最低的一条，供外层判断不匹配。
        """

        if not score_rows:
            return None

        latest_year = max(
            row["year"] for row in score_rows if row.get("year") is not None
        )
        latest_rows = [row for row in score_rows if row.get("year") == latest_year]

        matched_rows = [
            row
            for row in latest_rows
            if row.get("min_score") is not None and student_score >= row["min_score"]
        ]

        candidate_rows = matched_rows or latest_rows
        return min(
            candidate_rows,
            key=lambda row: (
                abs(student_score - (row.get("avg_score") or row.get("min_score") or 0)),
                abs(student_score - (row.get("min_score") or 0)),
            ),
        )

    def build_match_detail(
        self,
        score_level: str,
        matched_major_count: int,
        total_major_count: int,
    ) -> str:
        """
        生成展示用匹配详情文本。

        参数说明：
        - score_level: 分数等级文本。
        - matched_major_count: 匹配专业数量。
        - total_major_count: 项目总专业数量。

        返回值说明：
        - 返回单行展示文本。

        关键逻辑说明：
        - 将选科命中数量融入输出，方便用户快速判断项目覆盖面。
        """

        return (
            f"{score_level}，选科匹配 {matched_major_count}/{total_major_count} 个专业"
        )

    def build_program_display_name(self, program: Dict[str, object]) -> str:
        """
        构造项目展示名称。

        参数说明：
        - program: 单个项目基础信息字典。

        返回值说明：
        - 若项目被标记为独立法人，则在名称后追加固定标记文本。
        - 否则返回原项目名称。

        关键逻辑说明：
        - 命令行筛选结果需要明确区分独立法人机构，因此统一由此函数生成展示名称。
        """

        base_name = str(program.get("name") or "未命名项目")
        if int(program.get("is_independent") or 0) == 1:
            return f"{base_name} ⭐ 独立法人"
        return base_name

    def filter_programs(self, student: Dict[str, object]) -> List[Dict[str, object]]:
        """
        执行完整项目筛选。

        参数说明：
        - student: 考生信息字典。

        返回值说明：
        - 返回筛选结果列表，每一项都是用于展示的项目结果字典。

        关键逻辑说明：
        - 先按专业选科要求筛掉完全不匹配的项目。
        - 再按分数记录判断“保底/稳妥/冲刺/无分数/不匹配”。
        - “不匹配”项目直接跳过，不进入展示结果。
        """

        student_subjects = self.parse_subjects(student.get("selected_subjects"))
        student_score = int(student["estimated_score"])

        programs = self.fetch_program_rows()
        majors_by_program = self.fetch_majors_by_program()
        scores_by_program = self.fetch_scores_by_program()

        results: List[Dict[str, object]] = []

        for program in programs:
            program_id = program["id"]
            all_majors = majors_by_program.get(program_id, [])

            matched_majors = [
                major
                for major in all_majors
                if self.is_major_subject_matched(
                    major.get("subject_requirements"),
                    student_subjects,
                )
            ]

            # 项目至少需要有一个专业满足选科要求才展示。
            if all_majors and not matched_majors:
                continue

            best_score = self.choose_best_score_record(
                scores_by_program.get(program_id, []),
                student_score,
            )

            if best_score is None:
                score_level = "无分数"
            else:
                score_level = self.get_program_score_level(
                    student_score,
                    best_score.get("min_score"),
                    best_score.get("avg_score"),
                )
                if score_level is None:
                    continue

            results.append(
                {
                    "program": program,
                    "matched_majors": matched_majors,
                    "all_majors": all_majors,
                    "score": best_score,
                    "score_level": score_level,
                    "match_detail": self.build_match_detail(
                        score_level,
                        len(matched_majors),
                        len(all_majors),
                    ),
                }
            )

        results.sort(
            key=lambda item: (
                self.CATEGORY_PRIORITY[item["score_level"]],
                -len(item["matched_majors"]),
                item["program"]["name"],
            )
        )
        return results

    def format_tuition(self, tuition: Optional[int]) -> str:
        """
        格式化学费展示文本。

        参数说明：
        - tuition: 学费数值，单位为元/年。

        返回值说明：
        - 返回带千分位的中文文本。

        关键逻辑说明：
        - 若学费为空，则输出“未知”，避免展示空白。
        """

        if tuition is None:
            return "未知"
        return f"{tuition:,}元/年"

    def group_results(self, results: List[Dict[str, object]]) -> Dict[str, List[Dict[str, object]]]:
        """
        按分数等级分组结果。

        参数说明：
        - results: 已筛选并排序的结果列表。

        返回值说明：
        - 返回以“稳妥/冲刺/保底/无分数”为键的分组字典。

        关键逻辑说明：
        - 先初始化所有分类，保证输出顺序稳定。
        """

        groups = {
            "稳妥": [],
            "冲刺": [],
            "保底": [],
            "无分数": [],
        }
        for item in results:
            groups[item["score_level"]].append(item)
        return groups

    def print_results(self, student: Dict[str, object], results: List[Dict[str, object]]) -> None:
        """
        按题目要求打印筛选结果。

        参数说明：
        - student: 考生信息字典。
        - results: 已筛选结果列表。

        返回值说明：
        - 无。

        关键逻辑说明：
        - 输出格式尽量贴近题目模板。
        - 同时兼顾缺失字段场景，避免打印异常。
        """

        groups = self.group_results(results)

        print("=" * 72)
        print("  高考报名辅助系统 - 筛选结果")
        print("=" * 72)
        print("")
        print("🎯 考生信息")
        print(
            f"   预估分数: {student['estimated_min']} - {student['estimated_max']} 分"
        )
        print(f"   选考科目: {student['selected_subjects']}")
        print("")
        print(f"📊 共找到 {len(results)} 个匹配项目")
        print("")

        section_icons = {
            "稳妥": "✅",
            "冲刺": "⚡",
            "保底": "🛡️",
            "无分数": "📎",
        }

        for score_level in ["稳妥", "冲刺", "保底", "无分数"]:
            items = groups[score_level]
            print(f"  {section_icons[score_level]} 【{score_level}】- {len(items)} 个项目")
            print("")

            for index, item in enumerate(items, start=1):
                program = item["program"]
                score = item["score"]
                matched_major_names = [major["name"] for major in item["matched_majors"]]

                print(f"  {index}. {self.build_program_display_name(program)}")
                print(
                    "     中方: "
                    f"{program.get('chinese_partner') or '未知'} | "
                    f"外方: {program.get('foreign_partner') or '未知'} "
                    f"({program.get('partner_country') or '未知'})"
                )
                if int(program.get("is_independent") or 0) == 1:
                    print(
                        "     标记: "
                        f"{program.get('independent_note') or '独立法人机构'}"
                    )
                print(
                    "     地点: "
                    f"{program.get('province') or '未知'}/{program.get('city') or '未知'} | "
                    f"层次: {program.get('tier') or '未知'}"
                )
                print(
                    "     学费: "
                    f"{self.format_tuition(program.get('tuition'))} | "
                    f"学位: {program.get('degree_type') or '未知'} | "
                    f"授课: {program.get('language') or '未知'}"
                )

                if score is None:
                    score_text = "暂无录取分数据"
                else:
                    average_text = (
                        f"平均{score['avg_score']}分"
                        if score.get("avg_score") is not None
                        else "平均分未知"
                    )
                    score_text = (
                        f"最低{score.get('min_score') or '未知'}分 / "
                        f"{average_text} | {item['match_detail']}"
                    )
                print(f"     录取分: {score_text}")

                print(
                    f"     匹配专业 ({len(matched_major_names)}个): "
                    f"{', '.join(matched_major_names) if matched_major_names else '暂无专业数据'}"
                )
                print("")

    def close(self) -> None:
        """
        关闭数据库连接。

        参数说明：
        - 无。

        返回值说明：
        - 无。

        关键逻辑说明：
        - 释放数据库连接资源，避免脚本结束前仍持有文件句柄。
        """

        self.connection.close()


def main() -> None:
    """
    脚本入口函数。

    参数说明：
    - 无。

    返回值说明：
    - 无。

    关键逻辑说明：
    - 默认读取最新考生记录并执行筛选。
    - 若数据库中没有考生数据，则提示先运行迁移脚本。
    """

    program_filter = ProgramFilter()
    try:
        student = program_filter.load_student()
        if not student:
            print("未找到考生信息，请先运行 scripts/migrate_all.py。")
            return

        results = program_filter.filter_programs(student)
        program_filter.print_results(student, results)
    finally:
        program_filter.close()


if __name__ == "__main__":
    main()
