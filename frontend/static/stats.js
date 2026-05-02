/*
统计页脚本负责：
1. 请求 `/api/stats` 获取基础结构统计、分数分布和概率汇总。
2. 继续复用原有横向条形列表展示基础分类分布。
3. 使用 Chart.js 绘制第三期新增的柱状图、折线图和概率分布图。
*/

/**
 * 页面级图表实例缓存。
 *
 * 关键逻辑说明：
 * - Chart.js 在同一 canvas 上重复初始化会报错。
 * - 因此这里统一缓存实例，后续如需刷新时先销毁旧实例。
 */
const statsCharts = {};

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
    try {
        const data = await apiRequest("/api/stats");
        renderChartList("province-chart", data.province_distribution || []);
        renderChartList("country-chart", data.country_distribution || []);
        renderChartList("tier-chart", data.tier_distribution || []);
        renderChartList("tuition-chart", data.tuition_distribution || []);
        renderChartList("category-chart", data.category_distribution || []);
        renderScoreDistributionChart(data.score_distribution || []);
        renderProbabilitySummaryChart(data.probability_summary || {});
        renderYearlyTrendChart(data.yearly_trend || {});
        renderScoreBandTrendChart(data.score_band_trends || {});
    } catch (error) {
        showToast(error.message || "加载统计数据失败。");
    }
});

/**
 * 将一个统计数组渲染为横向条形列表。
 *
 * 参数说明：
 * - containerId: 容器 DOM 的 ID。
 * - items: 统计项数组，每项至少包含 `name` 和 `count`。
 *
 * 返回值说明：
 * - 无。
 *
 * 关键逻辑说明：
 * - 该函数沿用第二期的轻量展示方式，适合离散分类较多的场景。
 */
function renderChartList(containerId, items) {
    const container = document.getElementById(containerId);
    if (!container) {
        return;
    }

    if (!items.length) {
        container.innerHTML = `<p class="empty-text">暂无统计数据。</p>`;
        return;
    }

    const maxCount = Math.max(...items.map((item) => Number(item.count) || 0), 1);
    container.innerHTML = items.map((item) => {
        const width = `${Math.max((Number(item.count) || 0) / maxCount * 100, 6)}%`;
        return `
            <div class="chart-row">
                <span class="chart-label">${displayText(item.name)}</span>
                <div class="chart-track">
                    <div class="chart-bar" style="width:${width};"></div>
                </div>
                <strong class="chart-value">${displayNumber(item.count, "0")}</strong>
            </div>
        `;
    }).join("");
}

/**
 * 渲染录取分数分布柱状图。
 *
 * 参数说明：
 * - distribution: 分数段分布数组，每项包含 `range` 和 `count`。
 *
 * 返回值说明：
 * - 无。
 */
function renderScoreDistributionChart(distribution) {
    const labels = distribution.map((item) => item.range);
    const values = distribution.map((item) => Number(item.count) || 0);

    createOrUpdateChart("score-distribution-chart", {
        type: "bar",
        data: {
            labels,
            datasets: [
                {
                    label: "项目数量",
                    data: values,
                    backgroundColor: "rgba(49, 116, 199, 0.72)",
                    borderColor: "#22579a",
                    borderWidth: 1.5,
                    borderRadius: 8
                }
            ]
        },
        options: buildBaseChartOptions("不同录取分数段的项目数量")
    });
}

/**
 * 渲染概率等级分布图。
 *
 * 参数说明：
 * - summary: 概率汇总对象，包含 `high`、`medium`、`low`。
 *
 * 返回值说明：
 * - 无。
 */
function renderProbabilitySummaryChart(summary) {
    const labels = ["高", "中", "低"];
    const values = [
        Number(summary.high) || 0,
        Number(summary.medium) || 0,
        Number(summary.low) || 0
    ];

    createOrUpdateChart("probability-summary-chart", {
        type: "doughnut",
        data: {
            labels,
            datasets: [
                {
                    data: values,
                    backgroundColor: ["#2E8B57", "#F39C12", "#D64541"],
                    borderColor: "#ffffff",
                    borderWidth: 2
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: "bottom"
                },
                title: {
                    display: true,
                    text: "当前默认考生的项目概率等级分布"
                }
            }
        }
    });
}

/**
 * 渲染整体录取线趋势图。
 *
 * 参数说明：
 * - yearlyTrend: 包含 `years`、`avg_min_scores`、`avg_avg_scores` 的趋势对象。
 *
 * 返回值说明：
 * - 无。
 */
function renderYearlyTrendChart(yearlyTrend) {
    createOrUpdateChart("yearly-trend-chart", {
        type: "line",
        data: {
            labels: yearlyTrend.years || [],
            datasets: [
                {
                    label: "平均最低分",
                    data: yearlyTrend.avg_min_scores || [],
                    borderColor: "#3174c7",
                    backgroundColor: "rgba(49, 116, 199, 0.15)",
                    tension: 0.28,
                    fill: false
                },
                {
                    label: "平均分",
                    data: yearlyTrend.avg_avg_scores || [],
                    borderColor: "#f39c12",
                    backgroundColor: "rgba(243, 156, 18, 0.15)",
                    tension: 0.28,
                    fill: false
                }
            ]
        },
        options: buildBaseChartOptions("近三年整体录取线变化")
    });
}

/**
 * 渲染各分数段年度变化趋势图。
 *
 * 参数说明：
 * - scoreBandTrends: 包含 `years` 和 `series` 的多折线图数据。
 *
 * 返回值说明：
 * - 无。
 */
function renderScoreBandTrendChart(scoreBandTrends) {
    const colorPalette = ["#3174c7", "#2E8B57", "#F39C12", "#8E44AD", "#D64541", "#16A085"];
    const datasets = (scoreBandTrends.series || []).map((item, index) => ({
        label: item.range,
        data: item.counts || [],
        borderColor: colorPalette[index % colorPalette.length],
        backgroundColor: `${colorPalette[index % colorPalette.length]}22`,
        tension: 0.24,
        fill: false
    }));

    createOrUpdateChart("score-band-trend-chart", {
        type: "line",
        data: {
            labels: scoreBandTrends.years || [],
            datasets
        },
        options: buildBaseChartOptions("各录取分数段的年度变化")
    });
}

/**
 * 构建通用的折线图/柱状图配置。
 *
 * 参数说明：
 * - titleText: 图表标题文本。
 *
 * 返回值说明：
 * - 返回 Chart.js 配置对象中的 `options` 部分。
 */
function buildBaseChartOptions(titleText) {
    return {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
            y: {
                beginAtZero: true
            }
        },
        plugins: {
            legend: {
                position: "bottom"
            },
            title: {
                display: true,
                text: titleText
            }
        }
    };
}

/**
 * 创建或更新指定 canvas 的 Chart.js 实例。
 *
 * 参数说明：
 * - canvasId: 画布 DOM 的 ID。
 * - config: Chart.js 完整配置对象。
 *
 * 返回值说明：
 * - 无。
 *
 * 关键逻辑说明：
 * - 若同名图表实例已存在，则先销毁再重建，避免重复绑定。
 */
function createOrUpdateChart(canvasId, config) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) {
        return;
    }

    if (statsCharts[canvasId]) {
        statsCharts[canvasId].destroy();
    }

    statsCharts[canvasId] = new Chart(canvas, config);
}
