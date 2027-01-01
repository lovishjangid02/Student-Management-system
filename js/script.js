/**
 * ==========================================================================
 * STUDENT MANAGEMENT SYSTEM - CORE SCRIPT & AUTHENTICATION (script.js)
 * ==========================================================================
 * Handles server-verified session routing, header user info, sidebar navigation,
 * login tabs/forms, and student self-registration form.
 */

const THEME_STORAGE_KEY = "eduportal-theme";

function prefersReducedMotion() {
    return Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
}

function getSavedTheme() {
    try {
        const saved = localStorage.getItem(THEME_STORAGE_KEY);
        if (saved === "dark" || saved === "light") return saved;
    } catch (e) {
        // ignore storage errors
    }
    if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
        return "dark";
    }
    return "light";
}

function applyTheme(theme) {
    const resolved = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", resolved);
    try {
        localStorage.setItem(THEME_STORAGE_KEY, resolved);
    } catch (e) {
        // ignore storage errors
    }
    updateThemeToggleIcon(resolved);
    window.dispatchEvent(new CustomEvent("themechange", { detail: { theme: resolved } }));
}

function updateThemeToggleIcon(theme) {
    const btn = document.getElementById("theme-toggle-btn");
    if (!btn) return;
    if (theme === "dark") {
        btn.setAttribute("aria-label", "Switch to light theme");
        btn.setAttribute("title", "Switch to light theme");
        btn.innerHTML = `<svg class="svg-icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="5"></circle><line x1="12" y1="1" x2="12" y2="3"></line><line x1="12" y1="21" x2="12" y2="23"></line><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line><line x1="1" y1="12" x2="3" y2="12"></line><line x1="21" y1="12" x2="23" y2="12"></line><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line></svg>`;
    } else {
        btn.setAttribute("aria-label", "Switch to dark theme");
        btn.setAttribute("title", "Switch to dark theme");
        btn.innerHTML = `<svg class="svg-icon" viewBox="0 0 24 24"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path></svg>`;
    }
}

function initThemeToggle() {
    const initialTheme = getSavedTheme();
    document.documentElement.setAttribute("data-theme", initialTheme);

    let btn = document.getElementById("theme-toggle-btn");
    if (!btn) {
        const header = document.querySelector(".main-header");
        if (header) {
            btn = document.createElement("button");
            btn.type = "button";
            btn.id = "theme-toggle-btn";
            btn.className = "theme-toggle-btn";
            const badge = header.querySelector(".user-profile-badge");
            if (badge && badge.parentElement === header) {
                const group = document.createElement("div");
                group.className = "header-actions-group";
                header.insertBefore(group, badge);
                group.appendChild(btn);
                group.appendChild(badge);
            } else {
                header.appendChild(btn);
            }
        }
    }

    updateThemeToggleIcon(initialTheme);
    if (btn && !btn.dataset.bound) {
        btn.dataset.bound = "1";
        btn.addEventListener("click", () => {
            const current = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
            applyTheme(current === "dark" ? "light" : "dark");
        });
    }
}

function initSidebarSlidingHighlight() {
    const menu = document.querySelector(".sidebar-menu");
    if (!menu) return;

    const items = Array.from(menu.querySelectorAll(".sidebar-item"));
    const activeItem = menu.querySelector(".sidebar-item.active") || items[0];
    if (!activeItem) return;

    let pill = menu.querySelector(".sidebar-active-pill");
    if (!pill) {
        pill = document.createElement("div");
        pill.className = "sidebar-active-pill";
        menu.prepend(pill);
    }
    menu.classList.add("has-sliding-pill");

    function movePillTo(targetItem) {
        if (!targetItem) return;
        const link = targetItem.querySelector("a") || targetItem;
        const y = targetItem.offsetTop;
        const h = link.offsetHeight || targetItem.offsetHeight;
        pill.style.height = `${h}px`;
        pill.style.transform = `translateY(${y}px)`;
        pill.style.opacity = "1";
    }

    requestAnimationFrame(() => movePillTo(activeItem));
    window.addEventListener("resize", () => movePillTo(menu.querySelector(".sidebar-item.active") || activeItem));

    items.forEach((item) => {
        item.addEventListener("mouseenter", () => movePillTo(item));
    });
    menu.addEventListener("mouseleave", () => {
        movePillTo(menu.querySelector(".sidebar-item.active") || activeItem);
    });
}

