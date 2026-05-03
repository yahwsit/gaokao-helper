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
    provinces: [],
    latestResultCount: 0
};

const LEVEL_FILTER_OPTIONS = ["985", "211", "双一流", "独立法人", "普通本科"];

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
    const exportButton = document.getElementById("export-volunteer");

    form?.addEventListener("submit", async (event) => {
        event.preventDefault();
        await submitFilter();
    });

    resetButton?.addEventListener("click", () => {
        applyStudentDefaults(dashboardState.currentStudent);
        showToast("已恢复为当前考生默认配置。");
    });

    exportButton?.addEventListener("click", async () => {
        await exportVolunteerDocument();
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
    renderCheckboxGroup(
        document.getElementById("level-filter-options"),
        "level_filters",
        LEVEL_FILTER_OPTIONS,
        LEVEL_FILTER_OPTIONS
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
    renderCheckboxGroup(
        document.getElementById("level-filter-options"),
        "level_filters",
        LEVEL_FILTER_OPTIONS,
        LEVEL_FILTER_OPTIONS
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
        match_types: collectCheckedValues(document.getElementById("match-type-options")),
        level_filters: collectCheckedValues(document.getElementById("level-filter-options"))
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
    const exportButton = document.getElementById("export-volunteer");

    summary.textContent = "正在执行筛选...";
    submitButton.disabled = true;
    if (exportButton) {
        exportButton.disabled = true;
    }

    try {
        const data = await apiRequest("/api/filter", {
            method: "POST",
            body: JSON.stringify(collectFilterPayload())
        });
        renderFilterResults(data.grouped_results || {});
        dashboardState.latestResultCount = data.total_count || 0;
        summary.textContent = `共找到 ${data.total_count} 个匹配项目`;
        if (exportButton) {
            exportButton.disabled = dashboardState.latestResultCount === 0;
        }
    } catch (error) {
        dashboardState.latestResultCount = 0;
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
        const rows = items.map((item) => buildProgramCard(item)).join("");
        return `
            <section class="result-group">
                <div class="group-header">
                    ${buildMatchBadge(matchType, colorMap[matchType])}
                    <h3>${matchType}项目</h3>
                    <span class="helper-text">${items.length} 个</span>
                </div>
                ${items.length > 0 ? buildResultTable(rows) : `<p class="empty-text">当前筛选条件下暂无${matchType}项目。</p>`}
            </section>
        `;
    });

    const hasAnyItem = order.some((matchType) => (groupedResults[matchType] || []).length > 0);
    container.innerHTML = hasAnyItem ? sections.join("") : `<p class="empty-text">当前条件下没有找到匹配项目。</p>`;
}

/**
 * 构造结果表格 HTML。
 */
function buildResultTable(rows) {
    return `
        <div class="table-wrapper result-table-wrapper">
            <table class="data-table result-table">
                <thead>
                    <tr>
                        <th>项目名称</th>
                        <th>中方院校</th>
                        <th>层次</th>
                        <th>独立法人</th>
                        <th>分数</th>
                        <th>位次</th>
                        <th>学费</th>
                        <th>可报专业</th>
                        <th>选科要求</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        </div>
    `;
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
    const majorText = item.matched_major_names.map((majorName) => displayText(majorName)).join("、") || "暂无专业信息";
    const requirementText = collectRequirementText(item);

    return `
        <tr>
            <td>
                <a class="table-link" href="/program/${item.id}">${displayText(item.name)}</a>
                <div class="table-actions">
                    <a href="/program/${item.id}">详情</a>
                    <a href="/probability?program_id=${item.id}">概率</a>
                </div>
            </td>
            <td>${displayText(item.chinese_partner)}</td>
            <td>${displayText(item.level_category || item.tier)}</td>
            <td>${item.is_independent ? "是" : "否"}</td>
            <td>${displayText(scoreSummary.min_score)}</td>
            <td>${displayNumber(scoreSummary.min_rank)}</td>
            <td>${displayText(item.tuition_text)}</td>
            <td>${majorText}</td>
            <td>${requirementText}</td>
        </tr>
    `;
}

/**
 * 收集当前结果的选科要求展示文本。
 */
function collectRequirementText(item) {
    const requirements = (item.matched_majors || [])
        .map((major) => displayText(major.subject_requirements, "不限"))
        .filter((value, index, values) => values.indexOf(value) === index);
    return requirements.join("、") || "不限";
}

/**
 * 导出当前筛选条件对应的 Word 志愿表。
 */
async function exportVolunteerDocument() {
    const exportButton = document.getElementById("export-volunteer");
    if (!exportButton || dashboardState.latestResultCount === 0) {
        return;
    }

    exportButton.disabled = true;
    exportButton.textContent = "正在导出...";

    try {
        const response = await fetch("/api/export_volunteer", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(collectFilterPayload())
        });

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));
            throw new Error(errorData.error || "导出失败，请稍后重试。");
        }

        const blob = await response.blob();
        const disposition = response.headers.get("Content-Disposition") || "";
        const filenameMatch = disposition.match(/filename\*=UTF-8''([^;]+)|filename="?([^"]+)"?/);
        const filename = filenameMatch
            ? decodeURIComponent(filenameMatch[1] || filenameMatch[2])
            : "志愿筛选表.docx";
        const downloadUrl = window.URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = downloadUrl;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.URL.revokeObjectURL(downloadUrl);
        showToast("志愿表已开始下载。");
    } catch (error) {
        showToast(error.message || "导出失败。");
    } finally {
        exportButton.disabled = dashboardState.latestResultCount === 0;
        exportButton.textContent = "导出志愿表（Word）";
    }
}
