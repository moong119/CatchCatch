// 회원가입 / 로그인
// - API_BASE_URL이 있으면 백엔드(/auth/signup, /auth/login, /auth/me)를 호출한다.
// - 비어 있으면 로컬 테스트 모드: 계정을 localStorage에 저장한다 (PBKDF2 해시).
(function () {
    const config = window.CATCHCATCH_CONFIG || {};
    const API_BASE_URL = (config.API_BASE_URL || "").replace(/\/+$/, "");
    const IS_MOCK = API_BASE_URL === "";

    const SESSION_KEY = "catchcatch_session";
    const MOCK_USERS_KEY = "catchcatch_mock_users";

    const USER_ID_PATTERN = /^[a-z0-9_]{4,20}$/;

    // ---------- 세션 ----------

    function loadSession() {
        try {
            const session = JSON.parse(localStorage.getItem(SESSION_KEY));

            if (!session || !session.userId || !session.token) {
                return null;
            }

            if (session.expiresAt && Date.now() > session.expiresAt) {
                localStorage.removeItem(SESSION_KEY);
                return null;
            }

            return session;
        } catch (error) {
            return null;
        }
    }

    function saveSession(userId, token, expiresInSec) {
        const session = {
            userId: userId,
            token: token,
            expiresAt: Date.now() + (expiresInSec || 12 * 3600) * 1000
        };

        localStorage.setItem(SESSION_KEY, JSON.stringify(session));
        return session;
    }

    function clearSession() {
        localStorage.removeItem(SESSION_KEY);
    }

    // ---------- 입력 검사 (백엔드와 같은 규칙) ----------

    function validateUserId(userId) {
        if (!USER_ID_PATTERN.test(userId)) {
            return "아이디는 영문 소문자·숫자·밑줄(_) 4~20자로 입력해주세요.";
        }
        return "";
    }

    function validatePassword(password) {
        if (password.length < 8 || password.length > 64) {
            return "비밀번호는 8~64자로 입력해주세요.";
        }
        if (!/[A-Za-z]/.test(password) || !/[0-9]/.test(password)) {
            return "비밀번호에 영문과 숫자를 모두 포함해주세요.";
        }
        return "";
    }

    // ---------- 로컬 테스트 모드 ----------

    function bytesToHex(bytes) {
        return Array.from(new Uint8Array(bytes))
            .map(b => b.toString(16).padStart(2, "0"))
            .join("");
    }

    async function hashPassword(password, saltHex) {
        if (!window.crypto || !window.crypto.subtle) {
            throw new Error("이 브라우저에서는 로컬 테스트 모드를 사용할 수 없습니다 (https 또는 localhost에서 열어주세요).");
        }

        const encoder = new TextEncoder();
        const keyMaterial = await crypto.subtle.importKey(
            "raw", encoder.encode(password), "PBKDF2", false, ["deriveBits"]
        );
        const salt = new Uint8Array(saltHex.match(/../g).map(h => parseInt(h, 16)));
        const bits = await crypto.subtle.deriveBits(
            { name: "PBKDF2", salt: salt, iterations: 100000, hash: "SHA-256" },
            keyMaterial,
            256
        );

        return bytesToHex(bits);
    }

    function loadMockUsers() {
        try {
            return JSON.parse(localStorage.getItem(MOCK_USERS_KEY)) || {};
        } catch (error) {
            return {};
        }
    }

    async function mockSignup(userId, password) {
        const users = loadMockUsers();

        if (users[userId]) {
            throw new AuthError("이미 사용 중인 아이디입니다.", 409);
        }

        const salt = bytesToHex(crypto.getRandomValues(new Uint8Array(16)));

        users[userId] = {
            salt: salt,
            hash: await hashPassword(password, salt),
            createdAt: new Date().toISOString()
        };

        localStorage.setItem(MOCK_USERS_KEY, JSON.stringify(users));
    }

    async function mockLogin(userId, password) {
        const user = loadMockUsers()[userId];
        const hash = user ? await hashPassword(password, user.salt) : "";

        if (!user || hash !== user.hash) {
            throw new AuthError("아이디 또는 비밀번호가 올바르지 않습니다.", 401);
        }

        const token = "mock." + bytesToHex(crypto.getRandomValues(new Uint8Array(16)));
        return { userId: userId, token: token, expiresIn: 12 * 3600 };
    }

    // ---------- 백엔드 호출 ----------

    function AuthError(message, status) {
        this.message = message;
        this.status = status;
    }

    async function requestJson(path, options) {
        let response;

        try {
            response = await fetch(API_BASE_URL + path, options);
        } catch (error) {
            throw new AuthError("서버에 연결할 수 없습니다. 잠시 후 다시 시도해주세요.", 0);
        }

        let body = null;
        try {
            body = await response.json();
        } catch (error) {
            body = null;
        }

        if (!response.ok) {
            const message = body && body.error && body.error.message
                ? body.error.message
                : "요청을 처리하지 못했습니다. (" + response.status + ")";
            throw new AuthError(message, response.status);
        }

        return body;
    }

    async function apiSignup(userId, password) {
        await requestJson("/auth/signup", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ user_id: userId, password: password })
        });
    }

    async function apiLogin(userId, password) {
        const body = await requestJson("/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ user_id: userId, password: password })
        });

        return {
            userId: body.user_id,
            token: body.access_token,
            expiresIn: body.expires_in
        };
    }

    // 다른 기능(채점, 기록 조회)에서 토큰을 붙여 호출할 때 사용
    async function authFetch(path, options) {
        const session = loadSession();
        const headers = Object.assign({}, (options && options.headers) || {});

        if (session) {
            headers.Authorization = "Bearer " + session.token;
        }

        const response = await fetch(
            API_BASE_URL + path,
            Object.assign({}, options, { headers: headers })
        );

        if (response.status === 401) {
            logout("로그인이 만료되었습니다. 다시 로그인해주세요.");
        }

        return response;
    }

    // JSON API 호출 (로그인 토큰 자동 첨부). 실패하면 { status, type, message }를 던진다.
    async function apiRequest(path, options) {
        options = options || {};

        if (IS_MOCK) {
            throw {
                status: 0,
                type: "backend_required",
                message: "로컬 테스트 모드에서는 채점·기록 기능을 쓸 수 없습니다. run_local.ps1로 실행해주세요."
            };
        }

        const headers = { Accept: "application/json" };
        const init = { method: options.method || "GET", headers: headers };

        if (options.body !== undefined) {
            headers["Content-Type"] = "application/json";
            init.body = JSON.stringify(options.body);
        }

        let response;
        try {
            response = await authFetch(path, init);
        } catch (error) {
            throw { status: 0, type: "network_error", message: "서버에 연결할 수 없습니다. 잠시 후 다시 시도해주세요." };
        }

        let body = null;
        try {
            body = await response.json();
        } catch (error) {
            body = null;
        }

        if (!response.ok) {
            const error = (body && body.error) || {};
            throw {
                status: response.status,
                type: error.type || "http_error",
                message: error.message || "요청을 처리하지 못했습니다. (" + response.status + ")"
            };
        }

        return body;
    }

    // ---------- 화면 ----------

    const authScreen = document.getElementById("authScreen");
    const loginForm = document.getElementById("loginForm");
    const signupForm = document.getElementById("signupForm");
    const loginMessage = document.getElementById("loginMessage");
    const signupMessage = document.getElementById("signupMessage");
    const userBar = document.getElementById("userBar");
    const userName = document.getElementById("userName");
    const logoutBtn = document.getElementById("logoutBtn");
    const modeBadge = document.getElementById("authModeBadge");
    const tabs = document.querySelectorAll("[data-auth-tab]");

    function showTab(name) {
        tabs.forEach(tab => {
            const selected = tab.dataset.authTab === name;
            tab.classList.toggle("is-active", selected);
            tab.setAttribute("aria-selected", String(selected));
        });

        loginForm.hidden = name !== "login";
        signupForm.hidden = name !== "signup";
        loginMessage.textContent = "";
        signupMessage.textContent = "";

        const firstInput = (name === "login" ? loginForm : signupForm).querySelector("input");
        if (firstInput) firstInput.focus();
    }

    function setMessage(element, text, type) {
        element.textContent = text;
        element.classList.toggle("is-success", type === "success");
    }

    function setBusy(form, busy) {
        const button = form.querySelector("button[type=submit]");
        button.disabled = busy;
        button.dataset.originalText = button.dataset.originalText || button.textContent;
        button.textContent = busy ? "처리 중..." : button.dataset.originalText;
    }

    function showAuthScreen() {
        document.body.classList.remove("auth-pending");
        document.body.classList.add("logged-out");
        authScreen.hidden = false;
        userBar.hidden = true;
        modeBadge.hidden = !IS_MOCK;
        showTab("login");
    }

    function showApp(session) {
        document.body.classList.remove("auth-pending", "logged-out");
        authScreen.hidden = true;
        userBar.hidden = false;
        userName.textContent = session.userId;
    }

    tabs.forEach(tab => {
        tab.addEventListener("click", () => showTab(tab.dataset.authTab));
    });

    loginForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const userId = loginForm.userId.value.trim().toLowerCase();
        const password = loginForm.password.value;

        if (!userId || !password) {
            setMessage(loginMessage, "아이디와 비밀번호를 입력해주세요.");
            return;
        }

        setBusy(loginForm, true);

        try {
            const result = IS_MOCK
                ? await mockLogin(userId, password)
                : await apiLogin(userId, password);

            saveSession(result.userId, result.token, result.expiresIn);

            // 사용자별 기록을 다시 불러오기 위해 새로고침
            window.location.reload();
        } catch (error) {
            setMessage(loginMessage, error.message || "로그인에 실패했습니다.");
            setBusy(loginForm, false);
        }
    });

    signupForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const userId = signupForm.userId.value.trim().toLowerCase();
        const password = signupForm.password.value;
        const passwordConfirm = signupForm.passwordConfirm.value;

        const error =
            validateUserId(userId) ||
            validatePassword(password) ||
            (password !== passwordConfirm ? "비밀번호 확인이 일치하지 않습니다." : "");

        if (error) {
            setMessage(signupMessage, error);
            return;
        }

        setBusy(signupForm, true);

        try {
            if (IS_MOCK) {
                await mockSignup(userId, password);
            } else {
                await apiSignup(userId, password);
            }

            signupForm.reset();
            showTab("login");
            loginForm.userId.value = userId;
            loginForm.password.focus();
            setMessage(loginMessage, "회원가입이 완료되었습니다. 로그인해주세요.", "success");
        } catch (err) {
            setMessage(signupMessage, err.message || "회원가입에 실패했습니다.");
        } finally {
            setBusy(signupForm, false);
        }
    });

    function logout(message) {
        clearSession();

        if (message) {
            alert(message);
        }

        window.location.reload();
    }

    logoutBtn.addEventListener("click", () => {
        if (confirm("로그아웃하시겠습니까?")) {
            logout();
        }
    });

    // 사용자별로 localStorage 키를 나눈다 (기록이 계정끼리 섞이지 않게)
    function userScopedKey(baseKey) {
        const session = loadSession();
        return session ? baseKey + ":" + session.userId : baseKey + ":guest";
    }

    // 실제 백엔드라면 토큰이 아직 유효한지 확인
    async function verifySession(session) {
        if (IS_MOCK) return;

        try {
            await requestJson("/auth/me", {
                headers: { Authorization: "Bearer " + session.token }
            });
        } catch (error) {
            if (error.status === 401) {
                logout("로그인이 만료되었습니다. 다시 로그인해주세요.");
            }
        }
    }

    // ---------- 시작 ----------

    const session = loadSession();

    if (session) {
        showApp(session);
        verifySession(session);
    } else {
        showAuthScreen();
    }

    window.CatchAuth = {
        isMock: IS_MOCK,
        getUser: () => {
            const current = loadSession();
            return current ? current.userId : null;
        },
        getToken: () => {
            const current = loadSession();
            return current ? current.token : null;
        },
        authFetch: authFetch,
        apiRequest: apiRequest,
        logout: logout,
        userScopedKey: userScopedKey
    };
})();
