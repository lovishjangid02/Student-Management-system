/**
 * ==========================================================================
 * STUDENT MANAGEMENT SYSTEM - STUDENTS CONTROLLER (students.js)
 * ==========================================================================
 */

let studentsList = [];

document.addEventListener('DOMContentLoaded', async () => {
    if (!window.EduApi) return;
    const auth = await window.EduApi.init();
    if (!auth.authenticated || auth.role !== 'admin') return;

    const tableBody = document.getElementById('students-table-body');
    const addForm = document.getElementById('add-student-form');
    const editForm = document.getElementById('edit-student-form');

    if (tableBody) {
        studentsList = await window.EduApi.getStudents();
        populateBranchFilter(studentsList);
        renderStudentsTable(studentsList);

        const searchInput = document.getElementById('search-input');
        const branchFilter = document.getElementById('branch-filter');
        if (searchInput && branchFilter) {
            searchInput.addEventListener('input', applyFilters);
            branchFilter.addEventListener('change', applyFilters);
        }

        checkQueryStringNotifications();
    } else if (addForm) {
        initializeAddStudentPage(addForm);
    } else if (editForm) {
        initializeEditStudentPage(editForm);
    }
});

function populateBranchFilter(list) {
    const filterEl = document.getElementById('branch-filter');
    if (!filterEl) return;

    filterEl.innerHTML = '<option value="all">All Branches</option>';
    const uniqueBranches = [...new Set(list.map(s => (s.branch || "").trim()))].filter(Boolean).sort();

    uniqueBranches.forEach(branch => {
        const option = document.createElement('option');
        option.value = branch.toLowerCase();
        option.textContent = branch;
        filterEl.appendChild(option);
    });
}

function applyFilters() {
    const searchInput = document.getElementById('search-input');
    const branchFilter = document.getElementById('branch-filter');
    const query = searchInput ? searchInput.value.toLowerCase().trim() : '';
    const selectedBranch = branchFilter ? branchFilter.value : 'all';

    const filtered = studentsList.filter(student => {
        const nameMatch = (student.name || "").toLowerCase().includes(query);
        const rollMatch = (student.roll || "").toString().includes(query);
        const matchesSearch = nameMatch || rollMatch;
        const matchesBranch = selectedBranch === 'all' ||
            (student.branch || "").toLowerCase().trim() === selectedBranch;
        return matchesSearch && matchesBranch;
    });

    renderStudentsTable(filtered);
}

function renderStudentsTable(list) {
    const tableBody = document.getElementById('students-table-body');
    if (!tableBody) return;

    if (!list || list.length === 0) {
        tableBody.innerHTML = `
            <tr>
                <td colspan="5" class="text-center" style="color: var(--text-muted); padding: 3rem;">
                    No student records found matching your filters.
                </td>
            </tr>
        `;
        return;
    }

    tableBody.innerHTML = '';

    list.forEach(student => {
        const rollSafe = parseInt(student.roll, 10);
        const row = document.createElement('tr');
        row.innerHTML = `
            <td><strong>${window.escapeHtml(rollSafe)}</strong></td>
            <td>${window.escapeHtml(student.name)}</td>
            <td><span class="badge-branch">${window.escapeHtml(student.branch)}</span></td>
            <td>${window.escapeHtml(student.phone)}</td>
            <td class="text-right">
                <div class="action-buttons" style="justify-content: flex-end;">
                    <a href="./edit-student.html?roll=${encodeURIComponent(rollSafe)}" class="btn btn-secondary btn-xs">
                        Edit
                    </a>
                    <button type="button" class="btn btn-danger btn-xs delete-student-btn" data-roll="${rollSafe}">
                        Delete
                    </button>
                </div>
            </td>
        `;
        tableBody.appendChild(row);
    });

    tableBody.querySelectorAll('.delete-student-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const rollNum = parseInt(btn.getAttribute('data-roll'), 10);
            deleteStudent(rollNum);
        });
    });
}

async function deleteStudent(rollNum) {
    const isConfirmed = confirm(`Are you sure you want to delete student with Roll No. ${rollNum}? This will also delete their login account.`);
    if (!isConfirmed) return;

    const res = await window.EduApi.deleteStudent(rollNum);
    if (!res.success) {
        showToast(res.message || 'Failed to delete student.', true);
        return;
    }

    studentsList = await window.EduApi.getStudents();
    populateBranchFilter(studentsList);
    applyFilters();
    showToast(`Student with Roll No. ${rollNum} deleted successfully.`);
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

function checkQueryStringNotifications() {
    const urlParams = new URLSearchParams(window.location.search);
    const successAction = urlParams.get('success');

    if (successAction === 'added') {
        showToast("Student profile registered successfully.");
    } else if (successAction === 'edited') {
        showToast("Student details updated successfully.");
    }
}

function initializeAddStudentPage(form) {
    form.addEventListener('submit', async (event) => {
        event.preventDefault();

        const isValid = validateFormInputs(form);
        if (!isValid) return;

        const rollInput = document.getElementById('roll');
        const nameInput = document.getElementById('name');
        const branchInput = document.getElementById('branch');
        const phoneInput = document.getElementById('phone');

        const newStudent = {
            roll: parseInt(rollInput.value.trim(), 10),
            name: nameInput.value.trim(),
            branch: branchInput.value.trim(),
            phone: parseInt(phoneInput.value.trim(), 10)
        };

        const res = await window.EduApi.addStudent(newStudent);
        if (!res.success) {
            showError(rollInput, res.message || "Failed to register student.");
            return;
        }

        window.location.href = './students.html?success=added';
    });

    form.querySelectorAll('input').forEach(input => {
        input.addEventListener('input', () => clearError(input));
    });
}

async function initializeEditStudentPage(form) {
    const urlParams = new URLSearchParams(window.location.search);
    const rollParam = parseInt(urlParams.get('roll'), 10);

    const student = await window.EduApi.getStudent(rollParam);
    if (!student) {
        alert("Student profile not found in directory.");
        window.location.href = './students.html';
        return;
    }

    const rollInput = document.getElementById('roll');
    const nameInput = document.getElementById('name');
    const branchInput = document.getElementById('branch');
    const phoneInput = document.getElementById('phone');

    rollInput.value = student.roll;
    nameInput.value = student.name;
    branchInput.value = student.branch;
    phoneInput.value = student.phone;

    form.addEventListener('submit', async (event) => {
        event.preventDefault();

        const isValid = validateFormInputs(form);
        if (!isValid) return;

        const updatedData = {
            name: nameInput.value.trim(),
            branch: branchInput.value.trim(),
            phone: parseInt(phoneInput.value.trim(), 10)
        };

        const res = await window.EduApi.updateStudent(rollParam, updatedData);
        if (!res.success) {
            alert(res.message || "Failed to update student details.");
            return;
        }

        window.location.href = './students.html?success=edited';
    });

    form.querySelectorAll('input').forEach(input => {
        input.addEventListener('input', () => clearError(input));
    });
}
