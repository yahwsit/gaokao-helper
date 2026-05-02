/*
录取概率分析页脚本负责：
1. 读取最新考生，确定默认分析对象。
2. 支持从 `/probability?program_id=xxx` 进入单项目概率分析。
3. 调用 `/api/probability` 和 `/api/admission_trends`，渲染项目概率卡片和底部趋势图。
*/

/**
 * 页面级状态对象。
 *
 * 关键逻辑说明：
 * - 缓存当前考生、URL 指定项目和图表实例，避免重复请求或重复创建图表。
 */
const probabilityState = {
    currentStudent: null,
    selectedProgramId: null,
    charts: {}
};

/**
 * 页面初始化入口。
 *
 * 参数说明：
 * - 无。
 *
 * 返回值说明：
 * - 无。
 */
document.addEventListener("DOMContentLoaded", async () => {
    const urlParams = new URLSearchParams(window.location.search);
    probabilityState.selectedProgramId = urlParams.get("program_id");

    try {
        await loadProbabilityPage();
    } catch (error) {
        showToast(error.message || "加载概率分析页面失败。");
    }
});

/**
 * 加载概率页全部数据。
 *
 * 参数说明：
 * - 无。
 *
 * 返回值说明：
 * - 无。
 *
 * 关键逻辑说明：
 * - 先读取考生，再并行请求概率结果和整体趋势，保证请求参数完整且首屏更快。
 */
async function loadProbabilityPage() {
    const studentData = await apiRequest("/api/students");
    probabilityState.currentStudent = studentData.students?.[0] || null;

    if (!probabilityState.currentStudent?.id) {
        renderProbabilityOverview(null, null);
        renderProbabilityResults([]);
        renderTrendStats(null);
        return;
    }

    const probabilityPayload = {
        student_id: probabilityState.currentStudent.id
    };

    if (probabilityState.selectedProgramId) {
        probabilityPayload.program_ids = [Number(probabilityState.selectedProgramId)];
    }

    const [probabilityData, trendData] = await Promise.all([
        apiRequest("/api/probability", {
            method: "POST",
            body: JSON.stringify(probabilityPayload)
        }),
        apiRequest("/api/admission_trends")
    ]);

    renderProbabilityOverview(probabilityData.student, probabilityData.summary);
    renderProbabilityResults(probabilityData.programs || []);
    renderAdmissionTrendChart(trendData);
    renderTrendStats(trendData);
}

/**
 * 渲染顶部概览信息。
 *
 * 参数说明：
 * - student: 当前分析考生对象。
 * - summary: 概率汇总对象。
 *
 * 返回值说明：
 * - 无。
 */
function renderProbabilityOverview(student, summary) {
    const container = document.getElementById("probability-overview");
    if (!container) {
        return;
    }

    if (!student) {
        container.innerHTML = `<p class="empty-text">暂无考生记录，请先前往“考生管理”页面录入考生信息。</p>`;
        return;
    }

    const provinceText = student.preferred_provinces?.length
        ? student.preferred_provinces.join("、")
        : "全国范围";
    const summaryMessage = summary?.message || "暂无概率汇总结果。";

    container.innerHTML = `
        <div class="probability-overview-card">
            <h3>${displayText(student.name)}</h3>
            <div class="program-meta">
                <span class="meta-chip">预估分数：${displayText(student.estimated_min)} - ${displayText(student.estimated_max)} 分</span>
                <span class="meta-chip">参考分：${displayText(student.estimated_score)} 分</span>
                <span class="meta-chip">选科：${(student.selected_subjects || []).join("、")}</span>
                <span class="meta-chip">偏好省份：${provinceText}</span>
            </div>
        </div>
        <div class="probability-overview-grid">
            <div class="overview-item">
                <span class="overview-label">高概率项目</span>
                <strong>${displayNumber(summary?.high, "0")}</strong>
            </div>
            <div class="overview-item">
                <span class="overview-label">中概率项目</span>
                <strong>${displayNumber(summary?.medium, "0")}</strong>
            </div>
            <div class="overview-item">
                <span class="overview-label">低概率项目</span>
                <strong>${displayNumber(summary?.low, "0")}</strong>
            </div>
        </div>
        <p class="helper-text">${summaryMessage}</p>
    `;
}

/**
 * 渲染概率结果列表。
 *
 * 参数说明：
 * - programs: 项目概率分析结果数组。
 *
 * 返回值说明：
 * - 无。
 */
function renderProbabilityResults(programs) {
    const container = document.getElementById("probability-results");
    const summary = document.getElementById("probability-result-summary");
    if (!container || !summary) {
        return;
    }

    if (!programs.length) {
        summary.textContent = "暂无可分析项目";
        container.innerHTML = `<p class="empty-text">当前考生条件下暂无可展示的概率分析结果。</p>`;
        return;
    }

    summary.textContent = `共分析 ${programs.length} 个项目${probabilityState.selectedProgramId ? "（当前为单项目模式）" : ""}`;
    container.innerHTML = programs.map((program) => buildProbabilityCard(program)).join("");

    programs.forEach((program) => {
        renderMiniTrendChart(program.program_id, program.probability.year_scores || [], program.probability.color);
    });
}

/**
 * 构造单个概率卡片 HTML。
 *
 * 参数说明：
 * - program: 单个项目概率分析对象。
 *
 * 返回值说明：
 * - 返回可直接插入页面的 HTML 字符串。
 */
