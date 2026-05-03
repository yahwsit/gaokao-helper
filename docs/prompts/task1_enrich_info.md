# 任务1：补全85个新项目的招生信息

## 目标
补全 `data/gaokao.db` 中新导入的85个项目（id 42-126）的以下字段：
- `tuition`: 学费（整数，元/年）
- `language`: 授课语言（'中文', '英文', '中英文'）
- `degree_type`: 学位类型（'双学位', '外方学位', '中方学位'）
- `website`: 招生官网URL

## 前置条件
- 数据库位置: `~/dev/gaokao-helper/data/gaokao.db`
- 现有字段已填写: name, chinese_partner, foreign_partner, partner_country, province, city, program_type, majors
- 旧项目(id 1-41)已全部补全，可用作参考

## 执行方式
使用 Codex CLI（默认模型 gpt-5.5-medium），通过 web_search + sqlite3 操作。

### 搜索策略
1. 先了解项目概况：大部分项目是什么类型？来自哪些省份？
2. 按省份或学校批量搜索，一次处理多个项目
   - 例如搜索"北京 中外合办 招生简章 2025"，一次性获取多个北京项目的招生信息
3. 对找不到信息的项目，尝试更具体的搜索词
4. 确实找不到的，记录在 SQL 备注字段中

### 数据更新方式
```sql
UPDATE programs SET tuition=X, language='Y', degree_type='Z', website='W' WHERE id=N;
```

## 验证
全部85个项目补全后验证：
```sql
SELECT COUNT(*) FROM programs WHERE id > 41 AND tuition IS NOT NULL AND tuition != '';
SELECT COUNT(*) FROM programs WHERE id > 41 AND language IS NOT NULL AND language != '';
SELECT COUNT(*) FROM programs WHERE id > 41 AND degree_type IS NOT NULL AND degree_type != '';
SELECT COUNT(*) FROM programs WHERE id > 41 AND website IS NOT NULL AND website != '';
```

## 预期结果
- 85个项目全部补全 tuition
- 85个项目全部补全 language
- 85个项目全部补全 degree_type
- 80%以上补全 website（部分项目可能无官方招生网页）
- 未补全的字段在 notes 中注明原因
