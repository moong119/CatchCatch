// 이전 기록
// - 서버(GET /users/me/history)에서 내 기록을 불러온다. 다른 기기에서 로그인해도 같은 기록이 보인다.
// - 삭제도 서버에 요청한다: DELETE /users/me/history/{request_id}, DELETE /users/me/history

const historyContainer = document.getElementById("history");
const historyCount = document.getElementById("historyCount");
const deleteAllHistoryBtn = document.getElementById("deleteAllHistoryBtn");
const historySearch = document.getElementById("historySearch");

let submissionHistory = [];
let historyLoaded = false;

let currentFilter = "all";
let currentSort = "newest";

// 서버 응답 → 화면용 기록
function toHistoryItem(record) {
    return {
        requestId: record.request_id,
        promptLabel: record.prompt_label,
        prompt: record.prompt_name,
        image: record.image_url,
        createdAt: Date.parse(record.created_at) || 0,
        date: new Date(record.created_at).toLocaleString("ko-KR"),
        top3: record.top3,
        isPass: record.passed,
        message: record.message,
        minScore: record.min_score
    };
}

// ---------- 서버 통신 ----------

async function loadHistory() {
    try {
        const body = await window.CatchAuth.apiRequest("/users/me/history");

        submissionHistory = body.items.map(toHistoryItem);
        historyLoaded = true;
        renderHistory();

    } catch (error) {
        console.error("기록 불러오기 오류:", error);
        historyContainer.textContent = error && error.type === "backend_required"
            ? error.message
            : "기록을 불러오지 못했습니다.";
    }
}

async function deleteHistory(requestId) {
    try {
        await window.CatchAuth.apiRequest(
            "/users/me/history/" + encodeURIComponent(requestId),
            { method: "DELETE" }
        );

        submissionHistory = submissionHistory.filter(item => item.requestId !== requestId);
        renderHistory();

    } catch (error) {
        alert((error && error.message) || "기록을 삭제하지 못했습니다.");
    }
}

async function deleteAllHistory() {
    if (!confirm("모든 제출 기록을 삭제하시겠습니까?")) return;

    try {
        await window.CatchAuth.apiRequest("/users/me/history", { method: "DELETE" });

        submissionHistory = [];
        renderHistory();

    } catch (error) {
        alert((error && error.message) || "기록을 삭제하지 못했습니다.");
    }
}

// ---------- 통계 ----------

function createHistoryStats() {
    const statsContainer = document.createElement("div");

    statsContainer.id = "historyStats";
    statsContainer.style.display = "grid";
    statsContainer.style.gridTemplateColumns = "repeat(auto-fit, minmax(130px, 1fr))";
    statsContainer.style.gap = "12px";
    statsContainer.style.marginBottom = "20px";

    historyContainer.parentElement.insertBefore(
        statsContainer,
        historyContainer.parentElement.firstChild
    );
}

function createStatCard(label, value, color) {
    const card = document.createElement("div");

    card.style.backgroundColor = "#ffffff";
    card.style.border = "1px solid #e5e0f5";
    card.style.borderRadius = "10px";
    card.style.padding = "15px";
    card.style.textAlign = "center";

    const title = document.createElement("p");
    title.textContent = label;
    title.style.margin = "0 0 8px";
    title.style.fontSize = "13px";
    title.style.color = "#777";

    const number = document.createElement("strong");
    number.textContent = value;
    number.style.fontSize = "24px";
    number.style.color = color;

    card.appendChild(title);
    card.appendChild(number);

    return card;
}

function renderHistoryStats() {
    const statsContainer = document.getElementById("historyStats");
    if (!statsContainer) return;

    const total = submissionHistory.length;
    const passed = submissionHistory.filter(item => item.isPass).length;
    const failed = total - passed;
    const passRate = total > 0 ? (passed / total) * 100 : 0;

    const averageScore = total > 0
        ? submissionHistory.reduce((sum, item) => {
            const mine = item.top3.find(p => p.label === item.promptLabel);
            return sum + (mine ? mine.score : 0);
        }, 0) / total
        : 0;

    statsContainer.innerHTML = "";
    statsContainer.appendChild(createStatCard("전체 제출", `${total}회`, "#7048e8"));
    statsContainer.appendChild(createStatCard("합격", `${passed}회`, "#2f9e63"));
    statsContainer.appendChild(createStatCard("불합격", `${failed}회`, "#e05252"));
    statsContainer.appendChild(createStatCard("합격률", `${passRate.toFixed(1)}%`, "#7048e8"));
    statsContainer.appendChild(createStatCard("제시어 평균 점수", `${averageScore.toFixed(0)}점`, "#d69e36"));
}

