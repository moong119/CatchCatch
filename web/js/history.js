
const historyContainer = document.getElementById("history");
const historyCount = document.getElementById("historyCount");
const deleteAllHistoryBtn = document.getElementById("deleteAllHistoryBtn");
const historySearch = document.getElementById("historySearch");

// 계정마다 기록을 따로 저장한다
const STORAGE_KEY = window.CatchAuth
    ? window.CatchAuth.userScopedKey("catchcatch_history")
    : "catchcatch_history";

let submissionHistory = JSON.parse(
    localStorage.getItem(STORAGE_KEY) || "[]"
);

let currentFilter = "all";
let currentSort = "newest";

// 전체 통계 영역 생성
function createHistoryStats() {
    const statsContainer = document.createElement("div");

    statsContainer.id = "historyStats";
    statsContainer.style.display = "grid";
    statsContainer.style.gridTemplateColumns =
        "repeat(auto-fit, minmax(130px, 1fr))";
    statsContainer.style.gap = "12px";
    statsContainer.style.marginBottom = "20px";

    historyContainer.parentElement.insertBefore(
        statsContainer,
        historyContainer.parentElement.firstChild
    );

    renderHistoryStats();
}

// 통계 카드 생성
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

// 전체 통계 갱신
function renderHistoryStats() {
    const statsContainer = document.getElementById("historyStats");

    if (!statsContainer) return;

    const total = submissionHistory.length;

    const correct = submissionHistory.filter(
        item => item.predictions &&
            item.predictions.length > 0 &&
            item.isCorrect === true
    ).length;

    const incorrect = submissionHistory.filter(
        item => item.predictions &&
            item.predictions.length > 0 &&
            item.isCorrect === false
    ).length;

    const pending = total - correct - incorrect;
    const analyzed = correct + incorrect;

    const accuracy = analyzed > 0
        ? (correct / analyzed) * 100
        : 0;

    statsContainer.innerHTML = "";

    statsContainer.appendChild(
        createStatCard("전체 제출", `${total}회`, "#7048e8")
    );

    statsContainer.appendChild(
        createStatCard("정답", `${correct}회`, "#2f9e63")
    );

    statsContainer.appendChild(
        createStatCard("오답", `${incorrect}회`, "#e05252")
    );

    statsContainer.appendChild(
        createStatCard("분석 대기", `${pending}회`, "#d69e36")
    );

    statsContainer.appendChild(
        createStatCard("정답률", `${accuracy.toFixed(1)}%`, "#7048e8")
    );
}

// 제시어별 통계 계산
function getPromptStats() {
    const promptStats = {};

    submissionHistory.forEach(item => {
        if (!promptStats[item.prompt]) {
            promptStats[item.prompt] = {
                prompt: item.prompt,
                total: 0,
                correct: 0,
                incorrect: 0,
                pending: 0
            };
        }

        const stats = promptStats[item.prompt];

        stats.total++;

        if (item.predictions && item.predictions.length > 0) {
            if (item.isCorrect === true) {
                stats.correct++;
            } else if (item.isCorrect === false) {
                stats.incorrect++;
            } else {
                stats.pending++;
            }
        } else {
            stats.pending++;
        }
    });

    return Object.values(promptStats).map(stats => {
        const analyzed = stats.correct + stats.incorrect;

        return {
            ...stats,
            accuracy: analyzed > 0
                ? (stats.correct / analyzed) * 100
                : 0
        };
    });
}

// 제시어별 통계 영역 생성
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

    // 통계 보기 / 닫기 버튼
    const toggleButton = document.createElement("button");

    toggleButton.type = "button";
    toggleButton.textContent = "통계 보기";
    toggleButton.setAttribute("aria-expanded", "false");
    toggleButton.style.padding = "8px 16px";
    toggleButton.style.fontSize = "13px";
    toggleButton.style.whiteSpace = "nowrap";

    // 통계 정렬 선택
    const sortSelect = document.createElement("select");

    sortSelect.style.padding = "8px";
    sortSelect.style.border = "1px solid #ddd";
    sortSelect.style.borderRadius = "8px";

    [
        { value: "total", label: "제출 횟수순" },
        { value: "accuracy", label: "정답률순" },
        { value: "name", label: "제시어순" }
    ].forEach(option => {
        const element = document.createElement("option");
        element.value = option.value;
        element.textContent = option.label;
        sortSelect.appendChild(element);
    });

    sortSelect.value = "total";

    sortSelect.addEventListener("change", () => {
        renderPromptStats(sortSelect.value);
    });

    // 통계 표시 여부 전환
    const tableWrapper = document.createElement("div");

    tableWrapper.id = "promptStatsTable";
    tableWrapper.style.overflowX = "auto";
    tableWrapper.style.display = "none";

    sortSelect.style.display = "none";

    toggleButton.addEventListener("click", () => {
        const isHidden = tableWrapper.style.display === "none";

        tableWrapper.style.display = isHidden ? "block" : "none";
        sortSelect.style.display = isHidden ? "inline-block" : "none";

        toggleButton.textContent = isHidden
            ? "통계 닫기"
            : "통계 보기";

        toggleButton.setAttribute(
            "aria-expanded",
            String(isHidden)
        );
    });

    header.appendChild(title);
    header.appendChild(toggleButton);
    header.appendChild(sortSelect);

    section.appendChild(header);
    section.appendChild(tableWrapper);

    const toolbar = historyContainer.parentElement.querySelector(
        "[data-history-toolbar]"
    );

    if (toolbar) {
        toolbar.after(section);
    } else {
        historyContainer.before(section);
    }

    renderPromptStats("total");
}

