
const canvas = document.getElementById("drawingCanvas");
const ctx = canvas.getContext("2d");

let isDrawing = false;
let isEraser = false;

let drawingHistory = [];
let historyIndex = -1;

ctx.lineWidth = 5;
ctx.lineCap = "round";
ctx.lineJoin = "round";
ctx.strokeStyle = "#25283b";

function saveHistory() {
    drawingHistory = drawingHistory.slice(0, historyIndex + 1);

    drawingHistory.push(
        ctx.getImageData(0, 0, canvas.width, canvas.height)
    );

    historyIndex = drawingHistory.length - 1;
}

saveHistory();

const brushSize = document.getElementById("brushSize");
const brushSizeValue = document.getElementById("brushSizeValue");

brushSize.addEventListener("input", () => {
    ctx.lineWidth = Number(brushSize.value);
    brushSizeValue.textContent = brushSize.value + "px";
});

const penColor = document.getElementById("penColor");

penColor.addEventListener("input", () => {
    ctx.strokeStyle = penColor.value;
});

const eraserBtn = document.getElementById("eraserBtn");

eraserBtn.addEventListener("click", () => {
    isEraser = !isEraser;

    if (isEraser) {
        ctx.globalCompositeOperation = "destination-out";
        eraserBtn.textContent = "펜으로 돌아가기";
    } else {
        ctx.globalCompositeOperation = "source-over";
        eraserBtn.textContent = "지우개";
    }
});

function getCanvasPosition(e) {
    const rect = canvas.getBoundingClientRect();

    return {
        x: (e.clientX - rect.left) * (canvas.width / rect.width),
        y: (e.clientY - rect.top) * (canvas.height / rect.height)
    };
}

canvas.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" && e.button !== 0) return;

    isDrawing = true;
    canvas.setPointerCapture(e.pointerId);

    const position = getCanvasPosition(e);

    ctx.beginPath();
    ctx.moveTo(position.x, position.y);
});

canvas.addEventListener("pointermove", (e) => {
    if (!isDrawing) return;

    const position = getCanvasPosition(e);

    ctx.lineTo(position.x, position.y);
    ctx.stroke();
});

function finishDrawing() {
    if (!isDrawing) return;

    isDrawing = false;
    ctx.beginPath();

    saveHistory();
}

canvas.addEventListener("pointerup", finishDrawing);
canvas.addEventListener("pointercancel", finishDrawing);

// 그림판 초기화
function resetCanvas() {
    isDrawing = false;

    ctx.clearRect(0, 0, canvas.width, canvas.height);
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

const saveBtn = document.getElementById("saveBtn");

saveBtn.addEventListener("click", () => {
    const exportCanvas = document.createElement("canvas");

    exportCanvas.width = canvas.width;
    exportCanvas.height = canvas.height;

    const exportCtx = exportCanvas.getContext("2d");

    exportCtx.fillStyle = "#ffffff";
    exportCtx.fillRect(
        0,
        0,
        exportCanvas.width,
        exportCanvas.height
    );

    exportCtx.drawImage(canvas, 0, 0);

    const image = exportCanvas.toDataURL("image/png");

    const link = document.createElement("a");
    link.href = image;
    link.download = "catchcatch-drawing.png";

    link.click();
});