// 제시어별 통계 계산
function getPromptStats() {
    const promptStats = {};

    submissionHistory.forEach(item => {
        if (!promptStats[item.prompt]) {
            promptStats[item.prompt] = { prompt: item.prompt, total: 0, passed: 0, failed: 0, bestScore: 0 };
        }

        const stats = promptStats[item.prompt];
        const mine = item.top3.find(p => p.label === item.promptLabel);

        stats.total++;
        if (item.isPass) {
            stats.passed++;
        } else {
            stats.failed++;
        }
        stats.bestScore = Math.max(stats.bestScore, mine ? mine.score : 0);
    });

    return Object.values(promptStats).map(stats => ({
        ...stats,
        passRate: stats.total > 0 ? (stats.passed / stats.total) * 100 : 0
    }));
}

function createPromptStatsSection() {
    const section = document.createElement("section");

    section.id = "promptStatsSection";
    section.style.backgroundColor = "#ffffff";
    section.style.border = "1px solid #e5e0f5";
    section.style.borderRadius = "12px";
    section.style.padding = "18px";
    section.style.marginBottom = "20px";

    const header = document.createElement("div");

    header.style.display = "flex";
    header.style.justifyContent = "space-between";
    header.style.alignItems = "center";
    header.style.flexWrap = "wrap";
    header.style.gap = "10px";
    header.style.marginBottom = "12px";

    const title = document.createElement("h3");
    title.textContent = "제시어별 통계";
    title.style.margin = "0";
    title.style.color = "#7048e8";

    const toggleButton = document.createElement("button");

    toggleButton.type = "button";
    toggleButton.textContent = "통계 보기";
    toggleButton.setAttribute("aria-expanded", "false");
    toggleButton.style.padding = "8px 16px";
    toggleButton.style.fontSize = "13px";
    toggleButton.style.whiteSpace = "nowrap";

    const sortSelect = document.createElement("select");

    sortSelect.style.padding = "8px";
    sortSelect.style.border = "1px solid #ddd";
    sortSelect.style.borderRadius = "8px";

    [
        { value: "total", label: "제출 횟수순" },
        { value: "passRate", label: "합격률순" },
        { value: "name", label: "제시어순" }
    ].forEach(option => {
        const element = document.createElement("option");
        element.value = option.value;
        element.textContent = option.label;
        sortSelect.appendChild(element);
    });

    sortSelect.value = "total";
    sortSelect.addEventListener("change", () => renderPromptStats(sortSelect.value));

    const tableWrapper = document.createElement("div");

    tableWrapper.id = "promptStatsTable";
    tableWrapper.style.overflowX = "auto";
    tableWrapper.style.display = "none";
    sortSelect.style.display = "none";

    toggleButton.addEventListener("click", () => {
        const isHidden = tableWrapper.style.display === "none";

        tableWrapper.style.display = isHidden ? "block" : "none";
        sortSelect.style.display = isHidden ? "inline-block" : "none";
        toggleButton.textContent = isHidden ? "통계 닫기" : "통계 보기";
        toggleButton.setAttribute("aria-expanded", String(isHidden));
    });

    header.appendChild(title);
    header.appendChild(toggleButton);
    header.appendChild(sortSelect);

    section.appendChild(header);
    section.appendChild(tableWrapper);

    const toolbar = historyContainer.parentElement.querySelector("[data-history-toolbar]");

    if (toolbar) {
        toolbar.after(section);
    } else {
        historyContainer.before(section);
    }
}