function initSmoothPageTransitions() {
    if (prefersReducedMotion()) return;
    document.addEventListener("click", (e) => {
        const link = e.target.closest("a[href]");
        if (!link) return;
        if (link.target === "_blank" || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;

        const href = link.getAttribute("href");
        if (!href || href.startsWith("#") || href.startsWith("javascript:") || href.startsWith("mailto:")) return;

        try {
            const url = new URL(href, window.location.href);
            if (url.origin !== window.location.origin) return;
            if (url.pathname === window.location.pathname && url.hash) return;
        } catch (err) {
            return;
        }

        e.preventDefault();
        document.body.classList.add("page-leaving");
        setTimeout(() => {
            window.location.href = href;
        }, 150);
    });
}

const PUBLIC_PAGES = ["", "index.html", "login.html", "register.html"];
const STUDENT_PAGES = ["student.html"];
const ADMIN_PAGES = [
    "dashboard.html",
    "students.html",
    "add-student.html",
    "edit-student.html",
    "attendance.html",
    "results.html",
    "profile.html",
    "accounts.html"
];

function getCurrentPageName() {
    const path = window.location.pathname;
    const raw = path.substring(path.lastIndexOf("/") + 1);
    if (!raw) return "";
    return raw.endsWith(".html") ? raw : `${raw}.html`;
}

function clearLegacyLocalStorage() {
    const legacyKeys = [
        "isLoggedIn",
        "loggedInUserEmail",
        "students",
        "attendance",
        "results",
        "adminProfile",
        "adminPassword"
    ];
    legacyKeys.forEach((k) => {
        try {
            localStorage.removeItem(k);
        } catch (e) {
            // ignore storage errors
        }
    });
}

function checkAuthRouting(auth) {
    const page = getCurrentPageName();
    const isPublic = PUBLIC_PAGES.includes(page);

    if (!auth.authenticated) {
        if (!isPublic) {
            window.location.href = "./login.html";
            return false;
        }
        return true;
    }

    if (auth.role === "admin") {
        if (page === "login.html" || page === "register.html" || STUDENT_PAGES.includes(page)) {
            window.location.href = "./dashboard.html";
            return false;
        }
        return true;
    }

    if (auth.role === "student") {
        if (page === "login.html" || page === "register.html" || ADMIN_PAGES.includes(page)) {
            window.location.href = "./student.html";
            return false;
        }
        return true;
    }

    return true;
}

function populateHeaderAndSidebar(auth) {
    if (!auth.authenticated || !auth.user) return;

    const userNameEl = document.getElementById("display-user-email");
    const userAvatar = document.getElementById("user-avatar");
    const userRoleEl = document.querySelector(".user-profile-badge .user-role");

    if (auth.role === "admin") {
        const displayName = auth.user.name || auth.user.id || "Administrator";
        if (userNameEl) userNameEl.textContent = displayName;
        if (userAvatar) userAvatar.textContent = displayName.charAt(0).toUpperCase();
        if (userRoleEl && auth.user.roleTitle) {
            userRoleEl.textContent = auth.user.roleTitle;
        }
    } else if (auth.role === "student") {
        const displayName = auth.user.name || `Roll ${auth.user.roll}`;
        if (userNameEl) userNameEl.textContent = displayName;
        if (userAvatar) userAvatar.textContent = displayName.charAt(0).toUpperCase();
        if (userRoleEl) {
            userRoleEl.textContent = `Student • Roll #${auth.user.roll}`;
        }
    }

    const menuToggleBtn = document.getElementById("menu-toggle-btn");
    const appSidebar = document.getElementById("app-sidebar");

    if (menuToggleBtn && appSidebar) {
        menuToggleBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            appSidebar.classList.toggle("open");
        });

        document.addEventListener("click", (e) => {
            if (
                appSidebar.classList.contains("open") &&
                !appSidebar.contains(e.target) &&
                e.target !== menuToggleBtn &&
                !menuToggleBtn.contains(e.target)
            ) {
                appSidebar.classList.remove("open");
            }
        });
    }

    const logoutBtn = document.getElementById("logout-btn");
    if (logoutBtn) {
        logoutBtn.addEventListener("click", async (e) => {
            e.preventDefault();
            await window.EduApi.logout();
            clearLegacyLocalStorage();
            window.location.href = "./login.html";
        });
    }
}

