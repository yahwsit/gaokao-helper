/*
本文件放置所有页面共用的 JavaScript 工具函数。

设计说明：
1. 统一封装 AJAX 请求、提示条、复选框渲染等基础逻辑。
2. 让各页面脚本只关注自己的业务流程，减少重复代码。
3. 所有函数均使用中文注释，便于后续维护。
*/

/**
 * 统一发送 JSON 请求。
 *
 * 参数说明：
 * - url: 请求地址。
 * - options: `fetch` 的原生配置对象，可包含 method、body 等字段。
 *
 * 返回值说明：
 * - 成功时返回接口解析后的 JSON 对象。
 * - 失败时抛出包含错误信息的异常，交由页面层统一提示。
 *
 * 关键逻辑说明：
 * - 自动补充 `Content-Type: application/json`。
 * - 对非 2xx 响应提取后端错误消息，方便直接展示给用户。
 */
async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {})
        },
        ...options
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.error || "请求失败，请稍后重试。");
    }
    return data;
}

/**
 * 在页面右下角显示短暂提示信息。
 *
 * 参数说明：
 * - message: 需要展示的提示文本。
 * - duration: 提示保留时间，单位毫秒，默认 2400。
 *
 * 返回值说明：
 * - 无。
 *
 * 关键逻辑说明：
 * - 所有页面复用同一个提示 DOM，避免创建多个通知组件。
 */
function showToast(message, duration = 2400) {
    const toast = document.getElementById("toast");
    if (!toast) {
        return;
    }

    toast.textContent = message;
    toast.classList.add("show");
    window.clearTimeout(showToast.timerId);
    showToast.timerId = window.setTimeout(() => {
        toast.classList.remove("show");
    }, duration);
}

/**
 * 生成复选框标签 DOM 字符串。
 *
 * 参数说明：
 * - name: 表单字段名称。
 * - value: 当前选项值。
 * - checked: 是否默认选中。
 *
 * 返回值说明：
 * - 返回可直接插入容器的 HTML 字符串。
 *
 * 关键逻辑说明：
 * - 使用统一的 `check-chip` 样式，保证视觉一致。
 */
function buildCheckboxChip(name, value, checked = false) {
    return `
        <label class="check-chip">
            <input type="checkbox" name="${name}" value="${value}" ${checked ? "checked" : ""}>
            <span>${value}</span>
        </label>
    `;
}

/**
 * 从指定容器中收集已选中的复选框值。
 *
 * 参数说明：
 * - container: 包含复选框的父容器 DOM。
 *
 * 返回值说明：
 * - 返回按页面顺序收集到的字符串数组。
 */
function collectCheckedValues(container) {
    if (!container) {
        return [];
    }
    return Array.from(container.querySelectorAll("input[type='checkbox']:checked")).map((input) => input.value);
}

/**
 * 将文本安全地回填到输入框。
 *
 * 参数说明：
 * - input: 目标输入框 DOM。
 * - value: 需要回填的值，可以为空。
 *
 * 返回值说明：
 * - 无。
 *
 * 关键逻辑说明：
 * - 统一处理 `null/undefined`，避免出现字符串 `null`。
 */
function setInputValue(input, value) {
    if (!input) {
        return;
    }
    input.value = value === null || value === undefined ? "" : value;
}

/**
 * 根据选项列表渲染多选区域。
 *
 * 参数说明：
 * - container: 目标容器 DOM。
 * - name: 复选框字段名称。
 * - options: 候选项数组。
 * - selectedValues: 默认选中的值数组。
 *
 * 返回值说明：
 * - 无。
 *
 * 关键逻辑说明：
 * - 页面初始化和编辑考生回填都需要重绘这类多选区域。
 */
function renderCheckboxGroup(container, name, options, selectedValues = []) {
    if (!container) {
        return;
    }
    const selectedSet = new Set(selectedValues);
    container.innerHTML = options.map((option) => buildCheckboxChip(name, option, selectedSet.has(option))).join("");
}

/**
 * 生成匹配类型标签 HTML。
 *
 * 参数说明：
 * - label: 匹配类型文字，例如“稳妥”。
 * - color: 标签背景色。
 *
 * 返回值说明：
 * - 返回一个 HTML 字符串。
 */
function buildMatchBadge(label, color) {
    return `<span class="match-badge" style="background:${color};">${label}</span>`;
}

/**
 * 将普通文本转换为展示友好的值。
 *
 * 参数说明：
 * - value: 原始值。
 * - fallbackText: 缺省时显示的文本。
 *
 * 返回值说明：
 * - 返回字符串。
 */
function displayText(value, fallbackText = "未提供") {
    return value === null || value === undefined || value === "" ? fallbackText : String(value);
}

/**
 * 将数值转换为本地化文本。
 *
 * 参数说明：
 * - value: 数值或数值字符串。
 * - fallbackText: 缺省文案。
 *
 * 返回值说明：
 * - 返回格式化后的字符串。
 */
function displayNumber(value, fallbackText = "未提供") {
    if (value === null || value === undefined || value === "") {
        return fallbackText;
    }
    const parsedNumber = Number(value);
    return Number.isFinite(parsedNumber) ? parsedNumber.toLocaleString("zh-CN") : fallbackText;
}
