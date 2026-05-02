/*
项目详情页脚本负责：
1. 根据页面上的项目 ID 请求 `/api/program/<id>`。
2. 渲染项目完整字段、匹配分析、专业列表、录取分数表。
*/

/**
 * 页面初始化入口。
 *
 * 关键逻辑说明：
 * - 项目 ID 由后端模板写入 DOM 属性，前端只负责读取并请求接口。
 */
document.addEventListener("DOMContentLoaded", async () => {
    const page = document.getElementById("program-detail-page");
    const programId = page?.dataset.programId;

    if (!programId) {
        showToast("缺少项目编号，无法加载详情。");
        return;
    }

    try {
        const data = await apiRequest(`/api/program/${programId}`);
        renderProgramHero(data.program, data.analysis);
        renderProgramFields(data.program);
        renderAnalysis(data.analysis);
        renderMajors(data.majors || [], data.analysis);
        renderScores(data.scores || []);
    } catch (error) {
        showToast(error.message || "加载项目详情失败。");
    }
});

/**
 * 渲染页面顶部的项目概要信息。
 *
 * 参数说明：
 * - program: 项目对象。
 * - analysis: 匹配分析对象，可为空。
 *
 * 返回值说明：
 * - 无。
 */
function renderProgramHero(program, analysis) {
    const container = document.getElementById("program-hero");
    if (!container) {
        return;
    }

    const matchBadge = analysis
        ? buildMatchBadge(analysis.score_match_type, analysis.score_match_color)
        : "";
    const independentBadge = program.is_independent
        ? `<span class="meta-chip">独立法人</span>`
        : "";

    container.innerHTML = `
        <div class="program-card-header">
            <div>
                <h1>${displayText(program.name)}</h1>
                <div class="program-meta">
                    ${independentBadge}
                    <span class="meta-chip">中方院校：${displayText(program.chinese_partner)}</span>
                    <span class="meta-chip">外方院校：${displayText(program.foreign_partner)}</span>
                    <span class="meta-chip">合作国家：${displayText(program.partner_country)}</span>
                    <span class="meta-chip">省份 / 城市：${displayText(program.province)} / ${displayText(program.city)}</span>
                </div>
            </div>
            ${matchBadge}
        </div>
    `;
}

/**
 * 渲染项目字段明细。
 *
 * 参数说明：
 * - program: 项目对象。
 *
 * 返回值说明：
 * - 无。
 */
function renderProgramFields(program) {
    const container = document.getElementById("program-fields");
    if (!container) {
        return;
    }

    const fieldPairs = [
        ["项目名称", program.name],
        ["中方院校", program.chinese_partner],
        ["外方院校", program.foreign_partner],
        ["合作国家", program.partner_country],
        ["省份", program.province],
        ["城市", program.city],
        ["院校层次", program.tier],
        ["项目类型", program.program_type],
        ["学制", program.duration ? `${program.duration} 年` : null],
        ["学位类型", program.degree_type],
        ["授课语言", program.language],
        ["学费", program.tuition_text],
        ["官网", program.website],
        ["独立法人标记", program.is_independent ? "是" : "否"],
        ["独立法人说明", program.independent_note],
        ["批准文号", program.approval_number],
        ["备注", program.notes]
    ];

    container.innerHTML = fieldPairs.map(([label, value]) => `
        <div class="info-item">
            <strong>${label}</strong>
            <span>${displayText(value)}</span>
        </div>
    `).join("");
}

/**
 * 渲染与当前考生的匹配分析。
 *
 * 参数说明：
 * - analysis: 后端返回的匹配分析对象。
 *
 * 返回值说明：
 * - 无。
 */
function renderAnalysis(analysis) {
    const container = document.getElementById("analysis-panel");
    if (!container) {
        return;
    }

    if (!analysis) {
        container.innerHTML = `<p class="empty-text">当前没有可用于分析的考生记录。</p>`;
        return;
    }

    const bestScore = analysis.best_score_record;
    const scoreSummary = bestScore
        ? `${displayText(bestScore.year)}年 ${displayText(bestScore.province)} | 最低分 ${displayText(bestScore.min_score)} | 平均分 ${displayText(bestScore.avg_score)}`
        : "当前项目暂无可参考录取分数";

    container.innerHTML = `
        <h3 class="student-card-name">${displayText(analysis.student.name)}</h3>
        <div class="analysis-list">
            <span class="pill">预估分数：${displayText(analysis.student.estimated_min)} - ${displayText(analysis.student.estimated_max)} 分</span>
            <span class="pill">选科：${analysis.student.selected_subjects.join("、")}</span>
            <span class="pill">外语：${displayText(analysis.student.language)}</span>
        </div>
        <div class="analysis-list">
            ${buildMatchBadge(analysis.score_match_type, analysis.score_match_color)}
            <span class="pill">专业匹配：${analysis.matched_major_count}/${analysis.total_major_count}</span>
            <span class="pill">${scoreSummary}</span>
        </div>
        <div class="analysis-list">
            <span class="meta-chip">匹配专业：${analysis.matched_majors.map((major) => major.name).join("、") || "无"}</span>
            <span class="meta-chip">不匹配专业：${analysis.unmatched_majors.map((major) => major.name).join("、") || "无"}</span>
        </div>
    `;
}

/**
 * 渲染专业列表，并用标签标记与当前考生的匹配关系。
 *
 * 参数说明：
 * - majors: 项目下全部专业数组。
 * - analysis: 匹配分析对象，用于判断哪些专业命中。
 *
 * 返回值说明：
 * - 无。
 */
function renderMajors(majors, analysis) {
    const container = document.getElementById("major-list");
    if (!container) {
        return;
    }

    if (!majors.length) {
        container.innerHTML = `<p class="empty-text">该项目暂无专业数据。</p>`;
        return;
    }

    const matchedIds = new Set((analysis?.matched_majors || []).map((major) => major.id));
    container.innerHTML = majors.map((major) => `
        <article class="major-card">
            <div class="program-card-header">
                <div>
                    <h4>${displayText(major.name)}</h4>
                    <div class="program-meta">
                        <span class="meta-chip">学科门类：${displayText(major.category)}</span>
                        <span class="meta-chip">选科要求：${displayText(major.subject_requirements, "不限")}</span>
                        <span class="meta-chip">招生计划：${displayText(major.enrollment_plan)}</span>
                    </div>
                </div>
                ${buildMatchBadge(matchedIds.has(major.id) ? "选科匹配" : "选科不匹配", matchedIds.has(major.id) ? "#4CAF50" : "#E53935")}
            </div>
            <p>${displayText(major.features, "暂无专业特色说明。")}</p>
        </article>
    `).join("");
}

/**
 * 渲染录取分数表格。
 *
 * 参数说明：
 * - scores: 分数记录数组。
 *
 * 返回值说明：
 * - 无。
 */
function renderScores(scores) {
    const tbody = document.getElementById("score-table-body");
    if (!tbody) {
        return;
    }

    if (!scores.length) {
        tbody.innerHTML = `<tr><td colspan="7" class="table-empty">该项目暂无录取分数记录。</td></tr>`;
        return;
    }

    tbody.innerHTML = scores.map((score) => `
        <tr>
            <td>${displayText(score.year)}</td>
            <td>${displayText(score.province)}</td>
            <td>${displayText(score.batch)}</td>
            <td>${displayText(score.min_score)}</td>
            <td>${displayText(score.avg_score)}</td>
            <td>${displayText(score.min_rank)}</td>
            <td>${displayText(score.admission_count)}</td>
        </tr>
    `).join("");
}
