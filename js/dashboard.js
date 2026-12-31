/**
 * ==========================================================================
 * STUDENT MANAGEMENT SYSTEM - DASHBOARD CONTROLLER (dashboard.js)
 * ==========================================================================
 * Fetches real backend datasets, animates KPI count-ups, renders 4 themed
 * Chart.js charts (with empty states), and updates live on theme changes.
 */

const dashboardCharts = {};
let cachedDashboardData = null;

document.addEventListener('DOMContentLoaded', async () => {
    if (!window.EduApi) return;
    const auth = await window.EduApi.init();
    if (!auth.authenticated || auth.role !== 'admin') return;

    const [backendStats, students, attendance, results] = await Promise.all([
        window.EduApi.getStats(),
        window.EduApi.getStudents(),
        window.EduApi.getAttendance(),
        window.EduApi.getResults()
    ]);

    if (!backendStats || !backendStats.success) return;

    cachedDashboardData = {
        stats: backendStats,
        students: Array.isArray(students) ? students : [],
        attendance: attendance || {},
        results: results || {}
    };

    animateMetricValue('stat-total-students', 0, backendStats.totalStudents || 0, 380);
    animateMetricValue('stat-active-branches', 0, backendStats.totalBranches || 0, 380);
    animateMetricValue('stat-grades-count', 0, backendStats.totalGrades || 0, 380);
    animateMetricPercent('stat-attendance-rate', 0, backendStats.attendanceRate || 0, 380);

    renderRecentStudents(backendStats.recentStudents || []);
    renderAllDashboardCharts();

    window.addEventListener('themechange', () => {
        if (cachedDashboardData) {
            renderAllDashboardCharts();
        }
    });
});

