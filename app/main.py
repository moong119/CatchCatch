"""CatchCatch API — FastAPI 앱 (Lambda에서는 Mangum으로 실행).

로컬 실행 (Windows PowerShell):
    .\run_local.ps1        → http://localhost:8000 에서 화면과 API를 함께 연다

SERVE_WEB=1이면 web/ 폴더(프론트)도 이 서버가 같이 보여 준다.
배포(Lambda)에서는 프론트를 S3가 맡으므로 SERVE_WEB을 켜지 않는다.

Lambda 핸들러: app.main.handler
"""

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from mangum import Mangum

from app.auth import router as auth_router
from app.drawings import router as drawings_router
from app.config import get_settings
from app.errors import register_error_handlers

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="CatchCatch API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().allowed_origins),
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

register_error_handlers(app)

app.include_router(auth_router)
app.include_router(drawings_router)


@app.get("/health")
def health():
    return {"status": "ok"}


WEB_DIR = Path(__file__).resolve().parent.parent / "web"

if get_settings().serve_web and WEB_DIR.is_dir():
    # 같은 서버에서 화면을 열 때는 프론트가 이 서버 주소로 API를 부르도록 설정을 덮어쓴다
    @app.get("/js/config.js", include_in_schema=False)
    def local_frontend_config():
        script = (
            "window.CATCHCATCH_CONFIG = {\n"
            "    API_BASE_URL: window.location.origin,\n"
            "    CANVAS_LOGICAL_WIDTH: 700,\n"
            "    CANVAS_LOGICAL_HEIGHT: 400\n"
            "};\n"
        )
        return Response(script, media_type="application/javascript", headers={"Cache-Control": "no-store"})

    # API 경로가 아닌 요청은 web/ 폴더의 파일로 응답 (반드시 맨 마지막에 등록)
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")


handler = Mangum(app, lifespan="off")
