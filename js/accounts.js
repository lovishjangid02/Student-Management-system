/**
 * ==========================================================================
 * STUDENT MANAGEMENT SYSTEM - ACCOUNTS CONTROLLER (accounts.js)
 * ==========================================================================
 */

document.addEventListener('DOMContentLoaded', async () => {
    if (!window.EduApi) return;
    const auth = await window.EduApi.init();
    if (!auth.authenticated || auth.role !== 'admin') return;

    await loadAccountsView();
});

async function loadAccountsView() {
    const data = await window.EduApi.getAdminAccounts();
    const pending = data.pending || [];
    const accounts = data.accounts || [];

    const pendingCount = document.getElementById('pending-count');
    const activeCount = document.getElementById('active-accounts-count');
    if (pendingCount) pendingCount.textContent = pending.length;
    if (activeCount) activeCount.textContent = accounts.length;

    renderPendingRegistrations(pending);
    renderActiveAccounts(accounts);
}

function renderPendingRegistrations(pending) {
    const container = document.getElementById('pending-registrations-container');
    if (!container) return;

    if (!pending.length) {
        container.innerHTML = `<p style="color: var(--text-muted); padding: 1rem 0;">No pending student registrations.</p>`;
        return;
    }

    container.innerHTML = '';

    pending.forEach((item) => {
        const sub = item.submitted || {};
        const existing = item.existingStudent;
        const rollSafe = parseInt(item.roll, 10);

        const card = document.createElement('div');
        card.className = `pending-item${item.hasConflict ? ' has-conflict' : ''}`;

        let comparisonHtml = '';
        let actionButtonsHtml = '';

        if (existing) {
            comparisonHtml = `
                <div class="compare-grid">
                    <div class="compare-box">
                        <h4>Stored Database Record</h4>
                        <p><strong>Roll No:</strong> ${window.escapeHtml(existing.roll)}</p>
                        <p><strong>Name:</strong> ${window.escapeHtml(existing.name)}</p>
                        <p><strong>Branch:</strong> ${window.escapeHtml(existing.branch)}</p>
                        <p><strong>Phone:</strong> ${window.escapeHtml(existing.phone)}</p>
                    </div>
                    <div class="compare-box">
                        <h4>Submitted Registration</h4>
                        <p><strong>Roll No:</strong> ${window.escapeHtml(sub.roll)}</p>
                        <p><strong>Name:</strong> ${window.escapeHtml(sub.name)}</p>
                        <p><strong>Branch:</strong> ${window.escapeHtml(sub.branch)}</p>
                        <p><strong>Phone:</strong> ${window.escapeHtml(sub.phone)}</p>
                    </div>
                </div>
            `;
            actionButtonsHtml = `
                <button type="button" class="btn btn-primary btn-xs approve-keep-btn" data-roll="${rollSafe}">
                    Approve (Keep Stored)
                </button>
                <button type="button" class="btn btn-secondary btn-xs approve-overwrite-btn" data-roll="${rollSafe}">
                    Approve &amp; Update Record
                </button>
                <button type="button" class="btn btn-danger btn-xs reject-btn" data-roll="${rollSafe}">
                    Reject
                </button>
            `;
        } else {
            comparisonHtml = `
                <div class="compare-box" style="margin-bottom: 1rem;">
                    <h4>Submitted Details (New Student Record)</h4>
                    <p><strong>Roll No:</strong> ${window.escapeHtml(sub.roll)} &nbsp;|&nbsp; <strong>Name:</strong> ${window.escapeHtml(sub.name)}</p>
                    <p><strong>Branch:</strong> ${window.escapeHtml(sub.branch)} &nbsp;|&nbsp; <strong>Phone:</strong> ${window.escapeHtml(sub.phone)}</p>
                </div>
            `;
            actionButtonsHtml = `
                <button type="button" class="btn btn-primary btn-xs approve-keep-btn" data-roll="${rollSafe}">
                    Approve &amp; Create Student
                </button>
                <button type="button" class="btn btn-danger btn-xs reject-btn" data-roll="${rollSafe}">
                    Reject
                </button>
            `;
        }

        const badge = item.hasConflict
            ? '<span class="conflict-badge">Existing Roll Number — Verify Details</span>'
            : '<span class="new-badge">New Roll Number</span>';

        card.innerHTML = `
            <div class="pending-header">
                <div>
                    <strong>Roll No. ${window.escapeHtml(rollSafe)}</strong> &mdash; ${window.escapeHtml(sub.name)}
                </div>
                ${badge}
            </div>
            ${comparisonHtml}
            <div class="action-buttons">
                ${actionButtonsHtml}
            </div>
        `;

        container.appendChild(card);
    });

    container.querySelectorAll('.approve-keep-btn').forEach((btn) => {
        btn.addEventListener('click', () => approveRegistration(parseInt(btn.getAttribute('data-roll'), 10), 'keep_existing'));
    });

    container.querySelectorAll('.approve-overwrite-btn').forEach((btn) => {
        btn.addEventListener('click', () => approveRegistration(parseInt(btn.getAttribute('data-roll'), 10), 'overwrite'));
    });

    container.querySelectorAll('.reject-btn').forEach((btn) => {
        btn.addEventListener('click', () => rejectRegistration(parseInt(btn.getAttribute('data-roll'), 10)));
    });
}

