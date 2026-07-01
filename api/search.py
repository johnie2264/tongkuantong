"""搜索 API 路由"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.pdd_search import search_pdd, group_by_shop

router = APIRouter(tags=["search"])


class SearchRequest(BaseModel):
    keyword: str
    page: int = 1
    page_size: int = 20


@router.post("/search")
async def search(req: SearchRequest):
    """搜索词 → 拼多多按店铺分组结果"""
    try:
        result = await search_pdd(req.keyword, req.page, req.page_size)
        shops = group_by_shop(result["goods"])
        return {
            "keyword": result["keyword"],
            "total": result["total"],
            "shops": shops,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))