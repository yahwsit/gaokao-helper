/*
考生管理页脚本负责：
1. 加载考生列表、科目选项、省份选项。
2. 支持新增考生和编辑已有考生。
3. 提供表单回填和清空能力，便于快速做不同分数段模拟。
*/

/**
 * 页面级状态。
 *
 * 关键逻辑说明：
 * - 保存选项列表与当前考生列表，避免每次操作都重复请求。
 */
const studentPageState = {
    students: [],
    subjectOptions: [],
    provinces: []
};

/**
 * 页面初始化入口。
 */
document.addEventListener("DOMContentLoaded", async () => {
    bindStudentEvents();
    await initializeStudentPage();
});

/**
 * 绑定表单与按钮事件。
 */
function bindStudentEvents() {
    const form = document.getElementById("student-form");
    const resetButton = document.getElementById("student-reset");

    form?.addEventListener("submit", async (event) => {
        event.preventDefault();
        await saveStudent();
    });

    resetButton?.addEventListener("click", () => {
        resetStudentForm();
        showToast("表单已清空。");
    });
}

/**
 * 初始化页面数据。
 *
 * 关键逻辑说明：
 * - 先加载选项，再加载考生列表，这样编辑考生时可以直接回填多选框。
 */
async function initializeStudentPage() {
    try {
        const [subjectOptions, provinceData, studentData] = await Promise.all([
            apiRequest("/api/subject_options"),
            apiRequest("/api/provinces"),
            apiRequest("/api/students")
        ]);

        studentPageState.subjectOptions = subjectOptions;
        studentPageState.provinces = provinceData.provinces || [];
        studentPageState.students = studentData.students || [];

        renderCheckboxGroup(document.getElementById("student-subject-options"), "student_subjects", studentPageState.subjectOptions, ["物理", "化学", "生物"]);
        renderCheckboxGroup(document.getElementById("student-province-options"), "student_provinces", studentPageState.provinces, []);
        renderStudentList(studentPageState.students);
    } catch (error) {
        showToast(error.message || "加载考生管理页面失败。");
    }
}

/**
 * 渲染考生列表卡片。
 *
 * 参数说明：
 * - students: 考生数组。
 */
function renderStudentList(students) {
    const container = document.getElementById("student-list");
    if (!container) {
        return;
    }

    if (!students.length) {
        container.innerHTML = `<p class="empty-text">当前还没有考生记录，请先新增。</p>`;
        return;
    }

    container.innerHTML = students.map((student, index) => `
        <article class="student-list-card">
            <div class="student-list-card-header">
                <div>
                    <h4>${displayText(student.name)} ${index === 0 ? "（当前默认）" : ""}</h4>
                    <div class="student-list-meta">
                        <span class="meta-chip">分数范围：${displayText(student.estimated_min)} - ${displayText(student.estimated_max)}</span>
                        <span class="meta-chip">中间参考分：${displayText(student.estimated_score)}</span>
                        <span class="meta-chip">选科：${student.selected_subjects.join("、")}</span>
                        <span class="meta-chip">外语：${displayText(student.language)}</span>
                        <span class="meta-chip">偏好省份：${student.preferred_provinces.join("、") || "全国范围"}</span>
                        <span class="meta-chip">最高学费：${student.max_tuition ? `${displayNumber(student.max_tuition)} 元/年` : "不限"}</span>
                    </div>
                </div>
            </div>
            <div class="student-actions">
                <button class="small-button" type="button" data-action="edit" data-student-id="${student.id}">编辑</button>
            </div>
        </article>
    `).join("");

    container.querySelectorAll("[data-action='edit']").forEach((button) => {
        button.addEventListener("click", () => {
            const targetId = Number(button.dataset.studentId);
            const student = studentPageState.students.find((item) => item.id === targetId);
            fillStudentForm(student);
        });
    });
}

/**
 * 将指定考生回填到右侧表单中，进入编辑模式。
 *
 * 参数说明：
 * - student: 需要编辑的考生对象。
 */
function fillStudentForm(student) {
    if (!student) {
        return;
    }

    setInputValue(document.getElementById("student-id"), student.id);
    setInputValue(document.getElementById("student-name"), student.name);
    setInputValue(document.getElementById("student-language"), student.language);
    setInputValue(document.getElementById("student-estimated-min"), student.estimated_min);
    setInputValue(document.getElementById("student-estimated-max"), student.estimated_max);
    setInputValue(document.getElementById("student-max-tuition"), student.max_tuition);

    renderCheckboxGroup(document.getElementById("student-subject-options"), "student_subjects", studentPageState.subjectOptions, student.selected_subjects);
    renderCheckboxGroup(document.getElementById("student-province-options"), "student_provinces", studentPageState.provinces, student.preferred_provinces);
    document.getElementById("student-form-title").textContent = `编辑考生：${student.name}`;
}

/**
 * 清空表单并恢复为新增模式。
 */
function resetStudentForm() {
    setInputValue(document.getElementById("student-id"), "");
    setInputValue(document.getElementById("student-name"), "");
    setInputValue(document.getElementById("student-language"), "");
    setInputValue(document.getElementById("student-estimated-min"), "");
    setInputValue(document.getElementById("student-estimated-max"), "");
    setInputValue(document.getElementById("student-max-tuition"), "");

    renderCheckboxGroup(document.getElementById("student-subject-options"), "student_subjects", studentPageState.subjectOptions, ["物理", "化学", "生物"]);
    renderCheckboxGroup(document.getElementById("student-province-options"), "student_provinces", studentPageState.provinces, []);
    document.getElementById("student-form-title").textContent = "新增考生";
}

/**
 * 收集表单内容，组装为后端可接收的 JSON 对象。
 */
function collectStudentPayload() {
    return {
        name: document.getElementById("student-name").value.trim(),
        language: document.getElementById("student-language").value.trim(),
        estimated_min: document.getElementById("student-estimated-min").value,
        estimated_max: document.getElementById("student-estimated-max").value,
        selected_subjects: collectCheckedValues(document.getElementById("student-subject-options")),
        preferred_provinces: collectCheckedValues(document.getElementById("student-province-options")),
        max_tuition: document.getElementById("student-max-tuition").value
    };
}

/**
 * 保存考生信息。
 *
 * 关键逻辑说明：
 * - 当隐藏字段中存在 `student-id` 时执行更新，否则执行新增。
 * - 保存成功后重新拉取列表，确保与数据库最终状态一致。
 */
async function saveStudent() {
    const studentId = document.getElementById("student-id").value;
    const payload = collectStudentPayload();
    const submitButton = document.getElementById("student-submit");

    submitButton.disabled = true;
    try {
        if (studentId) {
            await apiRequest(`/api/student/${studentId}`, {
                method: "PUT",
                body: JSON.stringify(payload)
            });
            showToast("考生信息更新成功。");
        } else {
            await apiRequest("/api/student", {
                method: "POST",
                body: JSON.stringify(payload)
            });
            showToast("考生信息新增成功。");
        }

        const studentData = await apiRequest("/api/students");
        studentPageState.students = studentData.students || [];
        renderStudentList(studentPageState.students);
        resetStudentForm();
    } catch (error) {
        showToast(error.message || "保存考生信息失败。");
    } finally {
        submitButton.disabled = false;
    }
}
