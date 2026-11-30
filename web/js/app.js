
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
function createSubmissionImage() {
    const exportCanvas = document.createElement("canvas");

    exportCanvas.width = drawingCanvas.width;
    exportCanvas.height = drawingCanvas.height;

    const exportCtx = exportCanvas.getContext("2d");

    exportCtx.fillStyle = "#ffffff";
    exportCtx.fillRect(
        0,
        0,
        exportCanvas.width,
        exportCanvas.height
    );

    exportCtx.drawImage(drawingCanvas, 0, 0);

    return exportCanvas.toDataURL("image/png");
}

// 제출 버튼
submitBtn.addEventListener("click", () => {
    if (isSubmitting) {
        return;
    }

    // 빈 그림 제출 방지
    if (!hasDrawing()) {
        alert("먼저 그림을 그려주세요!");
        return;
    }

    // 제출 전 확인
    const confirmSubmit = confirm(
        "현재 그림을 제출하시겠습니까?"
    );

    if (!confirmSubmit) {
        return;
    }

    isSubmitting = true;
    submitBtn.disabled = true;

    const originalButtonText = submitBtn.textContent;
    submitBtn.textContent = "제출 중...";

    try {
        const currentPrompt =
            document.getElementById("prompt").textContent;

        const imageData = createSubmissionImage();

        // 이전 기록에 제출 내용 저장
        addHistory(currentPrompt, imageData);

        // 제출한 그림 결과 영역에 표시
        showSubmittedImage(currentPrompt, imageData);

        // 제출 완료 팝업
        alert("그림이 정상적으로 제출되었습니다!");

    } catch (error) {
        console.error("그림 제출 오류:", error);

        alert(
            "그림 제출 중 오류가 발생했습니다. 다시 시도해주세요."
        );

    } finally {
        isSubmitting = false;
        submitBtn.disabled = false;
        submitBtn.textContent = originalButtonText;
    }
});
