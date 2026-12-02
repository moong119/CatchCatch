"""CatchCatch API — FastAPI 앱 (Lambda에서는 Mangum으로 실행).

로컬 실행:
    pip install -r app/requirements-dev.txt
    STORAGE_BACKEND=memory JWT_SECRET=local-dev-secret uvicorn app.main:app --reload --port 8000

Lambda 핸들러: app.main.handler
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum

from app.auth import router as auth_router
from app.config import get_settings
from app.errors import register_error_handlers

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="CatchCatch API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().allowed_origins),
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

register_error_handlers(app)

app.include_router(auth_router)


@app.get("/health")
def health():
    return {"status": "ok"}


handler = Mangum(app, lifespan="off")