function renderActiveAccounts(accounts) {
    const body = document.getElementById('active-accounts-body');
    if (!body) return;

    if (!accounts.length) {
        body.innerHTML = `
            <tr>
                <td colspan="5" class="text-center" style="color: var(--text-muted); padding: 2rem;">
                    No active student accounts yet.
                </td>
            </tr>
        `;
        return;
    }

    body.innerHTML = '';
    accounts.forEach((acc) => {
        const rollSafe = parseInt(acc.roll, 10);
        const row = document.createElement('tr');
        row.innerHTML = `
            <td><strong>${window.escapeHtml(rollSafe)}</strong></td>
            <td>${window.escapeHtml(acc.name)}</td>
            <td><span class="badge-branch">${window.escapeHtml(acc.branch)}</span></td>
            <td>${window.escapeHtml(acc.phone)}</td>
            <td class="text-right">
                <div class="action-buttons" style="justify-content: flex-end;">
                    <button type="button" class="btn btn-secondary btn-xs reset-pw-btn" data-roll="${rollSafe}">
                        Reset Password
                    </button>
                    <button type="button" class="btn btn-danger btn-xs remove-acc-btn" data-roll="${rollSafe}">
                        Remove Account
                    </button>
                </div>
            </td>
        `;
        body.appendChild(row);
    });

    body.querySelectorAll('.reset-pw-btn').forEach((btn) => {
        btn.addEventListener('click', () => resetAccountPassword(parseInt(btn.getAttribute('data-roll'), 10)));
    });

    body.querySelectorAll('.remove-acc-btn').forEach((btn) => {
        btn.addEventListener('click', () => removeAccount(parseInt(btn.getAttribute('data-roll'), 10)));
    });
}

async function approveRegistration(roll, mode) {
    const res = await window.EduApi.approvePendingAccount(roll, mode);
    if (!res.success) {
        showToast(res.message || 'Failed to approve registration.', true);
        return;
    }
    showToast(res.message || `Approved Roll No. ${roll}.`);
    await loadAccountsView();
}

async function rejectRegistration(roll) {
    if (!confirm(`Reject pending registration for Roll No. ${roll}?`)) return;
    const res = await window.EduApi.rejectPendingAccount(roll);
    if (!res.success) {
        showToast(res.message || 'Failed to reject registration.', true);
        return;
    }
    showToast(res.message || `Rejected Roll No. ${roll}.`);
    await loadAccountsView();
}

async function resetAccountPassword(roll) {
    const newPassword = prompt(`Enter a new password for Roll No. ${roll} (minimum 6 characters):`);
    if (newPassword === null) return;
    if (newPassword.length < 6) {
        showToast('Password must be at least 6 characters.', true);
        return;
    }
    const res = await window.EduApi.resetStudentPassword(roll, newPassword);
    if (!res.success) {
        showToast(res.message || 'Failed to reset password.', true);
        return;
    }
    showToast(res.message || `Password reset for Roll No. ${roll}.`);
}

async function removeAccount(roll) {
    if (!confirm(`Remove login account for Roll No. ${roll}? Their academic record will remain unless deleted from Students List.`)) return;
    const res = await window.EduApi.deleteStudentAccount(roll);
    if (!res.success) {
        showToast(res.message || 'Failed to remove account.', true);
        return;
    }
    showToast(res.message || `Account removed for Roll No. ${roll}.`);
    await loadAccountsView();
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
