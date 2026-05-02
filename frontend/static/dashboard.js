/*
首页脚本负责：
1. 拉取当前考生、概览统计、省份选项、科目选项。
2. 初始化筛选表单默认值。
3. 调用 `/api/filter` 并渲染分组结果卡片。
*/

/**
 * 页面级状态对象。
 *
 * 关键逻辑说明：
 * - 保存当前考生、科目选项、省份选项，便于“恢复默认值”时直接复用。
 */
const dashboardState = {
    currentStudent: null,
    subjectOptions: [],
    provinces: []
};

/**
 * 页面初始化入口。
 *
 * 参数说明：
 * - 无。
 *
 * 返回值说明：
 * - 无。
 *
 * 关键逻辑说明：
 * - 在 DOM 就绪后并行加载初始化数据，提升首页首屏响应速度。
 */
document.addEventListener("DOMContentLoaded", async () => {
    try {
        await Promise.all([
            loadStudentsAndDefaults(),
            loadOverview()
        ]);
        await loadOptions();
        await submitFilter();
    } catch (error) {
        showToast(error.message || "首页初始化失败。");
    }

    bindDashboardEvents();
});

/**
 * 绑定首页交互事件。
 *
 * 参数说明：
 * - 无。
 *
 * 返回值说明：
 * - 无。
 */
function bindDashboardEvents() {
    const form = document.getElementById("filter-form");
    const resetButton = document.getElementById("filter-reset");

    form?.addEventListener("submit", async (event) => {
        event.preventDefault();
        await submitFilter();
    });

    resetButton?.addEventListener("click", () => {
        applyStudentDefaults(dashboardState.currentStudent);
        showToast("已恢复为当前考生默认配置。");
    });
}

/**
 * 拉取考生列表，并将最新考生作为首页默认考生。
 *
 * 参数说明：
 * - 无。
 *
 * 返回值说明：
 * - 无。
 */
async function loadStudentsAndDefaults() {
    const data = await apiRequest("/api/students");
    dashboardState.currentStudent = data.students?.[0] || null;
    renderCurrentStudentCard(dashboardState.currentStudent);
}

/**
 * 拉取概览统计并更新页面数字卡片。
 *
 * 参数说明：
 * - 无。
 *
 * 返回值说明：
 * - 无。
 */
async function loadOverview() {
    const stats = await apiRequest("/api/stats");
    document.getElementById("program-count").textContent = stats.overview.program_count;
    document.getElementById("major-count").textContent = stats.overview.major_count;
    document.getElementById("score-count").textContent = stats.overview.score_count;
}

/**
 * 拉取科目和省份选项，并渲染筛选区复选框。
 *
 * 参数说明：
 * - 无。
 *
 * 返回值说明：
 * - 无。
 *
 * 关键逻辑说明：
 * - 匹配类型是固定选项，因此在前端直接写死。
 */
async function loadOptions() {
    const [subjectOptions, provinceData] = await Promise.all([
        apiRequest("/api/subject_options"),
        apiRequest("/api/provinces")
    ]);

    dashboardState.subjectOptions = subjectOptions;
    dashboardState.provinces = provinceData.provinces || [];

    renderCheckboxGroup(
        document.getElementById("subject-options"),
        "subjects",
        dashboardState.subjectOptions,
        dashboardState.currentStudent?.selected_subjects || ["物理", "化学", "生物"]
    );
    renderCheckboxGroup(
        document.getElementById("province-options"),
        "provinces",
        dashboardState.provinces,
        dashboardState.currentStudent?.preferred_provinces || []
    );
    renderCheckboxGroup(
        document.getElementById("match-type-options"),
        "match_types",
        ["稳妥", "冲刺", "保底", "无分数"],
        ["稳妥", "冲刺", "保底", "无分数"]
    );

    applyStudentDefaults(dashboardState.currentStudent);
}

/**
 * 将当前考生信息渲染到顶部卡片。
 *
 * 参数说明：
 * - student: 当前考生对象，可以为空。
 *
 * 返回值说明：
 * - 无。
 */
function renderCurrentStudentCard(student) {
    const container = document.getElementById("current-student-card");
    if (!container) {
        return;
    }

    if (!student) {
        container.innerHTML = `<p class="empty-text">尚未录入考生信息，请先前往“考生管理”页面添加。</p>`;
        return;
    }

    const provinceText = student.preferred_provinces.length > 0
        ? student.preferred_provinces.join("、")
        : "全国范围";

    container.innerHTML = `
        <h3 class="student-card-name">${displayText(student.name)}</h3>
        <div class="student-card-meta">
            <span class="pill">预估分数：${displayText(student.estimated_min)} - ${displayText(student.estimated_max)} 分</span>
            <span class="pill">中间参考分：${displayText(student.estimated_score)} 分</span>
            <span class="pill">外语：${displayText(student.language)}</span>
        </div>
        <div class="student-card-tags">
            <span class="pill">选科：${student.selected_subjects.join("、")}</span>
            <span class="pill">省份偏好：${provinceText}</span>
            <span class="pill">最高学费：${student.max_tuition ? `${displayNumber(student.max_tuition)} 元/年` : "不限"}</span>
        </div>
    `;
}

/**
 * 将考生配置回填到筛选表单。
 *
 * 参数说明：
 * - student: 当前考生对象，可以为空。
 *
 * 返回值说明：
 * - 无。
 */
