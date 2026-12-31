/**
 * ==========================================================================
 * STUDENT MANAGEMENT SYSTEM - RESULTS CONTROLLER (results.js)
 * ==========================================================================
 */

let studentsList = [];
let resultsDB = {};

document.addEventListener('DOMContentLoaded', async () => {
    if (!window.EduApi) return;
    const auth = await window.EduApi.init();
    if (!auth.authenticated || auth.role !== 'admin') return;

    studentsList = await window.EduApi.getStudents();
    resultsDB = await window.EduApi.getResults();

    const subjectSelect = document.getElementById('result-subject-select');
    const saveBtn = document.getElementById('save-results-btn');

    if (subjectSelect) {
        subjectSelect.addEventListener('change', renderResultsTable);
    }

    if (saveBtn) {
        saveBtn.addEventListener('click', saveResults);
    }

    updateSummaryStats();
});

function getGrade(marks) {
    if (marks === null || marks === undefined || marks === '') return '—';
    const m = parseInt(marks, 10);
    if (isNaN(m)) return '—';

    if (m >= 90) return '<span class="grade-badge grade-o">O</span>';
    if (m >= 80) return '<span class="grade-badge grade-a-plus">A+</span>';
    if (m >= 70) return '<span class="grade-badge grade-a">A</span>';
    if (m >= 60) return '<span class="grade-badge grade-b-plus">B+</span>';
    if (m >= 50) return '<span class="grade-badge grade-b">B</span>';
    if (m >= 40) return '<span class="grade-badge grade-c">C</span>';
    return '<span class="grade-badge grade-f">F</span>';
}

function renderResultsTable() {
    const tableBody = document.getElementById('results-table-body');
    const subjectSelect = document.getElementById('result-subject-select');

    if (!tableBody || !subjectSelect) return;

    const selectedSubject = subjectSelect.value;

    if (!selectedSubject) {
        tableBody.innerHTML = `
            <tr>
                <td colspan="5" class="text-center" style="color: var(--text-muted); padding: 3rem;">
                    Please select a subject to load the results grid.
                </td>
            </tr>
        `;
        updateSummaryStats();
        return;
    }

    if (!studentsList || studentsList.length === 0) {
        tableBody.innerHTML = `
            <tr>
                <td colspan="5" class="text-center" style="color: var(--text-muted); padding: 3rem;">
                    No students registered. <a href="./add-student.html" style="color: var(--primary); font-weight:600;">Add students first</a>.
                </td>
            </tr>
        `;
        updateSummaryStats();
        return;
    }

    const savedMarks = resultsDB[selectedSubject] || {};
    tableBody.innerHTML = '';

    studentsList.forEach(student => {
        const rollSafe = parseInt(student.roll, 10);
        const savedMark = savedMarks[rollSafe];
        const markValue = (savedMark !== undefined && savedMark !== null) ? savedMark : '';

        const row = document.createElement('tr');
        row.innerHTML = `
            <td><strong>${window.escapeHtml(rollSafe)}</strong></td>
            <td>${window.escapeHtml(student.name)}</td>
            <td><span class="badge-branch">${window.escapeHtml(student.branch)}</span></td>
            <td style="text-align:center;">
                <input type="number" class="marks-input form-control"
                    id="marks-${rollSafe}"
                    data-roll="${rollSafe}"
                    min="0" max="100"
                    placeholder="0-100"
                    value="${window.escapeHtml(markValue)}"
                    style="max-width: 120px; text-align: center; margin: 0 auto; display: block;"
                />
            </td>
            <td style="text-align:center;" class="grade-cell" id="grade-${rollSafe}">
                ${getGrade(markValue)}
            </td>
        `;

        tableBody.appendChild(row);
    });

    const allInputs = tableBody.querySelectorAll('.marks-input');
    allInputs.forEach(input => {
        input.addEventListener('input', () => {
            let val = parseInt(input.value, 10);
            if (val > 100) { input.value = 100; val = 100; }
            if (val < 0) { input.value = 0; val = 0; }

            const roll = input.getAttribute('data-roll');
            const gradeCell = document.getElementById(`grade-${roll}`);
            if (gradeCell) {
                gradeCell.innerHTML = getGrade(input.value);
            }

            updateSummaryStats();
        });
    });

    updateSummaryStats();
}

async function saveResults() {
    const subjectSelect = document.getElementById('result-subject-select');
    const selectedSubject = subjectSelect ? subjectSelect.value : '';

    if (!selectedSubject) {
        showToast('Please select a subject before saving.', true);
        return;
    }

    if (!studentsList || studentsList.length === 0) {
        showToast('No students registered to save results for.', true);
        return;
    }

    const marksRecord = {};
    let hasErrors = false;

    studentsList.forEach(student => {
        const input = document.getElementById(`marks-${student.roll}`);
        if (input && input.value !== '') {
            const val = parseInt(input.value, 10);
            if (isNaN(val) || val < 0 || val > 100) {
                hasErrors = true;
            } else {
                marksRecord[student.roll] = val;
            }
        }
    });

    if (hasErrors) {
        showToast('Some marks are invalid. Please enter values between 0 and 100.', true);
        return;
    }

    const res = await window.EduApi.saveResults(selectedSubject, marksRecord);
    if (!res.success) {
        showToast(res.message || 'Failed to save results.', true);
        return;
    }

    resultsDB[selectedSubject] = marksRecord;
    showToast(`Results saved for "${selectedSubject}" successfully.`);
}

function updateSummaryStats() {
    const totalEl = document.getElementById('res-stat-total');
    const avgEl = document.getElementById('res-stat-average');
    const highEl = document.getElementById('res-stat-highest');
    const lowEl = document.getElementById('res-stat-lowest');

    if (totalEl) totalEl.textContent = studentsList.length;

    const allInputs = document.querySelectorAll('#results-table-body .marks-input');
    const marks = [];

    allInputs.forEach(input => {
        if (input.value !== '') {
            const val = parseInt(input.value, 10);
            if (!isNaN(val) && val >= 0 && val <= 100) {
                marks.push(val);
            }
        }
    });

    if (marks.length === 0) {
        if (avgEl) avgEl.textContent = '—';
        if (highEl) highEl.textContent = '—';
        if (lowEl) lowEl.textContent = '—';
        return;
    }

    const sum = marks.reduce((a, b) => a + b, 0);
    const avg = (sum / marks.length).toFixed(1);
    const highest = Math.max(...marks);
    const lowest = Math.min(...marks);

    if (avgEl) avgEl.textContent = avg + '%';
    if (highEl) highEl.textContent = highest;
    if (lowEl) lowEl.textContent = lowest;
}

function showToast(msg, isError = false) {
    const toast = document.getElementById('toast-notification');
    const toastText = document.getElementById('toast-text');
    if (!toast || !toastText) return;

    toastText.textContent = msg;
    toast.classList.remove('alert-success', 'alert-danger');
    toast.classList.add(isError ? 'alert-danger' : 'alert-success');
    toast.style.display = 'flex';

    setTimeout(() => {
        toast.style.display = 'none';
    }, 3500);
}
