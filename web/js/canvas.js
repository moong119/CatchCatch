const canvas = document.getElementById("drawingCanvas");
const ctx = canvas.getContext("2d");

// 캔버스는 논리 크기(700×400)로 좌표를 계산하고,
// 실제 픽셀은 2배(1400×800)로 그려 태블릿·전체화면에서도 선이 흐려지지 않게 한다.
const CANVAS_CONFIG = window.CATCHCATCH_CONFIG || {};
const LOGICAL_WIDTH = CANVAS_CONFIG.CANVAS_LOGICAL_WIDTH || 700;
const LOGICAL_HEIGHT = CANVAS_CONFIG.CANVAS_LOGICAL_HEIGHT || 400;
const CANVAS_SCALE = canvas.width / LOGICAL_WIDTH;

ctx.setTransform(CANVAS_SCALE, 0, 0, CANVAS_SCALE, 0, 0);

// ---------- 펜 종류 ----------
// mode "path":    획 전체를 한 번에 다시 그린다 (반투명이어도 겹친 곳이 진해지지 않음)
// mode "segment": 움직일 때마다 조각을 이어 그린다 (굵기 변화·질감 표현)
// rub: true:      한 획 안에서 같은 곳을 다시 문지르면 그 부분이 한 겹 더 진해진다
const TOOLS = {
    pen: { mode: "path", alpha: 1, widthScale: 1, cap: "round" },
    pencil: { mode: "segment", alpha: 0.55, widthScale: 0.45, cap: "round", texture: true },
    brush: { mode: "segment", alpha: 1, widthScale: 1.6, cap: "round", dynamic: true },
    highlighter: { mode: "path", alpha: 0.35, widthScale: 3, cap: "butt", composite: "multiply", rub: true },
    spray: { mode: "segment", alpha: 1, widthScale: 3, spray: true },
    eraser: { mode: "segment", alpha: 1, widthScale: 2, cap: "round", erase: true }
};

const COLOR_PRESETS = [
    "#25283b", "#e05252", "#f08c00", "#fcc419",
    "#2f9e63", "#1c7ed6", "#7048e8", "#ae3ec9",
    "#8d6e63", "#868e96"
];

let currentTool = "pen";
let brushWidth = 5;
let penColorValue = "#25283b";
let penOnly = false;

let isDrawing = false;
let activePointerId = null;
let strokePoints = [];
let strokeSnapshot = null;
let lastPoint = null;

let drawingHistory = [];
let historyIndex = -1;

const MAX_HISTORY = 40;

function saveHistory() {
    drawingHistory = drawingHistory.slice(0, historyIndex + 1);

    drawingHistory.push(
        ctx.getImageData(0, 0, canvas.width, canvas.height)
    );

    // 고해상도 이미지라 메모리를 아끼기 위해 개수를 제한한다
    if (drawingHistory.length > MAX_HISTORY) {
        drawingHistory.shift();
    }

    historyIndex = drawingHistory.length - 1;
}

saveHistory();

// ---------- 설정 UI ----------

const brushSize = document.getElementById("brushSize");
const brushSizeValue = document.getElementById("brushSizeValue");

brushSize.addEventListener("input", () => {
    brushWidth = Number(brushSize.value);
    brushSizeValue.textContent = brushSize.value + "px";
    updateEraserCursorSize();
});

const penColor = document.getElementById("penColor");
const colorSwatches = document.getElementById("colorSwatches");

function setColor(color) {
    penColorValue = color;
    penColor.value = color;

    colorSwatches.querySelectorAll(".color-swatch").forEach(swatch => {
        const selected = swatch.dataset.color === color;
        swatch.classList.toggle("is-active", selected);
        swatch.setAttribute("aria-pressed", String(selected));
    });

    // 색을 고르면 지우개에서 펜으로 돌아간다
    if (currentTool === "eraser") {
        setTool("pen");
    }
}

COLOR_PRESETS.forEach(color => {
    const swatch = document.createElement("button");

    swatch.type = "button";
    swatch.className = "color-swatch";
    swatch.dataset.color = color;
    swatch.style.backgroundColor = color;
    swatch.title = color;
    swatch.setAttribute("aria-label", "색상 " + color);
    swatch.setAttribute("aria-pressed", "false");

    swatch.addEventListener("click", () => setColor(color));

    colorSwatches.appendChild(swatch);
});

penColor.addEventListener("input", () => setColor(penColor.value));

const toolButtons = document.querySelectorAll("[data-tool]");