function applyStudentDefaults(student) {
    setInputValue(document.getElementById("estimated-min"), student?.estimated_min ?? 550);
    setInputValue(document.getElementById("estimated-max"), student?.estimated_max ?? 600);
    setInputValue(document.getElementById("max-tuition"), student?.max_tuition ?? "");

    renderCheckboxGroup(
        document.getElementById("subject-options"),
        "subjects",
        dashboardState.subjectOptions,
        student?.selected_subjects || ["物理", "化学", "生物"]
    );
    renderCheckboxGroup(
        document.getElementById("province-options"),
        "provinces",
        dashboardState.provinces,
        student?.preferred_provinces || []
    );
}

/**
 * 从当前表单读取筛选参数。
 *
 * 参数说明：
 * - 无。
 *
 * 返回值说明：
 * - 返回请求 `/api/filter` 所需的参数对象。
 */
function collectFilterPayload() {
    return {
        estimated_min: document.getElementById("estimated-min").value,
        estimated_max: document.getElementById("estimated-max").value,
        subjects: collectCheckedValues(document.getElementById("subject-options")),
        provinces: collectCheckedValues(document.getElementById("province-options")),
        max_tuition: document.getElementById("max-tuition").value,
        match_types: collectCheckedValues(document.getElementById("match-type-options"))
    };
}

/**
 * 提交筛选请求并渲染结果。
 *
 * 参数说明：
 * - 无。
 *
 * 返回值说明：
 * - 无。
 */
async function submitFilter() {
    const summary = document.getElementById("result-summary");
    const submitButton = document.getElementById("filter-submit");

    summary.textContent = "正在执行筛选...";
    submitButton.disabled = true;

    try {
        const data = await apiRequest("/api/filter", {
            method: "POST",
            body: JSON.stringify(collectFilterPayload())
        });
        renderFilterResults(data.grouped_results || {});
        summary.textContent = `共找到 ${data.total_count} 个匹配项目`;
    } catch (error) {
        renderFilterResults({});
        summary.textContent = "筛选失败";
        showToast(error.message || "筛选失败。");
    } finally {
        submitButton.disabled = false;
    }
}

/**
 * 按匹配类型分组渲染筛选结果。
 *
 * 参数说明：
 * - groupedResults: 以后端匹配类型为键的结果映射。
 *
 * 返回值说明：
 * - 无。
 */
function renderFilterResults(groupedResults) {
    const container = document.getElementById("result-groups");
    const order = ["稳妥", "冲刺", "保底", "无分数"];
    const colorMap = {
        "稳妥": "#4CAF50",
        "冲刺": "#FF9800",
        "保底": "#2196F3",
        "无分数": "#9E9E9E"
    };

    const sections = order.map((matchType) => {
        const items = groupedResults[matchType] || [];
        const cards = items.map((item) => buildProgramCard(item)).join("");
        return `
            <section class="result-group">
                <div class="group-header">
                    ${buildMatchBadge(matchType, colorMap[matchType])}
                    <h3>${matchType}项目</h3>
                    <span class="helper-text">${items.length} 个</span>
                </div>
                ${items.length > 0 ? cards : `<p class="empty-text">当前筛选条件下暂无${matchType}项目。</p>`}
            </section>
        `;
    });

    const hasAnyItem = order.some((matchType) => (groupedResults[matchType] || []).length > 0);
    container.innerHTML = hasAnyItem ? sections.join("") : `<p class="empty-text">当前条件下没有找到匹配项目。</p>`;
}

/**
 * 构造单个项目卡片 HTML。
 *
 * 参数说明：
 * - item: 单个项目结果对象。
 *
 * 返回值说明：
 * - 返回项目卡片 HTML 字符串。
 */
function buildProgramCard(item) {
    const scoreSummary = item.score_summary || {};
    const scoreText = item.match_type === "无分数"
        ? "暂无录取分数记录"
        : `${displayText(scoreSummary.year)}年 ${displayText(scoreSummary.province)} | 最低分 ${displayText(scoreSummary.min_score)} | 平均分 ${displayText(scoreSummary.avg_score)}`;
    const independentBadge = item.is_independent
        ? `<span class="meta-chip">独立法人</span>`
        : "";

    return `
        <article class="program-card">
            <div class="program-card-header">
                <div>
                    <h4>${displayText(item.name)}</h4>
                    <div class="program-meta">
                        ${independentBadge}
                        <span class="meta-chip">中方院校：${displayText(item.chinese_partner)}</span>
                        <span class="meta-chip">外方院校：${displayText(item.foreign_partner)}</span>
                        <span class="meta-chip">合作国家：${displayText(item.partner_country)}</span>
                        <span class="meta-chip">地点：${displayText(item.province)} / ${displayText(item.city)}</span>
                        <span class="meta-chip">层次：${displayText(item.tier)}</span>
                        <span class="meta-chip">学费：${displayText(item.tuition_text)}</span>
                    </div>
                </div>
                ${buildMatchBadge(item.match_type, item.match_color)}
            </div>
            <div class="program-score">
                <span class="meta-chip">${scoreText}</span>
                <span class="meta-chip">${displayText(item.match_detail)}</span>
            </div>
            <div class="program-major-list">
                ${item.matched_major_names.map((majorName) => `<span class="meta-chip">${majorName}</span>`).join("") || `<span class="meta-chip">暂无专业信息</span>`}
            </div>
            <div class="program-actions">
                <a class="link-button" href="/program/${item.id}">查看项目详情</a>
                <a class="link-button" href="/probability?program_id=${item.id}">查看概率</a>
            </div>
        </article>
    `;
}
