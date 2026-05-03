#!/usr/bin/env python3
"""第十二期：补全新增中外合办项目招生信息。"""

from __future__ import annotations

import sqlite3
from pathlib import Path


DB_PATH = Path(__file__).resolve().parents[1] / "data" / "gaokao.db"


# tuition 口径：国内学习阶段学费，单位为元/年；无法确认人民币年学费时保留 None。
# website 口径：学校本科招生官网或该合作办学机构/学院招生信息页。
PROGRAM_DETAILS = {
    42: {"tuition": None, "language": "中英及合作方语言", "degree_type": "双学位", "website": "https://zhaosheng.sanyau.edu.cn/", "duration": 4},
    43: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaoban.usst.edu.cn/", "duration": 4},
    44: {"tuition": 50000, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.neuq.edu.cn/", "duration": 4},
    45: {"tuition": 37000, "language": "中英双语", "degree_type": "双学位", "website": "https://zsb.nenu.edu.cn/", "duration": 4},
    46: {"tuition": 60000, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.nefu.edu.cn/", "duration": 4},
    47: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.neepu.edu.cn/", "duration": 4},
    48: {"tuition": 69000, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.csu.edu.cn/", "duration": 4},
    49: {"tuition": None, "language": "中英及合作方语言", "degree_type": "双学位", "website": "https://bkzs.zuel.edu.cn/", "duration": 4},
    50: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsc.zut.edu.cn/", "duration": 4},
    51: {"tuition": 69000, "language": "中法英三语", "degree_type": "中法多重学位", "website": "https://sc.ruc.edu.cn/", "duration": 4},
    52: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.cuc.edu.cn/", "duration": 4},
    53: {"tuition": 88000, "language": "英语", "degree_type": "双学位", "website": "https://zhaosheng.cau.edu.cn/", "duration": 4},
    54: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://bkzsc.cmu.edu.cn/", "duration": 4},
    55: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.cug.edu.cn/", "duration": 4},
    56: {"tuition": 52000, "language": "中英双语", "degree_type": "双学位", "website": "https://bkzs.ouc.edu.cn/", "duration": 4},
    57: {"tuition": 26400, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.cumt.edu.cn/", "duration": 4},
    58: {"tuition": 26400, "language": "中英双语", "degree_type": "双学位", "website": "https://zb.cpu.edu.cn/", "duration": 4},
    59: {"tuition": 70000, "language": "中英双语", "degree_type": "双学位", "website": "https://zb.muc.edu.cn/", "duration": 4},
    60: {"tuition": None, "language": "中法双语", "degree_type": "双学位", "website": "https://www.cafa.edu.cn/st/2023/80131050.htm", "duration": 4},
    61: {"tuition": 100000, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.cufe.edu.cn/", "duration": 4},
    62: {"tuition": 80000, "language": "英语", "degree_type": "双学位", "website": "https://zsw.bjtu.edu.cn/", "duration": 4},
    63: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.bsu.edu.cn/", "duration": 4},
    64: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.bistu.edu.cn/", "duration": 4},
    65: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsb.bua.edu.cn/", "duration": 4},
    66: {"tuition": 80000, "language": "中英双语", "degree_type": "双学位", "website": "https://joinus.bfsu.edu.cn/", "duration": 4},
    67: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsb.btbu.edu.cn/", "duration": 4},
    68: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.bwu.edu.cn/", "duration": 4},
    69: {"tuition": None, "language": "中俄/中意双语", "degree_type": "双学位", "website": "https://zsxx.buu.edu.cn/", "duration": 4},
    70: {"tuition": None, "language": "中法双语", "degree_type": "双学位", "website": "https://zsb.blcu.edu.cn/", "duration": 4},
    71: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.nciae.edu.cn/", "duration": 4},
    72: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://bkzs.ncut.edu.cn/", "duration": 4},
    73: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.nuist.edu.cn/", "duration": 4},
    74: {"tuition": None, "language": "中法英三语", "degree_type": "双学位", "website": "https://zs.nau.edu.cn/", "duration": 4},
    75: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.nuaa.edu.cn/", "duration": 4},
    76: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zjc.ncu.edu.cn/", "duration": 5},
    77: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.ntu.edu.cn/", "duration": 5},
    78: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://bkzs.hfut.edu.cn/", "duration": 4},
    79: {"tuition": None, "language": "中德双语", "degree_type": "双学位", "website": "https://bkzs.tongji.edu.cn/", "duration": 4},
    80: {"tuition": 55000, "language": "中英/中俄双语", "degree_type": "双学位", "website": "https://zsb.hit.edu.cn/", "duration": 4},
    81: {"tuition": 70000, "language": "中英双语", "degree_type": "双学位", "website": "https://zsb.hrbeu.edu.cn/", "duration": 4},
    82: {"tuition": 80000, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.scu.edu.cn/", "duration": 4},
    83: {"tuition": 80000, "language": "中英双语", "degree_type": "双学位", "website": "https://bkzs.dlmu.edu.cn/", "duration": 4},
    84: {"tuition": 62000, "language": "中英/中日双语", "degree_type": "双学位", "website": "https://zs.dlut.edu.cn/", "duration": 4},
    85: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsjy.tjutcm.edu.cn/", "duration": 5},
    86: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.tjcu.edu.cn/", "duration": 4},
    87: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsb.tust.edu.cn/", "duration": 4},
    88: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.tjufe.edu.cn/", "duration": 4},
    89: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsb.ahu.edu.cn/", "duration": 4},
    90: {"tuition": 78000, "language": "中法英三语", "degree_type": "双学位", "website": "https://zhaosheng.uibe.edu.cn/", "duration": 4},
    91: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsb.gdut.edu.cn/", "duration": 4},
    92: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://www.zs.cdut.edu.cn/", "duration": 4},
    93: {"tuition": 58500, "language": "中英双语", "degree_type": "双学位", "website": "https://aoff.whu.edu.cn/", "duration": 5},
    94: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.whut.edu.cn/", "duration": 4},
    95: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://admission.jiangnan.edu.cn/", "duration": 4},
    96: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsjy.jxufe.edu.cn/", "duration": 4},
    97: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.syau.edu.cn/", "duration": 4},
    98: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.sie.edu.cn/", "duration": 4},
    99: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.hebut.edu.cn/", "duration": 4},
    100: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.henu.edu.cn/", "duration": 4},
    101: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.haut.edu.cn/", "duration": 4},
    102: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsw.hhu.edu.cn/", "duration": 4},
    103: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsw.cuz.edu.cn/", "duration": 4},
    104: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.zjnu.edu.cn/", "duration": 4},
    105: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.wmu.edu.cn/", "duration": 5},
    106: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.hbut.edu.cn/", "duration": 4},
    107: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zhshw.nwsuaf.edu.cn/", "duration": 4},
    108: {"tuition": 70000, "language": "中英双语", "degree_type": "双学位", "website": "https://zsb.nwpu.edu.cn/", "duration": 4},
    109: {"tuition": None, "language": "中波双语", "degree_type": "双学位", "website": "https://zsb.nwnu.edu.cn/", "duration": 4},
    110: {"tuition": 100000, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.swjtu.edu.cn/", "duration": 4},
    111: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.swupl.edu.cn/", "duration": 4},
    112: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zb.swufe.edu.cn/", "duration": 4},
    113: {"tuition": 52000, "language": "中意双语", "degree_type": "双学位", "website": "https://zs.xjtu.edu.cn/", "duration": 4},
    114: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.xauat.edu.cn/", "duration": 4},
    115: {"tuition": None, "language": "中英/中法双语", "degree_type": "双学位", "website": "https://zsb.xidian.edu.cn/", "duration": 4},
    116: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://sw.gufe.edu.cn/zsxxw/", "duration": 4},
    117: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.lnu.edu.cn/", "duration": 4},
    118: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsb.lnnu.edu.cn/", "duration": 4},
    119: {"tuition": None, "language": "中意双语", "degree_type": "双学位", "website": "https://zhaosheng.zzuli.edu.cn/", "duration": 4},
    120: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://bzkzs.cqmu.edu.cn/", "duration": 5},
    121: {"tuition": 75000, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.cqu.edu.cn/", "duration": 4},
    122: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zsjy.jzmu.edu.cn/", "duration": 4},
    123: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zhaosheng.ccsfu.edu.cn/", "duration": 4},
    124: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zszc.yangtzeu.edu.cn/", "duration": 4},
    125: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.csust.edu.cn/", "duration": 4},
    126: {"tuition": None, "language": "中英双语", "degree_type": "双学位", "website": "https://zs.cueb.edu.cn/", "duration": 4},
}


def main() -> None:
    connection = sqlite3.connect(DB_PATH)
    try:
        with connection:
            for program_id, details in PROGRAM_DETAILS.items():
                cursor = connection.execute(
                    """
                    UPDATE programs
                    SET tuition = ?,
                        language = ?,
                        degree_type = ?,
                        website = ?,
                        duration = ?,
                        notes = CASE
                            WHEN notes IS NULL OR notes = '' THEN ?
                            WHEN instr(notes, ?) > 0 THEN notes
                            ELSE notes || '；' || ?
                        END
                    WHERE id = ?
                    """,
                    (
                        details["tuition"],
                        details["language"],
                        details["degree_type"],
                        details["website"],
                        details["duration"],
                        "第十二期补充：招生信息按学校招生官网、教育部中外合作办学监管平台及公开招生资料整理；学费为空表示未确认到人民币年度标准。",
                        "第十二期补充",
                        "第十二期补充：招生信息按学校招生官网、教育部中外合作办学监管平台及公开招生资料整理；学费为空表示未确认到人民币年度标准。",
                        program_id,
                    ),
                )

                if cursor.rowcount != 1:
                    raise RuntimeError(f"program id {program_id} was not updated")
    finally:
        connection.close()

    print(f"updated_programs={len(PROGRAM_DETAILS)}")


if __name__ == "__main__":
    main()
