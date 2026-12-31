/**
 * ==========================================================================
 * STUDENT MANAGEMENT SYSTEM - PROFILE CONTROLLER (profile.js)
 * ==========================================================================
 */

let currentProfile = {};

document.addEventListener('DOMContentLoaded', async () => {
    if (!window.EduApi) return;
    const auth = await window.EduApi.init();
    if (!auth.authenticated || auth.role !== 'admin') return;

    await loadProfileInfo();

    const profileForm = document.getElementById('profile-form');
    const passwordForm = document.getElementById('password-form');
    const resetProfileBtn = document.getElementById('reset-profile-btn');
    const clearAllDataBtn = document.getElementById('clear-all-data-btn');
    const factoryResetBtn = document.getElementById('factory-reset-btn');

    if (profileForm) {
        profileForm.addEventListener('submit', saveProfileDetails);
    }

    if (passwordForm) {
        passwordForm.addEventListener('submit', updatePassword);
    }

    if (resetProfileBtn) {
        resetProfileBtn.addEventListener('click', async () => {
            await loadProfileInfo();
            showToast('Form reset to saved details.');
        });
    }

    if (clearAllDataBtn) {
        clearAllDataBtn.addEventListener('click', clearAllStudentData);
    }

    if (factoryResetBtn) {
        factoryResetBtn.addEventListener('click', triggerFactoryReset);
    }
});

async function loadProfileInfo() {
    currentProfile = await window.EduApi.getProfile();
    const stats = await window.EduApi.getStats();

    const adminName = currentProfile.name || "Administrator";
    const adminId = currentProfile.adminId || "";
    const adminEmail = currentProfile.email || adminId || "—";
    const adminRole = currentProfile.role || "Academic Administrator";
    const adminDept = currentProfile.department || "Computer Science & Engineering";
    const joinDate = currentProfile.joinDate || "—";

    const nameInput = document.getElementById('profile-name-input');
    const emailInput = document.getElementById('profile-email-input');
    const roleInput = document.getElementById('profile-role-input');
    const deptInput = document.getElementById('profile-department-input');

    if (nameInput) nameInput.value = adminName;
    if (emailInput) emailInput.value = adminEmail;
    if (roleInput) roleInput.value = adminRole;
    if (deptInput) deptInput.value = adminDept;

    const nameLarge = document.getElementById('profile-display-name');
    const roleLarge = document.getElementById('profile-display-role');
    const emailDisplay = document.getElementById('profile-email-display');
    const joinDateDisplay = document.getElementById('profile-join-date');
    const avatarLarge = document.getElementById('profile-avatar-large');
    const studentCountEl = document.getElementById('profile-student-count');
    const recordsCountEl = document.getElementById('profile-records-count');

    if (nameLarge) nameLarge.textContent = adminName;
    if (roleLarge) roleLarge.textContent = adminRole;
    if (emailDisplay) {
        emailDisplay.textContent = (currentProfile.email && adminId && currentProfile.email.toLowerCase() !== adminId.toLowerCase())
            ? `${adminId} (${currentProfile.email})`
            : adminEmail;
    }
    if (joinDateDisplay) joinDateDisplay.textContent = joinDate;
    if (avatarLarge) avatarLarge.textContent = adminName.charAt(0).toUpperCase();

    if (stats && stats.success) {
        if (studentCountEl) studentCountEl.textContent = stats.totalStudents || 0;
        if (recordsCountEl) recordsCountEl.textContent = stats.totalGrades || 0;
    }
}

async function saveProfileDetails(e) {
    e.preventDefault();

    const nameInput = document.getElementById('profile-name-input');
    const roleInput = document.getElementById('profile-role-input');
    const deptInput = document.getElementById('profile-department-input');
    const profileForm = document.getElementById('profile-form');

    if (!validateFormInputs(profileForm)) {
        return;
    }

    const updated = {
        ...currentProfile,
        name: nameInput.value.trim(),
        role: roleInput.value.trim(),
        department: deptInput.value.trim()
    };

    const res = await window.EduApi.saveProfile(updated);
    if (!res.success) {
        showToast(res.message || 'Failed to update profile.', true);
        return;
    }

    currentProfile = res.profile || updated;
    await loadProfileInfo();
    showToast('Profile settings updated successfully!');
}

async function updatePassword(e) {
    e.preventDefault();

    const currentPass = document.getElementById('current-password');
    const newPass = document.getElementById('new-password');
    const confirmPass = document.getElementById('confirm-password');
    const passwordForm = document.getElementById('password-form');

    if (!validateFormInputs(passwordForm)) {
        return;
    }

    if (newPass.value.length < 6) {
        showError(newPass, 'New password must be at least 6 characters.');
        return;
    }

    if (newPass.value !== confirmPass.value) {
        showError(confirmPass, 'Confirm password does not match new password.');
        return;
    }

    const res = await window.EduApi.changeAdminPassword(currentPass.value, newPass.value);
    if (!res.ok || !res.success) {
        showError(currentPass, res.message || 'Failed to update password.');
        showToast(res.message || 'Failed to update password.', true);
        return;
    }

    currentPass.value = '';
    newPass.value = '';
    confirmPass.value = '';

    showToast('Admin password updated successfully!');
}

async function clearAllStudentData() {
    const confirmation = confirm("WARNING: This will permanently delete all students, attendance sheets, results, and student accounts. This action CANNOT be undone. Are you sure?");
    if (!confirmation) return;

    const res = await window.EduApi.resetDatabase('clear_students');
    if (!res.success) {
        showToast(res.message || 'Failed to clear data.', true);
        return;
    }

    await loadProfileInfo();
    showToast('All student records, attendance sheets, grades, and student accounts have been cleared.', true);
}

async function triggerFactoryReset() {
    const confirmation = confirm("CRITICAL WARNING: This will reset the database to factory defaults and remove student accounts (your admin account remains). Do you wish to proceed?");
    if (!confirmation) return;

    const res = await window.EduApi.resetDatabase('factory_reset');
    if (!res.success) {
        showToast(res.message || 'Factory reset failed.', true);
        return;
    }

    await loadProfileInfo();
    showToast('Factory reset complete.');
}

function showToast(msg, isWarning = false) {
    const toast = document.getElementById('toast-notification');
    const toastText = document.getElementById('toast-text');
    if (!toast || !toastText) return;

    toastText.textContent = msg;
    toast.classList.remove('alert-success', 'alert-danger');
    toast.classList.add(isWarning ? 'alert-danger' : 'alert-success');
    toast.style.display = 'flex';

    setTimeout(() => {
        toast.style.display = 'none';
    }, 3500);
}