function bindLoginPage() {
    const loginForm = document.getElementById("login-form");
    if (!loginForm) return;

    const tabBtns = document.querySelectorAll(".login-tab-btn");
    const roleInput = document.getElementById("login-role");
    const identifierLabel = document.getElementById("identifier-label");
    const identifierInput = document.getElementById("identifier");
    const identifierFeedback = document.getElementById("identifier-feedback");
    const passwordInput = document.getElementById("password");
    const subtitleEl = document.getElementById("login-subtitle");
    const alertBox = document.getElementById("login-alert");
    const alertText = document.getElementById("alert-text");
    const submitBtn = document.getElementById("login-submit-btn");

    function setActiveTab(role) {
        if (roleInput) roleInput.value = role;
        tabBtns.forEach((btn) => {
            const isActive = btn.getAttribute("data-role") === role;
            btn.classList.toggle("active", isActive);
            btn.setAttribute("aria-selected", isActive ? "true" : "false");
        });

        if (identifierInput) {
            clearError(identifierInput);
            identifierInput.value = "";
            if (role === "student") {
                identifierLabel.textContent = "Roll Number";
                identifierInput.placeholder = "e.g., 101";
                identifierInput.setAttribute("inputmode", "numeric");
                identifierFeedback.textContent = "Please enter your numeric roll number.";
                if (subtitleEl) subtitleEl.textContent = "Sign in to view your attendance, marks, and grades";
            } else {
                identifierLabel.textContent = "Admin ID (Email)";
                identifierInput.placeholder = "name@example.com";
                identifierInput.setAttribute("inputmode", "email");
                identifierFeedback.textContent = "Admin email is required.";
                if (subtitleEl) subtitleEl.textContent = "Sign in to access your administrative panel";
            }
        }
        if (passwordInput) {
            clearError(passwordInput);
            passwordInput.value = "";
        }
        if (alertBox) alertBox.style.display = "none";
    }

    tabBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            setActiveTab(btn.getAttribute("data-role"));
        });
    });

    loginForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (alertBox) alertBox.style.display = "none";

        const role = roleInput ? roleInput.value : "admin";
        const rawIdentifier = identifierInput.value.trim();
        const identifier = role === "admin" ? rawIdentifier.toLowerCase() : rawIdentifier;
        const password = passwordInput.value;

        clearError(identifierInput);
        clearError(passwordInput);

        let valid = true;
        if (role === "student") {
            if (!isValidRollNumber(identifier)) {
                showError(identifierInput, "Please enter a valid positive roll number.");
                valid = false;
            }
        } else if (isEmpty(identifier)) {
            showError(identifierInput, "Admin email is required.");
            valid = false;
        } else if (identifier.includes("@") && !isValidEmail(identifier)) {
            showError(identifierInput, "Please enter a valid email address.");
            valid = false;
        }

        if (isEmpty(password)) {
            showError(passwordInput, "Password is required.");
            valid = false;
        }
        if (!valid) return;

        if (submitBtn) submitBtn.disabled = true;
        const result = await window.EduApi.login(role, identifier, password);
        if (submitBtn) submitBtn.disabled = false;

        if (result.ok && result.success) {
            window.location.href = result.redirect || (role === "admin" ? "./dashboard.html" : "./student.html");
            return;
        }

        if (alertBox && alertText) {
            if (result.serverError || result.status === 0 || result.status >= 500 || !result.message) {
                alertText.textContent = "Server error";
            } else {
                alertText.textContent = result.message;
            }
            alertBox.style.display = "flex";
        }
    });

    [identifierInput, passwordInput].forEach((input) => {
        if (!input) return;
        input.addEventListener("input", () => {
            clearError(input);
            if (alertBox) alertBox.style.display = "none";
        });
    });
}

function bindRegisterPage() {
    const registerForm = document.getElementById("register-form");
    if (!registerForm) return;

    const alertBox = document.getElementById("register-alert");
    const alertText = document.getElementById("register-alert-text");
    const submitBtn = document.getElementById("register-submit-btn");

    registerForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (alertBox) alertBox.style.display = "none";

        const isValid = validateFormInputs(registerForm);
        const passwordInput = document.getElementById("reg-password");
        const confirmInput = document.getElementById("reg-confirm-password");

        if (!isValid) return;

        if (passwordInput && confirmInput && passwordInput.value !== confirmInput.value) {
            showError(confirmInput, "Passwords do not match.");
            return;
        }

        const payload = {
            roll: parseInt(document.getElementById("roll").value.trim(), 10),
            name: document.getElementById("name").value.trim(),
            branch: document.getElementById("branch").value.trim(),
            phone: document.getElementById("phone").value.trim(),
            password: passwordInput.value
        };

        if (submitBtn) submitBtn.disabled = true;
        const result = await window.EduApi.registerStudent(payload);
        if (submitBtn) submitBtn.disabled = false;

        if (alertBox && alertText) {
            alertBox.classList.remove("alert-danger", "alert-success");
            alertBox.classList.add(result.ok && result.success ? "alert-success" : "alert-danger");
            alertText.textContent = result.message || "Unable to submit registration.";
            alertBox.style.display = "flex";
        }

        if (result.ok && result.success) {
            registerForm.reset();
        }
    });

    registerForm.querySelectorAll("input").forEach((input) => {
        input.addEventListener("input", () => {
            clearError(input);
            if (alertBox) alertBox.style.display = "none";
        });
    });
}

document.addEventListener("DOMContentLoaded", async () => {
    clearLegacyLocalStorage();
    initThemeToggle();
    initSidebarSlidingHighlight();
    initSmoothPageTransitions();
    if (!window.EduApi) return;

    const auth = await window.EduApi.init();
    if (!checkAuthRouting(auth)) return;

    populateHeaderAndSidebar(auth);
    bindLoginPage();
    bindRegisterPage();
});
