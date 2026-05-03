# Task 1 执行记录

## 状态：开始执行

### 发现的问题
- 新项目(id 42-126)共85个，tuition/language/degree_type/website 全部为空
- 旧项目(id 1-41)已全部补全
- 所有新项目的 province 字段值都是"北京"，但实际分布在全国各地——这是导入时的问题，暂不处理

### 执行方式
使用 Codex CLI 的 web_search 能力逐批搜索各项目的招生简章信息