function renderPromptStats(sortType = "total") {
    const tableWrapper = document.getElementById("promptStatsTable");
    if (!tableWrapper) return;

    const stats = getPromptStats();

    if (sortType === "total") {
        stats.sort((a, b) => b.total - a.total);
    } else if (sortType === "passRate") {
        stats.sort((a, b) => b.passRate - a.passRate);
    } else if (sortType === "name") {
        stats.sort((a, b) => a.prompt.localeCompare(b.prompt, "ko"));
    }

    tableWrapper.innerHTML = "";

    if (stats.length === 0) {
        tableWrapper.textContent = "아직 통계가 없습니다.";
        return;
    }

    const table = document.createElement("table");

    table.style.width = "100%";
    table.style.borderCollapse = "collapse";
    table.style.minWidth = "500px";

    const thead = document.createElement("thead");
    const headerRow = document.createElement("tr");

    ["제시어", "제출 횟수", "합격", "불합격", "합격률", "최고 점수"].forEach(label => {
        const th = document.createElement("th");

        th.textContent = label;
        th.style.padding = "12px 8px";
        th.style.backgroundColor = "#f8f7ff";
        th.style.borderBottom = "1px solid #e5e0f5";
        th.style.fontSize = "13px";

        headerRow.appendChild(th);
    });

    thead.appendChild(headerRow);

    const tbody = document.createElement("tbody");

    stats.forEach(item => {
        const row = document.createElement("tr");

        [
            item.prompt,
            `${item.total}회`,
            `${item.passed}회`,
            `${item.failed}회`,
            `${item.passRate.toFixed(1)}%`,
            `${item.bestScore}점`
        ].forEach((value, index) => {
            const td = document.createElement("td");

            td.textContent = value;
            td.style.padding = "12px 8px";
            td.style.textAlign = "center";
            td.style.borderBottom = "1px solid #eee";
            td.style.fontSize = "13px";

            if (index === 0) {
                td.style.fontWeight = "bold";
                td.style.color = "#7048e8";
            }

            row.appendChild(td);
        });

        tbody.appendChild(row);
    });

    table.appendChild(thead);
    table.appendChild(tbody);
    tableWrapper.appendChild(table);
}

// ---------- 도구 영역 (필터·정렬) ----------

function createHistoryToolbar() {
    const toolbar = document.createElement("div");

    toolbar.dataset.historyToolbar = "true";
    toolbar.style.display = "flex";
    toolbar.style.justifyContent = "space-between";
    toolbar.style.alignItems = "center";
    toolbar.style.flexWrap = "wrap";
    toolbar.style.gap = "12px";
    toolbar.style.marginBottom = "15px";

    const leftArea = document.createElement("div");

    leftArea.style.display = "flex";
    leftArea.style.flexWrap = "wrap";
    leftArea.style.alignItems = "center";
    leftArea.style.gap = "8px";

    [
        { value: "all", label: "전체 기록" },
        { value: "pass", label: "합격" },
        { value: "fail", label: "불합격" }
    ].forEach(filter => {
        const button = document.createElement("button");

        button.textContent = filter.label;
        button.dataset.filter = filter.value;
        button.style.padding = "8px 15px";
        button.style.border = "1px solid #7048e8";
        button.style.borderRadius = "20px";
        button.style.cursor = "pointer";
        button.style.fontSize = "13px";

        button.addEventListener("click", () => {
            currentFilter = filter.value;
            updateFilterButtons();
            renderHistory();
        });

        leftArea.appendChild(button);
    });

    const sortSelect = document.createElement("select");

    sortSelect.style.padding = "8px 12px";
    sortSelect.style.border = "1px solid #ddd";
    sortSelect.style.borderRadius = "8px";
    sortSelect.style.backgroundColor = "#fff";
    sortSelect.style.cursor = "pointer";

    [
        { value: "newest", label: "최신순" },
        { value: "oldest", label: "오래된순" },
        { value: "score", label: "점수 높은순" }
    ].forEach(option => {
        const element = document.createElement("option");
        element.value = option.value;
        element.textContent = option.label;
        sortSelect.appendChild(element);
    });

    sortSelect.value = currentSort;
    sortSelect.addEventListener("change", () => {
        currentSort = sortSelect.value;
        renderHistory();
    });

    leftArea.appendChild(sortSelect);

    deleteAllHistoryBtn.style.margin = "0";
    deleteAllHistoryBtn.style.whiteSpace = "nowrap";

    toolbar.appendChild(leftArea);
    toolbar.appendChild(deleteAllHistoryBtn);

    historyContainer.parentElement.insertBefore(toolbar, historyContainer);

    updateFilterButtons();
}

function updateFilterButtons() {
    document.querySelectorAll("[data-filter]").forEach(button => {
        const selected = button.dataset.filter === currentFilter;

        button.style.backgroundColor = selected ? "#7048e8" : "#ffffff";
        button.style.color = selected ? "#ffffff" : "#7048e8";
        button.style.fontWeight = selected ? "bold" : "normal";
    });
}