function buildProbabilityCard(program) {
    const probability = program.probability || {};
    const width = Math.max(Number(probability.percentage) || 0, 4);
    const matchedMajors = program.matched_majors?.length
        ? program.matched_majors.map((majorName) => `<span class="meta-chip">${displayText(majorName)}</span>`).join("")
        : `<span class="meta-chip">当前项目暂无选科匹配专业</span>`;

    return `
        <article class="probability-card">
            <div class="probability-card-header">
                <div>
                    <a class="probability-title" href="/program/${program.program_id}">${displayText(program.program_name)}</a>
                    <div class="program-meta">
                        <span class="meta-chip">中方院校：${displayText(program.school?.chinese_partner)}</span>
                        <span class="meta-chip">外方院校：${displayText(program.school?.foreign_partner)}</span>
                        <span class="meta-chip">地点：${displayText(program.location?.province)} / ${displayText(program.location?.city)}</span>
                        <span class="meta-chip">匹配专业：${displayNumber(program.matched_major_count, "0")}/${displayNumber(program.total_major_count, "0")}</span>
                    </div>
                </div>
                <div class="probability-badge" style="background:${probability.color}22; border:1px solid ${probability.color}66;">
                    <strong>${displayNumber(probability.percentage, "0")}%</strong>
                    <span>${displayText(probability.level)}概率</span>
                </div>
            </div>

            <div class="probability-progress-track">
                <div class="probability-progress-bar" style="width:${width}%; background:${probability.color};"></div>
            </div>

            <div class="probability-card-grid">
                <div class="probability-text-block">
                    <div class="analysis-list">
                        <span class="pill">趋势：${displayText(probability.trend)}</span>
                        <span class="pill">参考分：${displayNumber(program.estimated_score, "0")} 分</span>
                        <span class="pill">匹配率：${displayNumber(program.match_ratio, "0")}%</span>
                    </div>
                    <p class="probability-reason">${displayText(probability.reason)}</p>
                    <div class="program-major-list">${matchedMajors}</div>
                </div>
                <div class="mini-chart-panel">
                    <canvas id="program-trend-chart-${program.program_id}"></canvas>
                </div>
            </div>
        </article>
    `;
}

/**
 * 渲染项目卡片中的迷你趋势图。
 *
 * 参数说明：
 * - programId: 项目主键 ID。
 * - yearScores: 该项目的年度趋势数组。
 * - color: 当前概率等级对应的主色。
 *
 * 返回值说明：
 * - 无。
 */
function renderMiniTrendChart(programId, yearScores, color) {
    const canvasId = `program-trend-chart-${programId}`;
    const canvas = document.getElementById(canvasId);
    if (!canvas) {
        return;
    }

    if (probabilityState.charts[canvasId]) {
        probabilityState.charts[canvasId].destroy();
    }

    probabilityState.charts[canvasId] = new Chart(canvas, {
        type: "line",
        data: {
            labels: yearScores.map((item) => item.year),
            datasets: [
                {
                    label: "最低分",
                    data: yearScores.map((item) => item.min),
                    borderColor: color || "#3174c7",
                    backgroundColor: `${color || "#3174c7"}22`,
                    tension: 0.24,
                    fill: false
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: {
                    ticks: {
                        font: {
                            size: 10
                        }
                    }
                },
                y: {
                    ticks: {
                        font: {
                            size: 10
                        }
                    }
                }
            },
            plugins: {
                legend: {
                    display: false
                },
                title: {
                    display: true,
                    text: "近三年最低分变化"
                }
            }
        }
    });
}

/**
 * 渲染底部整体录取趋势图。
 *
 * 参数说明：
 * - trendData: `/api/admission_trends` 返回的趋势汇总对象。
 *
 * 返回值说明：
 * - 无。
 */
function renderAdmissionTrendChart(trendData) {
    const canvasId = "admission-trend-chart";
    const canvas = document.getElementById(canvasId);
    if (!canvas) {
        return;
    }

    if (probabilityState.charts[canvasId]) {
        probabilityState.charts[canvasId].destroy();
    }

    probabilityState.charts[canvasId] = new Chart(canvas, {
        type: "line",
        data: {
            labels: trendData.years || [],
            datasets: [
                {
                    label: "整体平均最低分",
                    data: trendData.overall_avg_min || [],
                    borderColor: "#3174c7",
                    backgroundColor: "rgba(49, 116, 199, 0.16)",
                    tension: 0.26,
                    fill: false
                },
                {
                    label: "整体平均分",
                    data: trendData.overall_avg_avg || [],
                    borderColor: "#f39c12",
                    backgroundColor: "rgba(243, 156, 18, 0.16)",
                    tension: 0.26,
                    fill: false
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                y: {
                    beginAtZero: false
                }
            },
            plugins: {
                legend: {
                    position: "bottom"
                },
                title: {
                    display: true,
                    text: "所有项目近三年整体录取线趋势"
                }
            }
        }
    });
}

/**
 * 渲染趋势统计数字卡片。
 *
 * 参数说明：
 * - trendData: 趋势统计对象。
 *
 * 返回值说明：
 * - 无。
 */
function renderTrendStats(trendData) {
    const container = document.getElementById("trend-stats");
    if (!container) {
        return;
    }

    if (!trendData) {
        container.innerHTML = `<p class="empty-text">暂无趋势统计数据。</p>`;
        return;
    }

    container.innerHTML = `
        <div class="overview-item">
            <span class="overview-label">上升项目</span>
            <strong>${displayNumber(trendData.rising_count, "0")}</strong>
        </div>
        <div class="overview-item">
            <span class="overview-label">下降项目</span>
            <strong>${displayNumber(trendData.falling_count, "0")}</strong>
        </div>
        <div class="overview-item">
            <span class="overview-label">稳定项目</span>
            <strong>${displayNumber(trendData.stable_count, "0")}</strong>
        </div>
        <div class="overview-item">
            <span class="overview-label">波动项目</span>
            <strong>${displayNumber(trendData.volatile_count, "0")}</strong>
        </div>
    `;
}
