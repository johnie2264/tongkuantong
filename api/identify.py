"""识图 API 路由 — POST /api/identify 上传图片返回候选搜索词"""

import logging

from fastapi import APIRouter, UploadFile, File, HTTPException

from services.vision import identify_product

logger = logging.getLogger("tongkuantong.identify")

router = APIRouter(tags=["identify"])

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB


@router.post("/identify")
async def identify(file: UploadFile = File(...)):
    """上传图片，返回候选搜索词"""
    # 校验文件大小 — 先读内容再判断
    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"文件过大，最大支持 10MB，当前 {len(content) / 1024 / 1024:.1f}MB",
        )
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="上传的文件为空")

    # 简单校验 Content-Type（浏览器可能不传或不准确，所以只做提示性检查）
    ct = file.content_type or ""
    if ct and not ct.startswith("image/"):
        logger.warning("上传文件 Content-Type 非 image: %s", ct)

    try:
        result = await identify_product(content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        logger.error("识图服务异常: %s", exc)
        raise HTTPException(status_code=502, detail="识图服务暂时不可用，请稍后重试")

    return {"candidates": result["candidates"]}