deleteAllHistoryBtn.addEventListener("click", () => {
    if (submissionHistory.length === 0) {
        alert("삭제할 기록이 없습니다.");
        return;
    }

    deleteAllHistory();
});

historySearch.addEventListener("input", renderHistory);

// ---------- 기록 카드 ----------

function getPromptCount(prompt) {
    return submissionHistory.filter(item => item.prompt === prompt).length;
}

function promptScore(item) {
    const mine = item.top3.find(p => p.label === item.promptLabel);
    return mine ? mine.score : 0;
}

function createHistoryPredictionArea(item) {
    const area = document.createElement("div");
    area.className = "history-prediction-area";

    const title = document.createElement("h3");
    title.textContent = "AI 채점 결과";

    area.appendChild(title);
    area.appendChild(createVerdictBadge({ passed: item.isPass, message: item.message }));

    item.top3.forEach((prediction, index) => {
        area.appendChild(createScoreRow(prediction, index, item.promptLabel));
    });

    return area;
}

function matchesFilter(item) {
    if (currentFilter === "pass") return item.isPass;
    if (currentFilter === "fail") return !item.isPass;
    return true;
}

function sortHistory(history) {
    const sorted = [...history];

    if (currentSort === "oldest") {
        sorted.sort((a, b) => a.createdAt - b.createdAt);
    } else if (currentSort === "score") {
        sorted.sort((a, b) => promptScore(b) - promptScore(a));
    } else {
        sorted.sort((a, b) => b.createdAt - a.createdAt);
    }

    return sorted;
}

function renderHistory() {
    historyCount.textContent = submissionHistory.length;

    renderHistoryStats();
    renderPromptStats(
        document.querySelector("#promptStatsSection select")?.value || "total"
    );

    historyContainer.innerHTML = "";

    if (!historyLoaded) {
        historyContainer.textContent = "기록을 불러오는 중...";
        return;
    }

    if (submissionHistory.length === 0) {
        historyContainer.textContent = "아직 기록이 없습니다.";
        return;
    }

    const keyword = historySearch.value.trim().toLowerCase();

    const sortedHistory = sortHistory(
        submissionHistory
            .filter(item => item.prompt.toLowerCase().includes(keyword))
            .filter(matchesFilter)
    );

    if (sortedHistory.length === 0) {
        const emptyMessage = document.createElement("p");
        emptyMessage.className = "history-empty";
        emptyMessage.textContent = "조건에 맞는 기록이 없습니다.";

        historyContainer.appendChild(emptyMessage);
        return;
    }

    sortedHistory.forEach(item => {
        const card = document.createElement("div");
        card.className = "history-card";

        const imageArea = document.createElement("div");
        imageArea.className = "history-image-area";

        const title = document.createElement("h3");
        title.textContent = `제시어: ${item.prompt}`;

        const count = document.createElement("p");
        count.textContent = `이 제시어의 총 제출 횟수: ${getPromptCount(item.prompt)}회`;

        const date = document.createElement("p");
        date.className = "history-date";
        date.textContent = item.date;

        const image = document.createElement("img");
        image.src = item.image;
        image.alt = `${item.prompt} 그림`;
        image.className = "history-image";
        image.loading = "lazy";

        const deleteBtn = document.createElement("button");
        deleteBtn.textContent = "기록 삭제";
        deleteBtn.className = "history-delete-btn";

        deleteBtn.addEventListener("click", () => {
            if (confirm("이 기록을 삭제하시겠습니까?")) {
                deleteHistory(item.requestId);
            }
        });

        imageArea.appendChild(title);
        imageArea.appendChild(count);
        imageArea.appendChild(date);
        imageArea.appendChild(image);
        imageArea.appendChild(deleteBtn);

        card.appendChild(imageArea);
        card.appendChild(createHistoryPredictionArea(item));

        historyContainer.appendChild(card);
    });
}

// ---------- 초기 실행 ----------

createHistoryStats();
createHistoryToolbar();
createPromptStatsSection();
renderHistory();

if (window.CatchAuth && window.CatchAuth.getUser()) {
    loadHistory();
}

window.CatchHistory = { reload: loadHistory };
