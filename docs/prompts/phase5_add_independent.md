# 高考报名辅助系统 - 补全独立法人学校

## 调用命令
```bash
cd ~/dev/gaokao-helper
codex exec --full-auto "$(cat docs/prompts/phase5_add_independent.md)"
```

项目路径：/Users/yangchunyu/dev/gaokao-helper/

## 硬性要求
1. 所有代码写详细中文注释
2. 完成后在 docs/开发记录.md 追加本期内容
3. 使用 Python 3 标准库（sqlite3）

## 任务
在 scripts/data_fixer.py 中追加以下修复，或新建 scripts/add_independent_schools.py

### 1. 将现有项目标记为独立法人
数据库中的"北京师范大学-香港浸会大学联合国际学院"(id=4)实际上就是独立法人机构"北师香港浸会大学"(原UIC)。
将其 is_independent 设为 1，independent_note 设为"教育部批准独立法人中外合作办学机构"。
同时补充其缺失字段：
- tier = "独立法人"
- program_type = "计划内本科"（如果为空）

### 2. 新增3所独立法人学校

#### 香港中文大学(深圳)
- name: 香港中文大学(深圳)
- chinese_partner: 香港中文大学
- foreign_partner: 香港中文大学
- partner_country: 中国香港
- province: 广东
- city: 深圳
- tier: 独立法人
- program_type: 计划内本科
- duration: 4
- degree_type: 香港中文大学学位
- language: 中英双语
- tuition: 115000
- website: https://www.cuhk.edu.cn
- is_independent: 1
- independent_note: 教育部批准独立法人中外合作办学机构，香港与内地合作办学

#### 香港科技大学(广州)
- name: 香港科技大学(广州)
- chinese_partner: 香港科技大学
- foreign_partner: 香港科技大学
- partner_country: 中国香港
- province: 广东
- city: 广州
- tier: 独立法人
- program_type: 计划内本科
- duration: 4
- degree_type: 香港科技大学学位
- language: 中英双语
- tuition: 100000
- website: https://www.hkust-gz.edu.cn
- is_independent: 1
- independent_note: 教育部批准独立法人中外合作办学机构，香港与内地合作办学

#### 香港城市大学(东莞)
- name: 香港城市大学(东莞)
- chinese_partner: 香港城市大学
- foreign_partner: 香港城市大学
- partner_country: 中国香港
- province: 广东
- city: 东莞
- tier: 独立法人
- program_type: 计划内本科
- duration: 4
- degree_type: 香港城市大学学位
- language: 中英双语
- tuition: 95000
- website: https://www.cityu-dg.edu.cn
- is_independent: 1
- independent_note: 教育部批准独立法人中外合作办学机构，2024年起招生

### 3. 为新增学校添加基础专业

**香港中文大学(深圳)** 的专业（选科要求）：
- 金融学：不限
- 计算机科学与技术：物理,化学
- 数据科学与大数据技术：物理,化学
- 电子与计算机工程：物理,化学
- 国际商务：不限
- 市场营销：不限

**香港科技大学(广州)** 的专业（选科要求）：
- 人工智能：物理,化学
- 数据科学与大数据技术：物理,化学
- 智能制造工程：物理,化学

**香港城市大学(东莞)** 的专业（选科要求）：
- 计算机科学与技术：物理,化学
- 数据科学与大数据技术：物理,化学
- 材料科学与工程：物理,化学
- 智能制造工程：物理,化学

### 4. 从2025年投档线导入新增学校的分数
从 /Users/yangchunyu/.hermes/cache/documents/doc_b5b1ff436815_4-2025年北京市高招本科普通批录取投档线.pdf 提取以下学校的分数。

用Python的fitz库解析PDF，在PDF文本中搜索院校名称和中外合办标记，提取投档分数。

已知在PDF中能找到的分数：
- 香港中文大学(深圳) — 2025年北京投档线，在PDF中搜索"香港中文大学"
- 香港城市大学(东莞) — 2025年北京投档线，PDF中有"香港城市大学(东莞)"
- 北师香港浸会大学 — 2025年北京投档线，PDF中名称为"北师香港浸会大学"

注意区分"中国人民大学-香港中文大学"（数据库中的合作项目）和"香港中文大学(深圳)"（新增的独立法人）。

### 验证
```bash
cd ~/dev/gaokao-helper
python3 scripts/add_independent_schools.py
sqlite3 data/gaokao.db "SELECT id, name, is_independent, tier, program_type FROM programs WHERE is_independent=1 ORDER BY id;"
echo '---'
sqlite3 data/gaokao.db "SELECT COUNT(*) FROM programs; SELECT COUNT(*) FROM majors; SELECT COUNT(*) FROM admission_scores;"
python3 backend/filter.py
```
