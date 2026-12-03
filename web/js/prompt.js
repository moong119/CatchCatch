// 제시어
// - 제시어 목록은 서버(prompts/labels_v1.json)가 관리한다: GET /prompts
// - 새 제시어는 서버가 무작위로 골라 준다: GET /prompt?exclude=...
// - 이미 받은 제시어 기록만 브라우저(계정별)에 저장해 겹치지 않게 한다.

const promptElement = document.getElementById("prompt");
const newPromptBtn = document.getElementById("newPromptBtn");

// 계정마다 제시어 사용 기록을 따로 저장한다
const scopedPromptKey = (key) =>
    window.CatchAuth ? window.CatchAuth.userScopedKey(key) : key;

const PROMPT_STORAGE_KEY = scopedPromptKey("catchcatch_used_prompt_labels");

let promptList = [];          // [{ label: "apple", name: "사과" }, ...]
let usedPrompts = loadUsedPrompts();
let currentPrompt = null;     // { label, name }
let promptLoading = false;

function loadUsedPrompts() {
    try {
        const saved = JSON.parse(localStorage.getItem(PROMPT_STORAGE_KEY));
        return Array.isArray(saved) ? saved : [];
    } catch (error) {
        return [];
    }
}

function saveUsedPrompts() {
    localStorage.setItem(PROMPT_STORAGE_KEY, JSON.stringify(usedPrompts));
    updatePromptCounter();
}

// 제시어 사용 현황 표시 영역 생성
function createPromptCounter() {
    const counter = document.createElement("span");

    counter.id = "promptCounter";
    counter.style.fontSize = "13px";
    counter.style.color = "#888";
    counter.style.marginLeft = "5px";

    document.querySelector(".prompt-header").appendChild(counter);
}

function updatePromptCounter() {
    const counter = document.getElementById("promptCounter");

    if (counter && promptList.length > 0) {
        const used = usedPrompts.filter(label =>
            promptList.some(prompt => prompt.label === label)
        ).length;

        counter.textContent = `사용한 제시어 ${used}/${promptList.length}`;
    }
}

function setPromptText(text, isError) {
    promptElement.textContent = text;
    promptElement.classList.toggle("prompt-error", Boolean(isError));
}

// 현재 제시어 (app.js에서 제출할 때 사용)
function getCurrentPrompt() {
    return currentPrompt;
}

async function loadPromptList() {
    const body = await window.CatchAuth.apiRequest("/prompts");
    promptList = body.prompts;

    // 목록에서 빠진 제시어 기록은 정리
    usedPrompts = usedPrompts.filter(label =>
        promptList.some(prompt => prompt.label === label)
    );
}

// 새로운 제시어 받기 (서버가 무작위로 고른다)
async function selectRandomPrompt(showResetMessage = true) {
    if (promptLoading) return;

    promptLoading = true;
    newPromptBtn.disabled = true;

    try {
        if (promptList.length === 0) {
            await loadPromptList();
        }

        // 모든 제시어를 다 받았으면 처음부터 다시
        if (usedPrompts.length >= promptList.length) {
            usedPrompts = [];

            if (showResetMessage) {
                alert("모든 제시어를 사용했습니다.\n제시어 목록을 다시 시작합니다!");
            }
        }

        const query = encodeURIComponent(usedPrompts.join(","));
        currentPrompt = await window.CatchAuth.apiRequest("/prompt?exclude=" + query);

        if (!usedPrompts.includes(currentPrompt.label)) {
            usedPrompts.push(currentPrompt.label);
        }

        setPromptText(currentPrompt.name, false);
        saveUsedPrompts();

    } catch (error) {
        currentPrompt = null;
        setPromptText("불러오기 실패", true);
        console.error("제시어 불러오기 오류:", error);

        if (error && error.type === "backend_required") {
            document.getElementById("result").textContent = error.message;
        }

    } finally {
        promptLoading = false;
        newPromptBtn.disabled = false;
    }
}

// 새 제시어 받기 버튼
async function changePrompt() {
    if (hasDrawing()) {
        const confirmChange = confirm(
            "현재 작성 중인 그림이 있습니다.\n" +
            "그림을 지우고 새로운 제시어를 받으시겠습니까?"
        );

        if (!confirmChange) return;
    }

    await selectRandomPrompt();

    resetCanvas();
    resetResult();
}

// 페이지 최초 실행 (로그인한 경우에만)
createPromptCounter();

if (window.CatchAuth && window.CatchAuth.getUser()) {
    setPromptText("불러오는 중...", false);
    selectRandomPrompt(false);
}

newPromptBtn.addEventListener("click", changePrompt);
