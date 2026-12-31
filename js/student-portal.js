/**
 * ==========================================================================
 * STUDENT MANAGEMENT SYSTEM - STUDENT PORTAL CONTROLLER (student-portal.js)
 * ==========================================================================
 */

document.addEventListener('DOMContentLoaded', async () => {
    if (!window.EduApi) return;
    const auth = await window.EduApi.init();
    if (!auth.authenticated || auth.role !== 'student') return;

    await loadMyPortalData();

    const passwordForm = document.getElementById('student-password-form');
    if (passwordForm) {
        passwordForm.addEventListener('submit', handlePasswordChange);
        passwordForm.querySelectorAll('input').forEach((inp) => {
            inp.addEventListener('input', () => clearError(inp));
        });
    }
});

function gradeBadgeHtml(grade) {
    const map = {
        'O': 'grade-o',
        'A+': 'grade-a-plus',
        'A': 'grade-a',
        'B+': 'grade-b-plus',
        'B': 'grade-b',
        'C': 'grade-c',
        'F': 'grade-f'
    };
    const cls = map[grade] || 'grade-b';
    return `<span class="grade-badge ${cls}">${window.escapeHtml(grade)}</span>`;
}

async function loadMyPortalData() {
    const res = await window.EduApi.getMyStudentData();
    if (!res.ok || !res.success || !res.student) {
        showToast(res.message || 'Unable to load your student record.', true);
        return;
    }

    const s = res.student;
    const attSummary = res.attendanceSummary || {};
    const resSummary = res.resultsSummary || {};

    document.getElementById('stu-stat-roll').textContent = s.roll;
    document.getElementById('stu-stat-attendance').textContent = `${attSummary.percentage || 0}%`;
    document.getElementById('stu-stat-subjects').textContent = resSummary.subjectsCount || 0;
    document.getElementById('stu-stat-average').textContent =
        resSummary.average !== null && resSummary.average !== undefined ? `${resSummary.average}%` : '—';

    document.getElementById('stu-detail-name').textContent = s.name || '—';
    document.getElementById('stu-detail-roll').textContent = s.roll || '—';
    document.getElementById('stu-detail-branch').textContent = s.branch || '—';
    document.getElementById('stu-detail-phone').textContent = s.phone || '—';

    const countsEl = document.getElementById('stu-att-counts');
    if (countsEl) {
        countsEl.textContent = `${attSummary.present || 0} present / ${attSummary.total || 0} classes`;
    }

    renderResultsTable(res.results || []);
    renderSubjectAttendance(res.subjectAttendance || []);
    renderAttendanceLog(res.attendanceRecords || []);
}

function renderResultsTable(results) {
    const body = document.getElementById('stu-results-body');
    if (!body) return;

    if (!results.length) {
        body.innerHTML = `
            <tr>
                <td colspan="3" class="text-center" style="color: var(--text-muted); padding: 2rem;">
                    No exam marks recorded yet.
                </td>
            </tr>
        `;
        return;
    }

    body.innerHTML = '';
    results.forEach((item) => {
        const row = document.createElement('tr');
        row.innerHTML = `
            <td>${window.escapeHtml(item.subject)}</td>
            <td style="text-align:center;"><strong>${window.escapeHtml(item.marks)}</strong></td>
            <td style="text-align:center;">${gradeBadgeHtml(item.grade)}</td>
        `;
        body.appendChild(row);
    });
}

function renderSubjectAttendance(subjects) {
    const body = document.getElementById('stu-subject-att-body');
    if (!body) return;

    if (!subjects.length) {
        body.innerHTML = `
            <tr>
                <td colspan="5" class="text-center" style="color: var(--text-muted); padding: 2rem;">
                    No subject attendance recorded yet.
                </td>
            </tr>
        `;
        return;
    }

    body.innerHTML = '';
    subjects.forEach((item) => {
        const row = document.createElement('tr');
        row.innerHTML = `
            <td>${window.escapeHtml(item.subject)}</td>
            <td style="text-align:center;">${window.escapeHtml(item.present)}</td>
            <td style="text-align:center;">${window.escapeHtml(item.absent)}</td>
            <td style="text-align:center;">${window.escapeHtml(item.late)}</td>
            <td style="text-align:center;"><strong>${window.escapeHtml(item.percentage)}%</strong></td>
        `;
        body.appendChild(row);
    });
}

function renderAttendanceLog(records) {
    const body = document.getElementById('stu-att-log-body');
    if (!body) return;

    if (!records.length) {
        body.innerHTML = `
            <tr>
                <td colspan="3" class="text-center" style="color: var(--text-muted); padding: 2rem;">
                    No attendance logs recorded yet.
                </td>
            </tr>
        `;
        return;
    }

    body.innerHTML = '';
    records.forEach((item) => {
        const statusCls = item.status === 'present' ? 'status-present' : (item.status === 'late' ? 'status-late' : 'status-absent');
        const row = document.createElement('tr');
        row.innerHTML = `
            <td>${window.escapeHtml(item.date)}</td>
            <td>${window.escapeHtml(item.subject)}</td>
            <td style="text-align:center;"><span class="status-pill ${statusCls}">${window.escapeHtml(item.status)}</span></td>
        `;
        body.appendChild(row);
    });
}

async function handlePasswordChange(e) {
    e.preventDefault();
    const form = e.target;
    if (!validateFormInputs(form)) return;

    const currentPass = document.getElementById('stu-current-password');
    const newPass = document.getElementById('stu-new-password');
    const confirmPass = document.getElementById('stu-confirm-password');

    if (newPass.value.length < 6) {
        showError(newPass, 'New password must be at least 6 characters.');
        return;
    }
    if (newPass.value !== confirmPass.value) {
        showError(confirmPass, 'Passwords do not match.');
        return;
    }

    const res = await window.EduApi.changeStudentPassword(currentPass.value, newPass.value);
    if (!res.ok || !res.success) {
        showError(currentPass, res.message || 'Unable to update password.');
        showToast(res.message || 'Unable to update password.', true);
        return;
    }

    form.reset();
    showToast('Password updated successfully!');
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
