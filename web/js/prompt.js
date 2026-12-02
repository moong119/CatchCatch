
const prompts = [
    "사과", "바나나", "자동차", "자전거", "비행기",
    "기차", "배", "집", "나무", "꽃",
    "해", "달", "별", "구름", "산",
    "물고기", "고양이", "강아지", "새", "토끼",
    "거북이", "코끼리", "사자", "곰", "나비",
    "우산", "시계", "안경", "의자", "책",
    "컵", "열쇠", "전화기", "컴퓨터", "카메라",
    "모자", "신발", "피자", "케이크", "하트"
];

const promptElement = document.getElementById("prompt");
const newPromptBtn = document.getElementById("newPromptBtn");

// 계정마다 제시어 사용 기록을 따로 저장한다
const scopedPromptKey = (key) =>
    window.CatchAuth ? window.CatchAuth.userScopedKey(key) : key;

const PROMPT_STORAGE_KEY = scopedPromptKey("catchcatch_used_prompts");
const PROMPT_ISSUE_COUNTS_KEY = scopedPromptKey("catchcatch_prompt_issue_counts");

// 저장된 제시어 목록 불러오기
function loadUsedPrompts() {
    try {
        const saved = JSON.parse(
            localStorage.getItem(PROMPT_STORAGE_KEY)
        );

        if (Array.isArray(saved)) {
            return saved.filter(prompt => prompts.includes(prompt));
        }
    } catch (error) {
        console.error("제시어 기록 불러오기 오류:", error);
    }

    return [];
}

// 제시어별 받은 횟수 불러오기
function loadPromptIssueCounts() {
    try {
        const saved = JSON.parse(
            localStorage.getItem(PROMPT_ISSUE_COUNTS_KEY)
        );

        return saved && typeof saved === "object" && !Array.isArray(saved)
            ? saved
            : {};
    } catch (error) {
        console.error("제시어 받은 횟수 불러오기 오류:", error);
        return {};
    }
}

let usedPrompts = loadUsedPrompts();
let promptIssueCounts = loadPromptIssueCounts();
let currentPrompt = "";

// 제시어 사용 현황 표시 영역 생성
function createPromptCounter() {
    const counter = document.createElement("span");

    counter.id = "promptCounter";
    counter.style.fontSize = "13px";
    counter.style.color = "#888";
    counter.style.marginLeft = "5px";

    const promptHeader = document.querySelector(".prompt-header");

    promptHeader.appendChild(counter);

    updatePromptCounter();
}

// 사용 현황 갱신
function updatePromptCounter() {
    const counter = document.getElementById("promptCounter");

    if (counter) {
        counter.textContent =
            `사용한 제시어 ${usedPrompts.length}/${prompts.length}`;
    }
}

// 사용한 제시어 저장
function saveUsedPrompts() {
    localStorage.setItem(
        PROMPT_STORAGE_KEY,
        JSON.stringify(usedPrompts)
    );

    updatePromptCounter();
}

// 제시어 받은 횟수 저장
function savePromptIssueCounts() {
    localStorage.setItem(
        PROMPT_ISSUE_COUNTS_KEY,
        JSON.stringify(promptIssueCounts)
    );
}

// 새로운 제시어 선택
function selectRandomPrompt(showResetMessage = true) {

    let availablePrompts = prompts.filter(
        prompt => !usedPrompts.includes(prompt)
    );

    // 모든 제시어를 사용했다면 기록 초기화
    if (availablePrompts.length === 0) {
        usedPrompts = [];

        availablePrompts = [...prompts];

        if (showResetMessage) {
            alert(
                "모든 제시어를 사용했습니다.\n" +
                "제시어 목록을 다시 시작합니다!"
            );
        }
    }

    // 무작위 제시어 선택
    const randomIndex = Math.floor(
        Math.random() * availablePrompts.length
    );

    currentPrompt = availablePrompts[randomIndex];

    usedPrompts.push(currentPrompt);

    promptElement.textContent = currentPrompt;

    // 제시어 받은 횟수 증가
    promptIssueCounts[currentPrompt] =
        (Number(promptIssueCounts[currentPrompt]) || 0) + 1;

    saveUsedPrompts();
    savePromptIssueCounts();
}

// 새 제시어 받기
function changePrompt() {

    // 그림이 그려져 있는지 확인
    if (hasDrawing()) {
        const confirmChange = confirm(
            "현재 작성 중인 그림이 있습니다.\n" +
            "그림을 지우고 새로운 제시어를 받으시겠습니까?"
        );

        if (!confirmChange) {
            return;
        }
    }

    // 새로운 제시어 선택
    selectRandomPrompt();

    // 그림판 초기화
    resetCanvas();

    // 결과 메시지 초기화
    document.getElementById("result").textContent =
        "그림을 제출하면 결과가 표시됩니다.";
}

// 페이지 최초 실행
createPromptCounter();
selectRandomPrompt(false);

// 버튼 클릭 이벤트
newPromptBtn.addEventListener("click", changePrompt);
