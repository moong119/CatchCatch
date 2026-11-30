
const resultContainer = document.getElementById("result");

let currentSubmissionPrompt = "";

// 제출한 그림과 AI 예측 결과 표시
function showSubmittedImage(prompt, imageData) {
    currentSubmissionPrompt = prompt;

    resultContainer.innerHTML = "";

    const wrapper = document.createElement("div");
    wrapper.style.display = "flex";
    wrapper.style.alignItems = "stretch";
    wrapper.style.gap = "20px";
    wrapper.style.width = "100%";

    // 왼쪽 그림 영역 70%
    const imageArea = document.createElement("div");
    imageArea.style.flex = "7";
    imageArea.style.minWidth = "0";

    const imageTitle = document.createElement("h3");
    imageTitle.textContent = `제출한 그림: ${prompt}`;

    const image = document.createElement("img");
    image.src = imageData;
    image.alt = `${prompt} 제출 그림`;
    image.style.width = "100%";
    image.style.backgroundColor = "white";
    image.style.border = "1px solid #ddd";
    image.style.borderRadius = "10px";

    imageArea.appendChild(imageTitle);
    imageArea.appendChild(image);

    // 오른쪽 AI 결과 영역 30%
    const predictionArea = document.createElement("div");
    predictionArea.id = "predictionArea";
    predictionArea.style.flex = "3";
    predictionArea.style.minWidth = "0";
    predictionArea.style.padding = "18px";
    predictionArea.style.backgroundColor = "#ffffff";
    predictionArea.style.border = "1px solid #e0dcf5";
    predictionArea.style.borderRadius = "10px";
    predictionArea.style.display = "flex";
    predictionArea.style.flexDirection = "column";
    predictionArea.style.justifyContent = "space-between";
    predictionArea.style.textAlign = "left";

    const predictionTitle = document.createElement("h3");
    predictionTitle.textContent = "AI 예측 결과";
    predictionTitle.style.color = "#7048e8";
    predictionTitle.style.marginTop = "0";

    const waitingBox = document.createElement("div");
    waitingBox.style.textAlign = "center";
    waitingBox.style.padding = "20px 5px";
    waitingBox.style.backgroundColor = "#f8f7ff";
    waitingBox.style.borderRadius = "10px";

    const waitingIcon = document.createElement("div");
    waitingIcon.textContent = "🤖";
    waitingIcon.style.fontSize = "38px";
    waitingIcon.style.marginBottom = "10px";

    const waitingText = document.createElement("p");
    waitingText.textContent = "AI 분석 대기 중";
    waitingText.style.fontWeight = "bold";
    waitingText.style.color = "#7048e8";

    const waitingDescription = document.createElement("p");
    waitingDescription.textContent =
        "그림을 분석하면 예측 결과와 확률을 확인할 수 있습니다.";
    waitingDescription.style.fontSize = "13px";
    waitingDescription.style.color = "#777";
    waitingDescription.style.lineHeight = "1.5";

    waitingBox.appendChild(waitingIcon);
    waitingBox.appendChild(waitingText);
    waitingBox.appendChild(waitingDescription);

    const testButton = document.createElement("button");
    testButton.textContent = "예측 결과 보기";
    testButton.style.width = "100%";
    testButton.style.marginTop = "15px";

    testButton.addEventListener("click", () => {
        const testPredictions = [
            { label: "사과", confidence: 0.85 },
            { label: "토마토", confidence: 0.10 },
            { label: "복숭아", confidence: 0.05 }
        ];

        const isCorrect = prompt === testPredictions[0].label;

        showPredictionResult(testPredictions, isCorrect);
    });

    predictionArea.appendChild(predictionTitle);
    predictionArea.appendChild(waitingBox);
    predictionArea.appendChild(testButton);

    wrapper.appendChild(imageArea);
    wrapper.appendChild(predictionArea);

    resultContainer.appendChild(wrapper);
}

// AI 예측 결과 표시 및 기록 저장
function showPredictionResult(predictions, isCorrect) {
    const predictionArea =
        document.getElementById("predictionArea");

    if (!predictionArea) return;

    predictionArea.innerHTML = "";

    const title = document.createElement("h3");
    title.textContent = "AI 예측 결과";
    title.style.color = "#7048e8";
    title.style.marginTop = "0";

    const status = document.createElement("div");
    status.textContent = isCorrect
        ? "정답입니다!"
        : "아쉽지만 오답입니다.";

    status.style.padding = "12px 5px";
    status.style.textAlign = "center";
    status.style.fontWeight = "bold";
    status.style.fontSize = "16px";
    status.style.borderRadius = "8px";
    status.style.backgroundColor =
        isCorrect ? "#e6f7ed" : "#fff0f0";
    status.style.color =
        isCorrect ? "#2f9e63" : "#e05252";

    predictionArea.appendChild(title);
    predictionArea.appendChild(status);

    predictions.slice(0, 3).forEach((prediction, index) => {
        const item = document.createElement("div");
        item.style.marginTop = "18px";

        const label = document.createElement("div");
        label.style.display = "flex";
        label.style.justifyContent = "space-between";
        label.style.gap = "5px";
        label.style.fontSize = "13px";
        label.style.marginBottom = "7px";

        const name = document.createElement("span");
        name.textContent = `${index + 1}위 ${prediction.label}`;

        const percentage = document.createElement("span");
        percentage.textContent =
            `${(prediction.confidence * 100).toFixed(1)}%`;

        const barBackground = document.createElement("div");
        barBackground.style.width = "100%";
        barBackground.style.height = "10px";
        barBackground.style.backgroundColor = "#eee";
        barBackground.style.borderRadius = "10px";
        barBackground.style.overflow = "hidden";

        const bar = document.createElement("div");
        const confidence = Math.max(
            0,
            Math.min(100, prediction.confidence * 100)
        );

        bar.style.width = `${confidence}%`;
        bar.style.height = "100%";
        bar.style.backgroundColor =
            index === 0 ? "#7048e8" : "#a78bfa";
        bar.style.borderRadius = "10px";

        barBackground.appendChild(bar);
        label.appendChild(name);
        label.appendChild(percentage);

        item.appendChild(label);
        item.appendChild(barBackground);

        predictionArea.appendChild(item);
    });

    // 예측 결과를 이전 기록에도 저장
    updateHistoryPrediction(
        currentSubmissionPrompt,
        predictions,
        isCorrect
    );
}

// 결과 영역 초기화
function resetResult() {
    currentSubmissionPrompt = "";

    resultContainer.textContent =
        "그림을 제출하면 결과가 표시됩니다.";
}
