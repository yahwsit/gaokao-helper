# 高考报名辅助系统 - Gaokao Helper

针对北京高考考生的计划内中外合办项目筛选系统。

## 📋 项目信息

- **考生**: yangchunyu 的儿子（2026年6月北京高考）
- **预估分数**: 550-600 分
- **选考科目**: 物理、化学、生物
- **外语语种**: 英语
- **目标**: 计划内中外合办本科项目（全国范围）
- **学费限制**: 无

## 🏗️ 项目结构

```
gaokao-helper/
├── data/           # 数据库文件
├── backend/        # Python 后端（筛选引擎 + API）
│   ├── database.py    # 数据库模型和初始化
│   ├── filter.py      # 核心筛选逻辑
│   └── api.py         # REST API 接口
├── frontend/       # Web 前端界面（后续开发）
├── scripts/        # 数据更新和管理脚本
├── docs/           # 项目文档和开发记录
└── README.md       # 本文件
```

## 🚀 快速开始

```bash
# 1. 初始化数据库
python backend/database.py

# 2. 运行筛选
python backend/filter.py

# 3. 启动 Web 界面（第二期）
python backend/api.py
```

## 📊 数据库结构

- **programs**: 中外合办项目表（24个项目）
- **majors**: 专业表（49个专业）
- **admission_scores**: 录取分数表（134条记录）
- **students**: 考生信息表

## 📝 开发路线

| 期次 | 内容 | 状态 |
|------|------|------|
| 第一期 | 数据库模型 + 数据迁移 + 核心筛选逻辑 | ✅ 完成 |
| 第二期 | Web 界面开发 | ⏳ 待开始 |
| 第三期 | 录取概率估算 + 数据可视化 | ⏳ 待开始 |
