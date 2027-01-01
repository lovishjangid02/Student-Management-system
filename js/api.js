/**
 * ==========================================================================
 * EDU PORTAL - API CLIENT (api.js)
 * ==========================================================================
 * Communicates strictly with the Flask backend using HttpOnly session cookies
 * and CSRF tokens. Offline localStorage database caching is disabled.
 */

(function () {
    function escapeHtml(value) {
        if (value === null || value === undefined) return "";
        return String(value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    window.escapeHtml = escapeHtml;

    const EduApi = {
        baseUrl: "",
        csrfToken: "",
        authState: { authenticated: false, role: null, user: null },
        _initPromise: null,

        async init() {
            if (this._initPromise) return this._initPromise;
            this._initPromise = (async () => {
                if (window.location.protocol === "http:" || window.location.protocol === "https:") {
                    this.baseUrl = window.location.origin;
                } else {
                    this.baseUrl = "http://127.0.0.1:5000";
                }

                await this.refreshAuthState();
                this.renderConnectionIndicator();
                return this.authState;
            })();
            return this._initPromise;
        },

        async refreshAuthState() {
            try {
                const res = await fetch(`${this.baseUrl}/api/auth/me`, {
                    method: "GET",
                    credentials: "same-origin",
                    headers: { "Accept": "application/json" }
                });
                if (!res.ok) {
                    this.csrfToken = "";
                    this.authState = { authenticated: false, role: null, user: null, serverError: true };
                    return this.authState;
                }
                const data = await res.json();
                if (!data || typeof data !== "object" || typeof data.csrfToken !== "string") {
                    this.csrfToken = "";
                    this.authState = { authenticated: false, role: null, user: null, serverError: true };
                    return this.authState;
                }
                this.csrfToken = data.csrfToken;
                this.authState = {
                    authenticated: Boolean(data.authenticated),
                    role: data.role || null,
                    user: data.user || null,
                    serverError: false
                };
                return this.authState;
            } catch (err) {
                console.error("[EduPortal] Failed to check session:", err);
                this.csrfToken = "";
                this.authState = { authenticated: false, role: null, user: null, serverError: true };
                return this.authState;
            }
        },

        renderConnectionIndicator() {
            const headerActions = document.querySelector(".header-right") || document.querySelector(".header-actions");
            if (!headerActions) return;

            let indicator = document.getElementById("backend-status-pill");
            if (!indicator) {
                indicator = document.createElement("div");
                indicator.id = "backend-status-pill";
                indicator.style.display = "inline-flex";
                indicator.style.alignItems = "center";
                indicator.style.gap = "6px";
                indicator.style.padding = "4px 10px";
                indicator.style.borderRadius = "9999px";
                indicator.style.fontSize = "0.75rem";
                indicator.style.fontWeight = "600";
                indicator.style.marginRight = "12px";
                indicator.style.cursor = "default";
                headerActions.prepend(indicator);
            }

            indicator.style.backgroundColor = "rgba(16, 185, 129, 0.12)";
            indicator.style.color = "#059669";
            indicator.style.border = "1px solid rgba(16, 185, 129, 0.3)";
            indicator.innerHTML = '<span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:#10b981;"></span> Server Session';
            indicator.title = "Connected to Flask server with secure session authentication";
        },

        async request(path, options = {}) {
            const method = (options.method || "GET").toUpperCase();
            const isMutation = ["POST", "PUT", "PATCH", "DELETE"].includes(method);

            if (isMutation && !this.csrfToken) {
                const state = await this.refreshAuthState();
                if (!this.csrfToken || (state && state.serverError)) {
                    return {
                        ok: false,
                        status: 0,
                        serverError: true,
                        data: { success: false, message: "Server error" }
                    };
                }
            }

            const headers = Object.assign(
                { "Accept": "application/json" },
                options.headers || {}
            );

            if (options.body !== undefined && !headers["Content-Type"]) {
                headers["Content-Type"] = "application/json";
            }
            if (isMutation && this.csrfToken) {
                headers["X-CSRF-Token"] = this.csrfToken;
            }

            let res;
            try {
                res = await fetch(`${this.baseUrl}${path}`, {
                    method,
                    credentials: "same-origin",
                    headers,
                    body: options.body !== undefined ? JSON.stringify(options.body) : undefined
                });
            } catch (err) {
                return {
                    ok: false,
                    status: 0,
                    serverError: true,
                    data: { success: false, message: "Server error" }
                };
            }

            let data = null;
            let parseFailed = false;
            try {
                data = await res.json();
            } catch (e) {
                parseFailed = true;
            }

            const isUnexpected =
                parseFailed ||
                !data ||
                typeof data !== "object" ||
                res.status >= 500 ||
                (res.status === 404 && path.startsWith("/api/auth/"));

            if (isUnexpected) {
                return {
                    ok: false,
                    status: res.status,
                    serverError: true,
                    data: { success: false, message: "Server error" }
                };
            }

            if (data.csrfToken) {
                this.csrfToken = data.csrfToken;
            }

            if (res.status === 401 && !options.skipAuthRedirect) {
                window.location.href = "./login.html";
            }

            return { ok: res.ok, status: res.status, serverError: false, data };
        },

        // ---------------------------------------------------------
        // AUTHENTICATION & REGISTRATION
        // ---------------------------------------------------------

        async login(role, identifier, password) {
            const { ok, status, serverError, data } = await this.request("/api/auth/login", {
                method: "POST",
                body: { role, identifier, password },
                skipAuthRedirect: true
            });
            if (ok && data.success) {
                await this.refreshAuthState();
            }
            return { ok, status, serverError: Boolean(serverError), ...data };
        },

        async logout() {
            const { ok, data } = await this.request("/api/auth/logout", {
                method: "POST",
                skipAuthRedirect: true
            });
            this.authState = { authenticated: false, role: null, user: null };
            return { ok, ...data };
        },

        async registerStudent(payload) {
            const { ok, status, data } = await this.request("/api/auth/register", {
                method: "POST",
                body: payload,
                skipAuthRedirect: true
            });
            return { ok, status, ...data };
        },

        async changeAdminPassword(currentPassword, newPassword) {
            const { ok, data } = await this.request("/api/auth/change-password", {
                method: "POST",
                body: { currentPassword, newPassword }
            });
            return { ok, ...data };
        },

        // ---------------------------------------------------------
        // ADMIN: STUDENTS CRUD
        // ---------------------------------------------------------

        async getStudents(query = "", branch = "") {
            const params = new URLSearchParams();
            if (query) params.append("search", query);
            if (branch && branch !== "all") params.append("branch", branch);
            const qs = params.toString() ? `?${params.toString()}` : "";
            const { ok, data } = await this.request(`/api/students${qs}`);
            return ok ? (data.students || []) : [];
        },

        async getStudent(roll) {
            const { ok, data } = await this.request(`/api/students/${encodeURIComponent(roll)}`);
            return ok ? (data.student || null) : null;
        },

        async addStudent(student) {
            const { ok, data } = await this.request("/api/students", {
                method: "POST",
                body: student
            });
            return { success: ok && data.success, message: data.message, student: data.student };
        },

        async updateStudent(roll, student) {
            const { ok, data } = await this.request(`/api/students/${encodeURIComponent(roll)}`, {
                method: "PUT",
                body: student
            });
            return { success: ok && data.success, message: data.message, student: data.student };
        },

        async deleteStudent(roll) {
            const { ok, data } = await this.request(`/api/students/${encodeURIComponent(roll)}`, {
                method: "DELETE"
            });
            return { success: ok && data.success, message: data.message };
        },

        // ---------------------------------------------------------
        // ADMIN: ATTENDANCE & RESULTS
        // ---------------------------------------------------------

        async getAttendance() {
            const { ok, data } = await this.request("/api/attendance");
            return ok ? (data.attendance || {}) : {};
        },

        async saveAttendance(date, subject, records) {
            const { ok, data } = await this.request("/api/attendance", {
                method: "POST",
                body: { date, subject, records }
            });
            return { success: ok && data.success, message: data.message };
        },

        async getResults() {
            const { ok, data } = await this.request("/api/results");
            return ok ? (data.results || {}) : {};
        },

        async saveResults(subject, records) {
            const { ok, data } = await this.request("/api/results", {
                method: "POST",
                body: { subject, records }
            });
            return { success: ok && data.success, message: data.message };
        },

        // ---------------------------------------------------------
        // ADMIN: STATS, PROFILE, RESET & ACCOUNTS
        // ---------------------------------------------------------

        async getStats() {
            const { ok, data } = await this.request("/api/stats");
            return ok ? data : null;
        },

        async getProfile() {
            const { ok, data } = await this.request("/api/profile");
            return ok ? (data.profile || {}) : {};
        },

        async saveProfile(profile) {
            const { ok, data } = await this.request("/api/profile", {
                method: "POST",
                body: profile
            });
            return { success: ok && data.success, message: data.message, profile: data.profile };
        },

        async resetDatabase(type = "factory_reset") {
            const { ok, data } = await this.request("/api/reset", {
                method: "POST",
                body: { type }
            });
            return { success: ok && data.success, message: data.message };
        },

        async getAdminAccounts() {
            const { ok, data } = await this.request("/api/admin/accounts");
            return ok ? data : { success: false, pending: [], accounts: [] };
        },

        async approvePendingAccount(roll, mode = "keep_existing") {
            const { ok, data } = await this.request(`/api/admin/accounts/pending/${encodeURIComponent(roll)}/approve`, {
                method: "POST",
                body: { mode }
            });
            return { success: ok && data.success, message: data.message };
        },

        async rejectPendingAccount(roll) {
            const { ok, data } = await this.request(`/api/admin/accounts/pending/${encodeURIComponent(roll)}/reject`, {
                method: "POST",
                body: {}
            });
            return { success: ok && data.success, message: data.message };
        },

        async resetStudentPassword(roll, newPassword) {
            const { ok, data } = await this.request(`/api/admin/accounts/${encodeURIComponent(roll)}/reset-password`, {
                method: "POST",
                body: { newPassword }
            });
            return { success: ok && data.success, message: data.message };
        },

        async deleteStudentAccount(roll) {
            const { ok, data } = await this.request(`/api/admin/accounts/${encodeURIComponent(roll)}`, {
                method: "DELETE"
            });
            return { success: ok && data.success, message: data.message };
        },

        // ---------------------------------------------------------
        // STUDENT SELF-SERVICE
        // ---------------------------------------------------------

        async getMyStudentData() {
            const { ok, data } = await this.request("/api/student/me");
            return { ok, ...data };
        },

        async changeStudentPassword(currentPassword, newPassword) {
            const { ok, data } = await this.request("/api/student/password", {
                method: "POST",
                body: { currentPassword, newPassword }
            });
            return { ok, ...data };
        }
    };

    window.EduApi = EduApi;
})();
