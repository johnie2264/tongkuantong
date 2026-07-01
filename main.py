"""同款通 — FastAPI 应用入口"""
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="同款通", version="0.1.0")

# CORS — 允许手机浏览器访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health():
    return {"status": "ok", "service": "tongkuantong"}


# 挂载 API 路由
from api.identify import router as identify_router
from api.search import router as search_router
app.include_router(identify_router, prefix="/api")
app.include_router(search_router, prefix="/api")

# 挂载静态文件（放在最后，避免覆盖 API 路由）
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
