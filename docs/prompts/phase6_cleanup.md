# 高考报名辅助系统 - 数据清理与优化

项目路径：/Users/yangchunyu/dev/gaokao-helper/

## 硬性要求
1. 所有代码写详细中文注释
2. 完成后在 docs/开发记录.md 追加本期内容
3. 不要破坏已有数据
4. 使用 Python 3 标准库（sqlite3）

## 任务

### 1. 导入新分数并更新开发记录
刚才直接手动运行了一个脚本（scripts/import_2025_pdf.py），成功导入了2025年投档线数据。请阅读这个文件了解导入逻辑，然后：

a) 在 docs/开发记录.md 末尾追加本期内容
b) 将 scripts/import_2025_pdf.py 删除或移动（因为它不是通过codex创建的）

### 2. 修复筛选器的问题
运行 `python3 backend/filter.py` 后，筛选结果中出现了"北京大学-伦敦大学学院MBA"和"清华大学-约翰霍普金斯大学全球政治与经济"这两个项目。

这两个是**研究生/硕士项目**，不应该出现在本科高考志愿筛选结果中。

请在数据库中将这两个项目的 program_type 设置为"硕士"或"研究生"（如果已有字段），或者添加一个 `degree_level` 字段来区分本科和硕士。

修改后验证 `python3 backend/filter.py` 不再显示这两个项目。

### 3. 数据补充建议
数据库中缺少以下重要的中外合办项目，可以考虑补充（但仅作为建议，是否执行由你判断）：

- **香港中文大学(深圳)** — 已有，已标记独立法人，但缺少2025年投档线（PDF中有）
- **香港科技大学(广州)** — 已有，已标记独立法人，但缺少2025年投档线（PDF中无法匹配到该校的中外合办记录）

不过这两个可以先不动。

### 验证
```bash
cd ~/dev/gaokao-helper
python3 backend/filter.py 2>&1 | head -50
sqlite3 data/gaokao.db "SELECT id, name, program_type, tier FROM programs WHERE program_type LIKE '%硕%' OR program_type LIKE '%研究%' OR tier LIKE '%硕%';"
```