function setTool(tool) {
    if (!TOOLS[tool]) return;

    currentTool = tool;

    toolButtons.forEach(button => {
        const selected = button.dataset.tool === tool;
        button.classList.toggle("is-active", selected);
        button.setAttribute("aria-pressed", String(selected));
    });

    canvas.classList.toggle("is-eraser", tool === "eraser");

    if (tool !== "eraser") {
        hideEraserCursor();
    }
}

toolButtons.forEach(button => {
    button.addEventListener("click", () => setTool(button.dataset.tool));
});

const penOnlyToggle = document.getElementById("penOnlyToggle");

penOnlyToggle.addEventListener("change", () => {
    penOnly = penOnlyToggle.checked;
});

// ---------- 지우개 크기 표시 ----------
// 지우개를 고르면 마우스 커서 자리에 지워지는 크기만큼 동그라미를 보여준다.

const canvasStage = canvas.parentElement;
const eraserCursor = document.createElement("div");

eraserCursor.className = "eraser-cursor";
eraserCursor.setAttribute("aria-hidden", "true");
canvasStage.appendChild(eraserCursor);

function eraserDiameterOnScreen() {
    const rect = canvas.getBoundingClientRect();
    const logicalDiameter = brushWidth * TOOLS.eraser.widthScale; // 지우개 선 굵기 = 지워지는 지름
    return logicalDiameter * (rect.width / LOGICAL_WIDTH);
}

function updateEraserCursorSize() {
    const size = Math.max(4, eraserDiameterOnScreen());
    eraserCursor.style.width = size + "px";
    eraserCursor.style.height = size + "px";
}

function moveEraserCursor(e) {
    if (currentTool !== "eraser") return;

    const stageRect = canvasStage.getBoundingClientRect();

    updateEraserCursorSize();
    eraserCursor.style.left = (e.clientX - stageRect.left) + "px";
    eraserCursor.style.top = (e.clientY - stageRect.top) + "px";
    eraserCursor.classList.add("is-visible");
}

function hideEraserCursor() {
    eraserCursor.classList.remove("is-visible");
}

canvas.addEventListener("pointerenter", moveEraserCursor);
canvas.addEventListener("pointermove", moveEraserCursor);
canvas.addEventListener("pointerdown", moveEraserCursor);
canvas.addEventListener("pointerleave", hideEraserCursor);
canvas.addEventListener("pointerup", (e) => {
    // 손가락은 떼면 위치가 없으니 숨긴다 (마우스·펜은 계속 보여줌)
    if (e.pointerType === "touch") hideEraserCursor();
});
window.addEventListener("resize", updateEraserCursorSize);

setColor(penColorValue);
setTool("pen");

// ---------- 그리기 ----------

function getCanvasPosition(e) {
    const rect = canvas.getBoundingClientRect();

    return {
        x: (e.clientX - rect.left) * (LOGICAL_WIDTH / rect.width),
        y: (e.clientY - rect.top) * (LOGICAL_HEIGHT / rect.height)
    };
}

// 스타일러스는 실제 필압, 마우스·손가락은 0.5로 들어오므로 고정값으로 본다
function getPressure(e) {
    if (e.pointerType === "pen" && e.pressure > 0) {
        return e.pressure;
    }
    return 0.5;
}

function applyStyle(tool) {
    ctx.globalAlpha = tool.alpha;
    ctx.lineCap = tool.cap || "round";
    ctx.lineJoin = "round";
    ctx.strokeStyle = penColorValue;
    ctx.fillStyle = penColorValue;

    if (tool.erase) {
        ctx.globalCompositeOperation = "destination-out";
    } else if (tool.composite) {
        ctx.globalCompositeOperation = tool.composite;
    } else {
        ctx.globalCompositeOperation = "source-over";
    }
}

function resetStyle() {
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "source-over";
}

// 붓: 필압(펜) 또는 속도(마우스·손가락)에 따라 굵기를 바꾼다
function dynamicWidth(tool, point, previous) {
    const base = brushWidth * tool.widthScale;

    if (point.pointerType === "pen") {
        return Math.max(0.5, base * (0.2 + point.pressure * 1.3));
    }

    const distance = Math.hypot(point.x - previous.x, point.y - previous.y);
    const elapsed = Math.max(1, point.time - previous.time);
    const speed = distance / elapsed; // px/ms

    const target = base * Math.max(0.35, 1.2 - speed * 0.6);
    const previousWidth = previous.width || base;

    // 굵기가 갑자기 튀지 않게 부드럽게 따라간다
    return previousWidth * 0.7 + target * 0.3;
}