// 제시어별 통계 표시
function renderPromptStats(sortType = "total") {
    const tableWrapper = document.getElementById("promptStatsTable");

    if (!tableWrapper) return;

    let stats = getPromptStats();

    if (sortType === "total") {
        stats.sort((a, b) => b.total - a.total);
    } else if (sortType === "accuracy") {
        stats.sort((a, b) => b.accuracy - a.accuracy);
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
    table.style.minWidth = "550px";

    const headers = [
        "제시어",
        "제출 횟수",
        "정답",
        "오답",
        "분석 대기",
        "정답률"
    ];

    const thead = document.createElement("thead");
    const headerRow = document.createElement("tr");

    headers.forEach(label => {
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

        const values = [
            item.prompt,
            `${item.total}회`,
            `${item.correct}회`,
            `${item.incorrect}회`,
            `${item.pending}회`,
            item.correct + item.incorrect > 0
                ? `${item.accuracy.toFixed(1)}%`
                : "-"
        ];

        values.forEach((value, index) => {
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

// 기록 상단 도구 영역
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

    const filters = [
        { value: "all", label: "전체 기록" },
        { value: "correct", label: "정답" },
        { value: "incorrect", label: "오답" },
        { value: "pending", label: "분석 대기" }
    ];

    filters.forEach(filter => {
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
        { value: "oldest", label: "오래된순" }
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

    historyContainer.parentElement.insertBefore(
        toolbar,
        historyContainer
    );

    updateFilterButtons();
}

// 필터 버튼 표시
function updateFilterButtons() {
    const buttons = document.querySelectorAll("[data-filter]");

    buttons.forEach(button => {
        const selected =
            button.dataset.filter === currentFilter;

        button.style.backgroundColor =
            selected ? "#7048e8" : "#ffffff";

        button.style.color =
            selected ? "#ffffff" : "#7048e8";

        button.style.fontWeight =
            selected ? "bold" : "normal";
    });
}

function saveHistoryToStorage() {
    localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify(submissionHistory)
    );
}

// 기록 추가
function addHistory(prompt, imageData) {
    const historyItem = {
        prompt: prompt,
        image: imageData,
        date: new Date().toLocaleString("ko-KR"),
        createdAt: Date.now(),
        predictions: null,
        isCorrect: null
    };

    submissionHistory.unshift(historyItem);

    saveHistoryToStorage();
    renderHistory();

    return historyItem;
}

// 예측 결과 저장
function updateHistoryPrediction(prompt, predictions, isCorrect) {
    const item = submissionHistory.find(
        historyItem =>
            historyItem.prompt === prompt &&
            historyItem.predictions === null
    );

    if (!item) return;

    item.predictions = predictions;
    item.isCorrect = isCorrect;

    saveHistoryToStorage();
    renderHistory();
}

// 개별 기록 삭제
function deleteHistory(index) {
    submissionHistory.splice(index, 1);

    saveHistoryToStorage();
    renderHistory();
}

// 전체 기록 삭제
function deleteAllHistory() {
    const confirmed = confirm("모든 제출 기록을 삭제하시겠습니까?");

    if (!confirmed) return;

    submissionHistory = [];

    saveHistoryToStorage();
    renderHistory();
}

deleteAllHistoryBtn.addEventListener("click", () => {
    if (submissionHistory.length === 0) {
        alert("삭제할 기록이 없습니다.");
        return;
    }

    deleteAllHistory();
});

historySearch.addEventListener("input", renderHistory);

// 제시어별 제출 횟수
function getPromptCount(prompt) {
    return submissionHistory.filter(
        item => item.prompt === prompt
    ).length;
}

// AI 예측 결과 영역
function createHistoryPredictionArea(item) {
    const area = document.createElement("div");
    area.className = "history-prediction-area";

    const title = document.createElement("h3");
    title.textContent = "AI 예측 결과";

    area.appendChild(title);

    if (item.predictions && item.predictions.length > 0) {
        const status = document.createElement("div");

        status.className = "history-status";
        status.textContent = item.isCorrect
            ? "정답입니다!"
            : "아쉽지만 오답입니다.";

        status.style.backgroundColor = item.isCorrect
            ? "#e6f7ed"
            : "#fff0f0";

        status.style.color = item.isCorrect
            ? "#2f9e63"
            : "#e05252";

        area.appendChild(status);

        item.predictions.slice(0, 3).forEach((prediction, index) => {
            const confidence = Math.max(
                0,
                Math.min(100, Number(prediction.confidence) * 100)
            );

            const itemArea = document.createElement("div");
            itemArea.className = "history-prediction-item";

            const label = document.createElement("div");
            label.className = "history-prediction-label";

            const name = document.createElement("span");
            name.textContent = `${index + 1}위 ${prediction.label}`;

            const percentage = document.createElement("span");
            percentage.textContent = `${confidence.toFixed(1)}%`;

            label.appendChild(name);
            label.appendChild(percentage);

            const barBackground = document.createElement("div");
            barBackground.className = "history-bar-background";

            const bar = document.createElement("div");
            bar.className = "history-bar";
            bar.style.width = `${confidence}%`;

            if (index === 0) {
                bar.style.backgroundColor = "#7048e8";
            }

            barBackground.appendChild(bar);

            itemArea.appendChild(label);
            itemArea.appendChild(barBackground);

            area.appendChild(itemArea);
        });
    } else {
        const waitingBox = document.createElement("div");

        waitingBox.style.textAlign = "center";
        waitingBox.style.padding = "20px 5px";
        waitingBox.style.backgroundColor = "#f8f7ff";
        waitingBox.style.borderRadius = "10px";

        const icon = document.createElement("div");
        icon.textContent = "🤖";
        icon.style.fontSize = "35px";

        const message = document.createElement("p");
        message.textContent = "AI 분석 대기 중";
        message.style.color = "#7048e8";
        message.style.fontWeight = "bold";

        const description = document.createElement("p");
        description.textContent =
            "아직 예측 결과가 저장되지 않았습니다.";
        description.style.fontSize = "13px";
        description.style.color = "#777";

        waitingBox.appendChild(icon);
        waitingBox.appendChild(message);
        waitingBox.appendChild(description);

        area.appendChild(waitingBox);
    }

    return area;
}

// 필터 조건
function matchesFilter(item) {
    if (currentFilter === "correct") {
        return item.predictions && item.isCorrect === true;
    }

    if (currentFilter === "incorrect") {
        return item.predictions && item.isCorrect === false;
    }

    if (currentFilter === "pending") {
        return !item.predictions || item.predictions.length === 0;
    }

    return true;
}

// 기록 정렬
function sortHistory(history) {
    const sorted = [...history];

    if (currentSort === "oldest") {
        return sorted.reverse();
    }

    return sorted;
}

// 이전 기록 화면 갱신
function renderHistory() {
    historyCount.textContent = submissionHistory.length;

    renderHistoryStats();

    renderPromptStats(
        document.querySelector("#promptStatsSection select")?.value || "total"
    );

    historyContainer.innerHTML = "";

    if (submissionHistory.length === 0) {
        historyContainer.textContent = "아직 기록이 없습니다.";
        return;
    }

    const keyword = historySearch.value.trim().toLowerCase();

    const filteredHistory = submissionHistory
        .map((item, index) => ({
            ...item,
            originalIndex: index
        }))
        .filter(item =>
            item.prompt.toLowerCase().includes(keyword)
        )
        .filter(matchesFilter);

    const sortedHistory = sortHistory(filteredHistory);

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
        count.textContent =
            `이 제시어의 총 제출 횟수: ${getPromptCount(item.prompt)}회`;

        const date = document.createElement("p");
        date.className = "history-date";
        date.textContent = item.date;

        const image = document.createElement("img");
        image.src = item.image;
        image.alt = `${item.prompt} 그림`;
        image.className = "history-image";

        const deleteBtn = document.createElement("button");
        deleteBtn.textContent = "기록 삭제";
        deleteBtn.className = "history-delete-btn";

        deleteBtn.addEventListener("click", () => {
            const confirmed = confirm("이 기록을 삭제하시겠습니까?");

            if (confirmed) {
                deleteHistory(item.originalIndex);
            }
        });

        imageArea.appendChild(title);
        imageArea.appendChild(count);
        imageArea.appendChild(date);
        imageArea.appendChild(image);
        imageArea.appendChild(deleteBtn);

        const predictionArea = createHistoryPredictionArea(item);

        card.appendChild(imageArea);
        card.appendChild(predictionArea);

        historyContainer.appendChild(card);
    });
}

// 초기 실행
createHistoryStats();
createHistoryToolbar();
createPromptStatsSection();
renderHistory();
