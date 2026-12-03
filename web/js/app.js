
const submitBtn = document.getElementById("submitBtn");
const drawingCanvas = document.getElementById("drawingCanvas");

let isSubmitting = false;

// 캔버스에 실제 그림이 있는지 확인
function hasDrawing() {
    const ctx = drawingCanvas.getContext("2d");

    const imageData = ctx.getImageData(
        0,
        0,
        drawingCanvas.width,
        drawingCanvas.height
    );

    const pixels = imageData.data;

    for (let i = 3; i < pixels.length; i += 4) {
        if (pixels[i] > 0) {
            return true;
        }
    }

    return false;
}

// 흰색 배경이 적용된 제출 이미지 생성
// 캔버스는 고해상도(2배)로 그리지만 제출은 논리 크기(700×400)로 줄여 보낸다
function createSubmissionImage() {
    return exportCanvasImage();
}

// 오류 종류별로 사용자에게 보여 줄 문구
const SUBMIT_ERROR_MESSAGES = {
    ai_timeout: "AI 응답이 늦어 채점하지 못했어요. 잠시 후 다시 제출해주세요.",
    ai_invalid_output: "AI 응답이 올바르지 않아 채점하지 못했어요. 다시 제출해주세요.",
    ai_rate_limited: "지금 사용자가 많아요. 잠시 후 다시 제출해주세요.",
    ai_not_configured: "서버에 AI API 키가 설정되지 않았어요. (local_data/gemini-api-key.txt 확인)",
    network_error: "서버에 연결할 수 없어요. 서버가 켜져 있는지 확인해주세요."
};

// 제출 버튼
submitBtn.addEventListener("click", async () => {
    if (isSubmitting) {
        return;
    }

    // 전체화면에서 제출하면 결과가 아래에 표시되므로 먼저 전체화면을 끈다
    if (window.CatchFullscreen && window.CatchFullscreen.isActive()) {
        window.CatchFullscreen.exit();
    }

    const prompt = getCurrentPrompt();

    if (!prompt) {
        alert("제시어를 아직 받지 못했습니다. [새 제시어 받기]를 눌러주세요.");
        return;
    }

    // 빈 그림 제출 방지 (서버도 한 번 더 확인한다)
    if (!hasDrawing()) {
        alert("먼저 그림을 그려주세요!");
        return;
    }

    if (!confirm("현재 그림을 제출하시겠습니까?")) {
        return;
    }

    isSubmitting = true;
    submitBtn.disabled = true;

    const originalButtonText = submitBtn.textContent;
    submitBtn.textContent = "채점 중...";

    const imageData = createSubmissionImage();

    showSubmittedImage(prompt.name, imageData);
    document.querySelector(".result-container").scrollIntoView({ behavior: "smooth", block: "start" });

    try {
        const result = await window.CatchAuth.apiRequest("/predict", {
            method: "POST",
            body: {
                image_base64: imageData,
                prompt_label: prompt.label
            }
        });

        showPredictionResult(result);

        // 서버에 저장된 기록을 다시 불러온다
        if (window.CatchHistory) {
            window.CatchHistory.reload();
        }

    } catch (error) {
        console.error("그림 제출 오류:", error);

        const message =
            SUBMIT_ERROR_MESSAGES[error && error.type] ||
            (error && error.message) ||
            "그림 제출 중 오류가 발생했습니다. 다시 시도해주세요.";

        showPredictionError(message);

    } finally {
        isSubmitting = false;
        submitBtn.disabled = false;
        submitBtn.textContent = originalButtonText;
    }
});
