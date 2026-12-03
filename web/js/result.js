// 현재 제출한 그림과 AI 채점 결과 표시

const resultContainer = document.getElementById("result");

const RESULT_EMPTY_TEXT = "그림을 제출하면 결과가 표시됩니다.";

// 점수 막대 하나 (기록 화면에서도 같이 쓴다)
function createScoreRow(prediction, index, highlightLabel) {
    const item = document.createElement("div");
    item.className = "score-row";

    const label = document.createElement("div");
    label.className = "score-row-label";

    const name = document.createElement("span");
    name.textContent = `${index + 1}위 ${prediction.name}`;

    if (prediction.label === highlightLabel) {
        name.classList.add("is-prompt");
        name.title = "제시어";
    }

    const score = document.createElement("span");
    score.textContent = `${prediction.score}점`;

    label.appendChild(name);
    label.appendChild(score);

    const barBackground = document.createElement("div");
    barBackground.className = "score-bar-background";

    const bar = document.createElement("div");
    bar.className = "score-bar" + (index === 0 ? " is-first" : "");
    bar.style.width = `${Math.max(0, Math.min(100, prediction.score))}%`;

    barBackground.appendChild(bar);
    item.appendChild(label);
    item.appendChild(barBackground);

    return item;
}

// 합격 / 불합격 배지
function createVerdictBadge(result) {
    const status = document.createElement("div");
    status.className = "verdict " + (result.passed ? "is-pass" : "is-fail");

    const title = document.createElement("strong");
    title.textContent = result.passed ? "합격!" : "불합격";

    const message = document.createElement("span");
    message.textContent = result.message || "";

    status.appendChild(title);
    status.appendChild(message);

    return status;
}

// 제출한 그림 표시 + 채점 중 표시
function showSubmittedImage(promptName, imageData) {
    resultContainer.innerHTML = "";

    const wrapper = document.createElement("div");
    wrapper.className = "result-layout";

    const imageArea = document.createElement("div");
    imageArea.className = "result-image-area";

    const imageTitle = document.createElement("h3");
    imageTitle.textContent = `제출한 그림: ${promptName}`;

    const image = document.createElement("img");
    image.src = imageData;
    image.alt = `${promptName} 제출 그림`;
    image.className = "result-image";

    imageArea.appendChild(imageTitle);
    imageArea.appendChild(image);

    const predictionArea = document.createElement("div");
    predictionArea.id = "predictionArea";
    predictionArea.className = "result-prediction-area";

    const title = document.createElement("h3");
    title.textContent = "AI 채점 결과";

    const waiting = document.createElement("div");
    waiting.className = "result-waiting";

    const spinner = document.createElement("div");
    spinner.className = "spinner";
    spinner.setAttribute("aria-hidden", "true");

    const waitingText = document.createElement("p");
    waitingText.textContent = "AI가 채점하고 있어요...";

    waiting.appendChild(spinner);
    waiting.appendChild(waitingText);

    predictionArea.appendChild(title);
    predictionArea.appendChild(waiting);

    wrapper.appendChild(imageArea);
    wrapper.appendChild(predictionArea);

    resultContainer.appendChild(wrapper);
}

// 채점 결과 표시
function showPredictionResult(result) {
    const predictionArea = document.getElementById("predictionArea");
    if (!predictionArea) return;

    predictionArea.innerHTML = "";

    const title = document.createElement("h3");
    title.textContent = "AI 채점 결과";

    predictionArea.appendChild(title);
    predictionArea.appendChild(createVerdictBadge(result));

    result.top3.forEach((prediction, index) => {
        predictionArea.appendChild(createScoreRow(prediction, index, result.prompt_label));
    });

    const rule = document.createElement("p");
    rule.className = "result-rule";
    rule.textContent = `합격 기준: 1등이 제시어(단독) · ${result.min_score}점 이상`;

    predictionArea.appendChild(rule);
}

// 채점 실패 표시
function showPredictionError(message) {
    const predictionArea = document.getElementById("predictionArea");

    if (!predictionArea) {
        resultContainer.textContent = message;
        return;
    }

    predictionArea.innerHTML = "";

    const title = document.createElement("h3");
    title.textContent = "AI 채점 결과";

    const box = document.createElement("div");
    box.className = "result-error";
    box.textContent = message;

    predictionArea.appendChild(title);
    predictionArea.appendChild(box);
}

// 결과 영역 초기화
function resetResult() {
    resultContainer.textContent = RESULT_EMPTY_TEXT;
}
