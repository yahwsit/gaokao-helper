# Codex Prompts 记录

本目录记录了每次调用 Codex CLI 的 prompt 原文和命令。

## 调用方式

```bash
cd ~/dev/gaokao-helper
codex exec --full-auto "$(cat docs/prompts/<文件名>)"
```

## 目录

| 文件 | 日期 | 阶段 | 说明 |
|------|------|------|------|
| `phase1_init.md` | 2025-05-02 | 第一期 | 数据库模型+迁移+筛选引擎 |
| `phase2_webui.md` | 2025-05-02 | 第二期 | Flask Web 页面 |
| `phase3_probability.md` | 2025-05-02 | 第三期 | 录取概率分析+图表 |
| `phase4_data_fix.md` | 2025-05-02 | 第四期 | 数据补全+独立法人标记 |
| `phase5_import_2025.md` | 2025-05-02 | 第五期 | 补充2025年录取分数 ✅ |
| `phase5_add_independent.md` | 2025-05-02 | 第五期 | 补全独立法人学校 ✅ |
| `phase5_batch_update.md` | 2025-05-02 | 第五期 | 批量导入2025投档线 ✅ |
| `phase6_cleanup.md` | 2025-05-02 | 第六期 | 数据清理+标记硕士项目 ✅ |

> ⚠️ Phase 1~4 的原始 prompt 文件已丢失（保存在 `/tmp/` 临时目录，重启后清理）。其核心内容可参考 `docs/开发记录.md` 中的记录。以后所有 prompt 都会保存到此目录。