function drawSegment(tool, from, to) {
    if (tool.spray) {
        drawSpray(to);
        return;
    }

    let width = brushWidth * tool.widthScale;

    if (tool.dynamic) {
        width = dynamicWidth(tool, to, from);
        to.width = width;
    } else if (to.pointerType === "pen" && !tool.erase) {
        // 일반 펜·연필도 스타일러스 필압을 살짝 반영
        width = width * (0.6 + to.pressure * 0.8);
    }

    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(from.x, from.y);
    ctx.lineTo(to.x, to.y);
    ctx.stroke();

    // 연필 질감: 옆에 가는 선을 살짝 흔들어 한 번 더
    if (tool.texture) {
        const jitter = Math.max(0.4, width * 0.35);
        ctx.lineWidth = Math.max(0.5, width * 0.5);
        ctx.beginPath();
        ctx.moveTo(from.x + (Math.random() - 0.5) * jitter, from.y + (Math.random() - 0.5) * jitter);
        ctx.lineTo(to.x + (Math.random() - 0.5) * jitter, to.y + (Math.random() - 0.5) * jitter);
        ctx.stroke();
    }
}

function drawSpray(point) {
    const radius = Math.max(4, brushWidth * 1.5);
    const density = Math.round(radius * 1.2);

    for (let i = 0; i < density; i++) {
        const angle = Math.random() * Math.PI * 2;
        const r = Math.sqrt(Math.random()) * radius;
        const size = Math.random() < 0.15 ? 1.2 : 0.8;

        ctx.fillRect(
            point.x + Math.cos(angle) * r,
            point.y + Math.sin(angle) * r,
            size,
            size
        );
    }
}

// 반투명 펜(형광펜)은 획을 처음부터 다시 그려 겹침 얼룩을 없앤다
function redrawPathStroke(tool) {
    ctx.putImageData(strokeSnapshot, 0, 0);

    applyStyle(tool);
    ctx.lineWidth = brushWidth * tool.widthScale;

    ctx.beginPath();
    ctx.moveTo(strokePoints[0].x, strokePoints[0].y);

    if (strokePoints.length === 1) {
        // 점 하나만 찍은 경우
        ctx.lineTo(strokePoints[0].x + 0.01, strokePoints[0].y);
    }

    // 중간점을 이용한 곡선으로 매끄럽게 잇는다
    for (let i = 1; i < strokePoints.length - 1; i++) {
        const midX = (strokePoints[i].x + strokePoints[i + 1].x) / 2;
        const midY = (strokePoints[i].y + strokePoints[i + 1].y) / 2;
        ctx.quadraticCurveTo(strokePoints[i].x, strokePoints[i].y, midX, midY);
    }

    if (strokePoints.length > 1) {
        const last = strokePoints[strokePoints.length - 1];
        ctx.lineTo(last.x, last.y);
    }

    ctx.stroke();
}

function makePoint(e) {
    const position = getCanvasPosition(e);

    return {
        x: position.x,
        y: position.y,
        pressure: getPressure(e),
        pointerType: e.pointerType,
        time: e.timeStamp
    };
}

// 형광펜 문지르기: 새 점이 지금 겹(layer)의 예전 부분 위로 돌아왔는지 본다.
// 바로 직전 구간(굵기의 1.5배 거리 이내)은 원래 붙어 있으니 빼고 확인한다.
function overlapsCurrentLayer(point, tool) {
    if (strokePoints.length < 2) return false;

    const width = brushWidth * tool.widthScale;
    const last = strokePoints[strokePoints.length - 1];
    const currentDistance = last.distance + Math.hypot(point.x - last.x, point.y - last.y);

    return strokePoints.some(p =>
        currentDistance - p.distance > width * 1.5 &&
        Math.hypot(p.x - point.x, p.y - point.y) < width * 0.5
    );
}

function addPoint(point) {
    const tool = TOOLS[currentTool];

    if (tool.mode === "path") {
        if (tool.rub && overlapsCurrentLayer(point, tool)) {
            // 지금까지 칠한 겹을 확정하고, 그 위에 새 겹을 시작한다 → 겹친 곳이 진해진다
            strokeSnapshot = ctx.getImageData(0, 0, canvas.width, canvas.height);
            strokePoints = [strokePoints[strokePoints.length - 1]];
        }

        const previous = strokePoints[strokePoints.length - 1];
        point.distance = previous
            ? previous.distance + Math.hypot(point.x - previous.x, point.y - previous.y)
            : 0;

        strokePoints.push(point);
        redrawPathStroke(tool);
    } else {
        applyStyle(tool);
        drawSegment(tool, lastPoint || point, point);
    }

    lastPoint = point;
}