function isReducedMotion() {
    return Boolean(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
}

function animateMetricValue(id, start, end, duration) {
    const obj = document.getElementById(id);
    if (!obj) return;
    if (end === 0 || isReducedMotion()) {
        obj.textContent = String(end);
        return;
    }

    let startTimestamp = null;
    const step = (timestamp) => {
        if (!startTimestamp) startTimestamp = timestamp;
        const progress = Math.min((timestamp - startTimestamp) / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        obj.textContent = String(Math.round(start + (end - start) * eased));
        if (progress < 1) {
            window.requestAnimationFrame(step);
        }
    };
    window.requestAnimationFrame(step);
}

function animateMetricPercent(id, start, end, duration) {
    const obj = document.getElementById(id);
    if (!obj) return;
    if (end === 0 || isReducedMotion()) {
        obj.textContent = `${end}%`;
        return;
    }

    let startTimestamp = null;
    const step = (timestamp) => {
        if (!startTimestamp) startTimestamp = timestamp;
        const progress = Math.min((timestamp - startTimestamp) / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        obj.textContent = `${Math.round(start + (end - start) * eased)}%`;
        if (progress < 1) {
            window.requestAnimationFrame(step);
        }
    };
    window.requestAnimationFrame(step);
}

function renderRecentStudents(studentsList) {
    const tableBody = document.getElementById('recent-students-table-body');
    if (!tableBody) return;

    if (!studentsList || studentsList.length === 0) {
        tableBody.innerHTML = `
            <tr>
                <td colspan="4" class="text-center" style="color: var(--text-muted); padding: 2rem;">
                    No students registered yet. Add a student to see recent records here.
                </td>
            </tr>
        `;
        return;
    }

    tableBody.innerHTML = '';
    const recentList = studentsList.slice(-4).reverse();

    recentList.forEach(student => {
        const row = document.createElement('tr');
        row.innerHTML = `
            <td><strong>${window.escapeHtml(student.roll)}</strong></td>
            <td>${window.escapeHtml(student.name)}</td>
            <td><span class="badge-branch">${window.escapeHtml(student.branch)}</span></td>
            <td>${window.escapeHtml(student.phone)}</td>
        `;
        tableBody.appendChild(row);
    });
}

function getThemeChartPalette() {
    const styles = getComputedStyle(document.documentElement);
    return {
        textMain: styles.getPropertyValue('--text-main').trim() || '#141A2E',
        textMuted: styles.getPropertyValue('--text-muted').trim() || '#56607A',
        gridColor: styles.getPropertyValue('--chart-grid').trim() || 'rgba(20, 26, 46, 0.08)',
        tooltipBg: styles.getPropertyValue('--chart-tooltip-bg').trim() || 'rgba(20, 26, 46, 0.94)',
        tooltipText: styles.getPropertyValue('--chart-tooltip-text').trim() || '#FFFFFF',
        surfaceColor: styles.getPropertyValue('--surface-color').trim() || '#FFFFFF',
        primary: '#7C3AED',
        cyan: '#06B6D4',
        success: '#10B981',
        warning: '#F59E0B',
        danger: '#F43F5E',
        indigo: '#6366F1',
        pink: '#EC4899'
    };
}

function destroyChartIfExists(key) {
    if (dashboardCharts[key]) {
        dashboardCharts[key].destroy();
        delete dashboardCharts[key];
    }
}

function renderEmptyChartState(wrapEl, message) {
    wrapEl.innerHTML = `
        <div class="chart-empty-state">
            <div class="chart-empty-icon">
                <svg class="svg-icon" viewBox="0 0 24 24">
                    <line x1="18" y1="20" x2="18" y2="10"></line>
                    <line x1="12" y1="20" x2="12" y2="4"></line>
                    <line x1="6" y1="20" x2="6" y2="14"></line>
                </svg>
            </div>
            <p>${window.escapeHtml(message)}</p>
        </div>
    `;
}

function prepareCanvas(wrapId, canvasId) {
    const wrapEl = document.getElementById(wrapId);
    if (!wrapEl) return null;
    wrapEl.innerHTML = `<canvas id="${canvasId}"></canvas>`;
    return document.getElementById(canvasId);
}

function baseChartOptions(palette) {
    const animDuration = isReducedMotion() ? 0 : 380;
    return {
        responsive: true,
        maintainAspectRatio: false,
        animation: {
            duration: animDuration
        },
        plugins: {
            legend: {
                labels: {
                    color: palette.textMain,
                    font: { family: 'Inter, sans-serif', size: 12, weight: '600' },
                    usePointStyle: true,
                    padding: 14
                }
            },
            tooltip: {
                backgroundColor: palette.tooltipBg,
                titleColor: palette.tooltipText,
                bodyColor: palette.tooltipText,
                padding: 10,
                cornerRadius: 8
            }
        }
    };
}

function renderAllDashboardCharts() {
    if (!cachedDashboardData) return;

    if (typeof window.Chart === 'undefined') {
        ['branch-chart-wrap', 'attendance-chart-wrap', 'subject-marks-chart-wrap', 'grade-dist-chart-wrap'].forEach((id) => {
            const el = document.getElementById(id);
            if (el) renderEmptyChartState(el, 'Chart library unavailable offline.');
        });
        return;
    }

    const palette = getThemeChartPalette();
    renderBranchDoughnut(cachedDashboardData.students, palette);
    renderAttendanceLine(cachedDashboardData.attendance, palette);
    renderSubjectMarksBar(cachedDashboardData.results, palette);
    renderGradeDistributionBar(cachedDashboardData.results, palette);
}

function renderBranchDoughnut(students, palette) {
    destroyChartIfExists('branch');
    const wrapEl = document.getElementById('branch-chart-wrap');
    if (!wrapEl) return;

    const counts = {};
    students.forEach((s) => {
        const raw = (s.branch || '').trim();
        if (!raw) return;
        const key = raw.toLowerCase();
        if (!counts[key]) {
            counts[key] = { label: raw, count: 0 };
        }
        counts[key].count += 1;
    });

    const entries = Object.values(counts);
    if (!entries.length) {
        renderEmptyChartState(wrapEl, 'No branch data yet. Add students to see branch distribution.');
        return;
    }

    const canvas = prepareCanvas('branch-chart-wrap', 'branch-chart-canvas');
    const colors = [palette.primary, palette.cyan, palette.success, palette.warning, palette.danger, palette.indigo, palette.pink];

    const opts = baseChartOptions(palette);
    opts.cutout = '64%';
    opts.plugins.legend.position = 'bottom';

    dashboardCharts.branch = new window.Chart(canvas, {
        type: 'doughnut',
        data: {
            labels: entries.map((e) => e.label),
            datasets: [{
                data: entries.map((e) => e.count),
                backgroundColor: entries.map((_, idx) => colors[idx % colors.length]),
                borderColor: palette.surfaceColor,
                borderWidth: 2,
                hoverOffset: 6
            }]
        },
        options: opts
    });
}

function renderAttendanceLine(attendance, palette) {
    destroyChartIfExists('attendance');
    const wrapEl = document.getElementById('attendance-chart-wrap');
    if (!wrapEl) return;

    const dates = Object.keys(attendance || {}).sort();
    const series = [];

    dates.forEach((dateStr) => {
        const daily = attendance[dateStr];
        if (!daily || typeof daily !== 'object') return;
        let total = 0;
        let present = 0;

        Object.values(daily).forEach((val) => {
            if (val && typeof val === 'object') {
                Object.values(val).forEach((status) => {
                    total += 1;
                    if (status === 'present') present += 1;
                });
            } else {
                total += 1;
                if (val === 'present') present += 1;
            }
        });

        if (total > 0) {
            series.push({ date: dateStr, rate: Math.round((present / total) * 100) });
        }
    });

    if (!series.length) {
        renderEmptyChartState(wrapEl, 'No attendance records yet. Mark attendance to view trends by date.');
        return;
    }

    const canvas = prepareCanvas('attendance-chart-wrap', 'attendance-chart-canvas');
    const ctx = canvas.getContext('2d');
    const fillGrad = ctx.createLinearGradient(0, 0, 0, 240);
    fillGrad.addColorStop(0, 'rgba(6, 182, 212, 0.35)');
    fillGrad.addColorStop(1, 'rgba(124, 58, 237, 0.02)');

    const opts = baseChartOptions(palette);
    opts.plugins.legend.display = false;
    opts.scales = {
        x: {
            ticks: { color: palette.textMuted },
            grid: { color: palette.gridColor }
        },
        y: {
            min: 0,
            max: 100,
            ticks: {
                color: palette.textMuted,
                callback: (v) => `${v}%`
            },
            grid: { color: palette.gridColor }
        }
    };

    dashboardCharts.attendance = new window.Chart(canvas, {
        type: 'line',
        data: {
            labels: series.map((d) => d.date),
            datasets: [{
                label: 'Attendance %',
                data: series.map((d) => d.rate),
                borderColor: palette.cyan,
                backgroundColor: fillGrad,
                fill: true,
                tension: 0.35,
                borderWidth: 3,
                pointBackgroundColor: palette.primary,
                pointBorderColor: palette.surfaceColor,
                pointBorderWidth: 2,
                pointRadius: 4,
                pointHoverRadius: 6
            }]
        },
        options: opts
    });
}

function renderSubjectMarksBar(results, palette) {
    destroyChartIfExists('subjectMarks');
    const wrapEl = document.getElementById('subject-marks-chart-wrap');
    if (!wrapEl) return;

    const subjects = [];
    if (results && typeof results === 'object' && !Array.isArray(results)) {
        Object.keys(results).sort().forEach((subj) => {
            const marksMap = results[subj];
            if (!marksMap || typeof marksMap !== 'object') return;
            const vals = Object.values(marksMap)
                .map((v) => Number(v))
                .filter((v) => !Number.isNaN(v));
            if (vals.length > 0) {
                const avg = Number((vals.reduce((a, b) => a + b, 0) / vals.length).toFixed(1));
                subjects.push({ subject: subj, average: avg });
            }
        });
    }

    if (!subjects.length) {
        renderEmptyChartState(wrapEl, 'No exam marks recorded yet. Save results to view subject averages.');
        return;
    }

    const canvas = prepareCanvas('subject-marks-chart-wrap', 'subject-marks-chart-canvas');
    const ctx = canvas.getContext('2d');
    const barGrad = ctx.createLinearGradient(0, 0, 0, 240);
    barGrad.addColorStop(0, palette.primary);
    barGrad.addColorStop(1, palette.cyan);

    const opts = baseChartOptions(palette);
    opts.plugins.legend.display = false;
    opts.scales = {
        x: {
            ticks: { color: palette.textMuted, maxRotation: 25, minRotation: 0 },
            grid: { display: false }
        },
        y: {
            min: 0,
            max: 100,
            ticks: { color: palette.textMuted },
            grid: { color: palette.gridColor }
        }
    };

    dashboardCharts.subjectMarks = new window.Chart(canvas, {
        type: 'bar',
        data: {
            labels: subjects.map((s) => s.subject.length > 18 ? `${s.subject.slice(0, 16)}…` : s.subject),
            datasets: [{
                label: 'Average Marks',
                data: subjects.map((s) => s.average),
                backgroundColor: barGrad,
                borderRadius: 8,
                maxBarThickness: 44
            }]
        },
        options: opts
    });
}

function renderGradeDistributionBar(results, palette) {
    destroyChartIfExists('gradeDist');
    const wrapEl = document.getElementById('grade-dist-chart-wrap');
    if (!wrapEl) return;

    const buckets = { 'O': 0, 'A+': 0, 'A': 0, 'B+': 0, 'B': 0, 'C': 0, 'F': 0 };
    let totalMarks = 0;

    if (results && typeof results === 'object' && !Array.isArray(results)) {
        Object.values(results).forEach((marksMap) => {
            if (!marksMap || typeof marksMap !== 'object') return;
            Object.values(marksMap).forEach((raw) => {
                const m = Number(raw);
                if (Number.isNaN(m)) return;
                totalMarks += 1;
                if (m >= 90) buckets['O'] += 1;
                else if (m >= 80) buckets['A+'] += 1;
                else if (m >= 70) buckets['A'] += 1;
                else if (m >= 60) buckets['B+'] += 1;
                else if (m >= 50) buckets['B'] += 1;
                else if (m >= 40) buckets['C'] += 1;
                else buckets['F'] += 1;
            });
        });
    }

    if (totalMarks === 0) {
        renderEmptyChartState(wrapEl, 'No grades recorded yet. Enter student marks to see grade distribution.');
        return;
    }

    const canvas = prepareCanvas('grade-dist-chart-wrap', 'grade-dist-chart-canvas');
    const labels = Object.keys(buckets);
    const gradeColors = [
        palette.success,
        palette.cyan,
        palette.primary,
        palette.indigo,
        palette.warning,
        '#FB923C',
        palette.danger
    ];

    const opts = baseChartOptions(palette);
    opts.plugins.legend.display = false;
    opts.scales = {
        x: {
            ticks: { color: palette.textMuted },
            grid: { display: false }
        },
        y: {
            beginAtZero: true,
            ticks: { color: palette.textMuted, precision: 0 },
            grid: { color: palette.gridColor }
        }
    };

    dashboardCharts.gradeDist = new window.Chart(canvas, {
        type: 'bar',
        data: {
            labels,
            datasets: [{
                label: 'Students',
                data: labels.map((l) => buckets[l]),
                backgroundColor: gradeColors,
                borderRadius: 8,
                maxBarThickness: 42
            }]
        },
        options: opts
    });
}
