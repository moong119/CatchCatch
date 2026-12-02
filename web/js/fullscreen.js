// 그림판 전체화면
// - 지원하는 브라우저: Fullscreen API로 그림판 영역만 전체화면
// - 지원하지 않는 브라우저(아이폰 Safari 등): 화면을 꽉 채우는 CSS 모드로 대체
// - 전체화면에서는 캔버스 비율(7:4)을 유지한 채 남는 공간에 맞춰 최대한 크게 키운다
(function () {
    const gameContainer = document.getElementById("gameContainer");
    const canvasStage = document.getElementById("canvasStage");
    const drawingCanvasEl = document.getElementById("drawingCanvas");
    const fullscreenBtn = document.getElementById("fullscreenBtn");

    const config = window.CATCHCATCH_CONFIG || {};
    const RATIO = (config.CANVAS_LOGICAL_WIDTH || 700) / (config.CANVAS_LOGICAL_HEIGHT || 400);

    let pseudoFullscreen = false;

    function nativeFullscreenElement() {
        return document.fullscreenElement || document.webkitFullscreenElement || null;
    }

    function supportsNativeFullscreen() {
        return Boolean(
            gameContainer.requestFullscreen || gameContainer.webkitRequestFullscreen
        );
    }

    function isFullscreen() {
        return nativeFullscreenElement() === gameContainer || pseudoFullscreen;
    }

    // 전체화면일 때 캔버스 크기를 남은 공간에 맞춘다
    function fitCanvas() {
        if (!isFullscreen()) {
            drawingCanvasEl.style.width = "";
            drawingCanvasEl.style.height = "";
            return;
        }

        const availableWidth = canvasStage.clientWidth;
        const availableHeight = canvasStage.clientHeight;

        if (availableWidth <= 0 || availableHeight <= 0) return;

        let width = availableWidth;
        let height = width / RATIO;

        if (height > availableHeight) {
            height = availableHeight;
            width = height * RATIO;
        }

        drawingCanvasEl.style.width = Math.floor(width) + "px";
        drawingCanvasEl.style.height = Math.floor(height) + "px";
    }

    function updateUi() {
        const active = isFullscreen();

        gameContainer.classList.toggle("is-fullscreen", active);
        document.body.classList.toggle("drawing-fullscreen", active);

        fullscreenBtn.textContent = active ? "전체화면 종료" : "전체화면";
        fullscreenBtn.setAttribute("aria-pressed", String(active));

        // 레이아웃이 바뀐 다음 프레임에 크기 계산
        requestAnimationFrame(fitCanvas);
    }

    async function enter() {
        if (supportsNativeFullscreen()) {
            try {
                if (gameContainer.requestFullscreen) {
                    await gameContainer.requestFullscreen({ navigationUI: "hide" });
                } else {
                    gameContainer.webkitRequestFullscreen();
                }

                // 휴대폰이면 가로 화면으로 고정 시도 (지원하는 기기만)
                if (screen.orientation && screen.orientation.lock && window.innerWidth < 900) {
                    screen.orientation.lock("landscape").catch(() => {});
                }
                return;
            } catch (error) {
                // 실패하면 아래 CSS 방식으로 대체
            }
        }

        pseudoFullscreen = true;
        updateUi();
    }

    async function exit() {
        if (pseudoFullscreen) {
            pseudoFullscreen = false;
            updateUi();
            return;
        }

        if (screen.orientation && screen.orientation.unlock) {
            try { screen.orientation.unlock(); } catch (error) { /* 무시 */ }
        }

        try {
            if (document.exitFullscreen) {
                await document.exitFullscreen();
            } else if (document.webkitExitFullscreen) {
                document.webkitExitFullscreen();
            }
        } catch (error) {
            updateUi();
        }
    }

    function toggle() {
        if (isFullscreen()) {
            exit();
        } else {
            enter();
        }
    }

    fullscreenBtn.addEventListener("click", toggle);

    document.addEventListener("fullscreenchange", updateUi);
    document.addEventListener("webkitfullscreenchange", updateUi);

    // CSS 전체화면 모드에서도 ESC로 나갈 수 있게
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && pseudoFullscreen) {
            exit();
        }
    });

    window.addEventListener("resize", fitCanvas);
    window.addEventListener("orientationchange", () => setTimeout(fitCanvas, 200));

    if (window.ResizeObserver) {
        new ResizeObserver(fitCanvas).observe(canvasStage);
    }

    window.CatchFullscreen = {
        isActive: isFullscreen,
        exit: exit
    };
})();