function shouldIgnorePointer(e) {
    // 손바닥 무시: 펜 전용 모드에서는 손가락 터치를 무시
    if (penOnly && e.pointerType === "touch") return true;

    // 이미 그리는 중이면 두 번째 손가락·손바닥은 무시
    if (isDrawing && e.pointerId !== activePointerId) return true;

    return false;
}

canvas.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    if (shouldIgnorePointer(e)) return;

    e.preventDefault();

    isDrawing = true;
    activePointerId = e.pointerId;
    try {
        canvas.setPointerCapture(e.pointerId);
    } catch (error) {
        // 이미 떨어진 포인터 등 캡처할 수 없는 경우에도 그리기는 계속한다
    }

    strokePoints = [];
    lastPoint = null;
    strokeSnapshot = TOOLS[currentTool].mode === "path"
        ? ctx.getImageData(0, 0, canvas.width, canvas.height)
        : null;

    const point = makePoint(e);
    point.width = brushWidth * TOOLS[currentTool].widthScale;
    addPoint(point);
});

canvas.addEventListener("pointermove", (e) => {
    if (!isDrawing || e.pointerId !== activePointerId) return;

    // 태블릿·고주사율 화면에서 빠진 점까지 받아서 선을 매끄럽게
    const events = typeof e.getCoalescedEvents === "function"
        ? e.getCoalescedEvents()
        : [e];

    (events.length ? events : [e]).forEach(event => addPoint(makePoint(event)));
});

function finishDrawing(e) {
    if (!isDrawing) return;
    if (e && e.pointerId !== activePointerId) return;

    isDrawing = false;
    activePointerId = null;
    strokePoints = [];
    strokeSnapshot = null;
    lastPoint = null;

    resetStyle();
    ctx.beginPath();

    saveHistory();
}

canvas.addEventListener("pointerup", finishDrawing);
canvas.addEventListener("pointercancel", finishDrawing);

// 길게 눌렀을 때 뜨는 메뉴(이미지 저장 등) 막기
canvas.addEventListener("contextmenu", (e) => e.preventDefault());

// 그림판 초기화
function resetCanvas() {
    isDrawing = false;
    activePointerId = null;

    resetStyle();
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.restore();
    ctx.beginPath();

    drawingHistory = [];
    historyIndex = -1;

    saveHistory();
}

const clearBtn = document.getElementById("clearBtn");

clearBtn.addEventListener("click", () => {
    const confirmed = confirm("그림을 모두 지우시겠습니까?");

    if (!confirmed) return;

    resetCanvas();
});

const undoBtn = document.getElementById("undoBtn");

undoBtn.addEventListener("click", () => {
    if (historyIndex <= 0) return;

    historyIndex--;

    ctx.putImageData(
        drawingHistory[historyIndex],
        0,
        0
    );

    ctx.beginPath();
});

const redoBtn = document.getElementById("redoBtn");

redoBtn.addEventListener("click", () => {
    if (historyIndex >= drawingHistory.length - 1) return;

    historyIndex++;

    ctx.putImageData(
        drawingHistory[historyIndex],
        0,
        0
    );

    ctx.beginPath();
});

// 흰 배경을 깔아 PNG로 내보낸다 (기본: 논리 크기 700×400)
function exportCanvasImage(width, height) {
    const exportCanvas = document.createElement("canvas");

    exportCanvas.width = width || LOGICAL_WIDTH;
    exportCanvas.height = height || LOGICAL_HEIGHT;

    const exportCtx = exportCanvas.getContext("2d");

    exportCtx.fillStyle = "#ffffff";
    exportCtx.fillRect(0, 0, exportCanvas.width, exportCanvas.height);

    exportCtx.imageSmoothingQuality = "high";
    exportCtx.drawImage(canvas, 0, 0, exportCanvas.width, exportCanvas.height);

    return exportCanvas.toDataURL("image/png");
}

const saveBtn = document.getElementById("saveBtn");

saveBtn.addEventListener("click", () => {
    // 내려받기용은 고해상도 그대로 저장
    const image = exportCanvasImage(canvas.width, canvas.height);

    const link = document.createElement("a");
    link.href = image;
    link.download = "catchcatch-drawing.png";

    link.click();
});
