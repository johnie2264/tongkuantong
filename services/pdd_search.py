"""拼多多商品搜索服务

搜索策略（按优先级）：
  1. 多多进宝官方 API（pdd.ddk.goods.search）— 需注册，免费
  2. 演示模式（无 API key 时使用模拟数据，展示完整流程）
"""

import json
import logging
import os
import random
from typing import Optional

import httpx

logger = logging.getLogger("tongkuantong.pdd_search")

# ─── 配置 ───────────────────────────────────────────────────────────
# 多多进宝 API（官方，免费，需在 https://jinbao.pinduoduo.com/ 注册）
PDD_CLIENT_ID = os.getenv("PDD_CLIENT_ID", "")
PDD_CLIENT_SECRET = os.getenv("PDD_CLIENT_SECRET", "")
PDD_API_URL = "https://gw-api.pinduoduo.com/api/router"

TIMEOUT = int(os.getenv("PDD_SEARCH_TIMEOUT", "15"))


# ═══════════════════════════════════════════════════════════════════
# 1. 多多进宝官方 API（优先使用）
# ═══════════════════════════════════════════════════════════════════

async def search_by_ddjb(keyword: str, page: int = 1, page_size: int = 20) -> Optional[list[dict]]:
    """通过多多进宝 pdd.ddk.goods.search 接口搜索"""
    if not PDD_CLIENT_ID or not PDD_CLIENT_SECRET:
        logger.info("多多进宝未配置（PDD_CLIENT_ID/PDD_CLIENT_SECRET），跳过")
        return None

    # 拼多多 API 需要 MD5 签名
    params = {
        "type": "pdd.ddk.goods.search",
        "client_id": PDD_CLIENT_ID,
        "timestamp": str(int(__import__("time").time())),
        "keyword": keyword,
        "page": page,
        "page_size": page_size,
        "sort_type": 0,  # 0=综合, 1=销量, 2=价格
    }

    # 生成签名（拼多多使用 MD5 签名）
    sign_str = PDD_CLIENT_SECRET + "".join(f"{k}{v}" for k, v in sorted(params.items())) + PDD_CLIENT_SECRET
    params["sign"] = __import__("hashlib").md5(sign_str.encode()).hexdigest().upper()

    headers = {
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        "User-Agent": "tongkuantong/1.0",
    }

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        try:
            resp = await client.post(PDD_API_URL, data=params, headers=headers)
        except httpx.RequestError as exc:
            logger.error("多多进宝 API 请求失败: %s", exc)
            return None

    if resp.status_code != 200:
        logger.warning("多多进宝 API 返回 %d: %s", resp.status_code, resp.text[:200])
        return None

    try:
        data = resp.json()
    except json.JSONDecodeError:
        logger.error("多多进宝 API 返回非 JSON: %s", resp.text[:200])
        return None

    # 提取商品列表
    goods_list = data.get("goods_search_response", {}).get("goods_list", [])
    if not goods_list:
        logger.info("多多进宝搜索无结果: %s", data.get("error_response", {}).get("error_msg", "无结果"))
        return []

    results = []
    for g in goods_list:
        results.append({
            "goods_id": str(g.get("goods_id", "")),
            "title": g.get("goods_name", ""),
            "price": float(g.get("min_group_price", 0)) / 100,  # 分转元
            "image": g.get("goods_thumbnail_url", ""),
            "url": f"https://mobile.yangkeduo.com/goods.html?goods_id={g.get('goods_id', '')}",
            "shop_name": g.get("mall_name", "拼多多店铺"),
            "shop_id": str(g.get("mall_id", "")),
            "sales": g.get("sales_tip", ""),
            "score": float(g.get("merchant_type", 0)),
        })

    return results


# ═══════════════════════════════════════════════════════════════════
# 2. 演示模式（无 API key 时使用模拟数据）
# ═══════════════════════════════════════════════════════════════════

# 模拟店铺数据
DEMO_SHOPS = [
    {"name": "潮流运动旗舰店", "score": 4.9, "sales": "已售50万+"},
    {"name": "正品鞋类专营店", "score": 4.8, "sales": "已售30万+"},
    {"name": "品牌折扣店", "score": 4.7, "sales": "已售20万+"},
    {"name": "全民运动商城", "score": 4.6, "sales": "已售15万+"},
    {"name": "实惠好物店", "score": 4.5, "sales": "已售8万+"},
]

DEMO_PRODUCTS = [
    {"title": "2026新款男士透气运动鞋", "price": 89.9},
    {"title": "网面轻便跑步鞋软底减震", "price": 69.9},
    {"title": "百搭小白鞋春季休闲板鞋", "price": 59.9},
    {"title": "复古潮流老爹鞋增高4cm", "price": 79.9},
    {"title": "气垫运动鞋男鞋防滑耐磨", "price": 99.9},
    {"title": "飞织面料透气跑步鞋", "price": 75.9},
    {"title": "情侣款运动鞋轻便舒适", "price": 85.9},
    {"title": "户外登山鞋防滑越野跑鞋", "price": 109.9},
]


def _generate_demo_data(keyword: str, page_size: int = 20) -> list[dict]:
    """生成模拟搜索结果（用于演示 UI 流程）"""
    random.seed(hash(keyword) % (2**32))
    goods = []
    goods_id_base = 600000000000 + random.randint(1, 99999)

    for i in range(min(page_size, 20)):
        shop = random.choice(DEMO_SHOPS)
        product = random.choice(DEMO_PRODUCTS)

        gid = goods_id_base + i
        price = product["price"] + random.choice([-10, -5, 0, 5, 10])
        price = max(19.9, price)

        goods.append({
            "goods_id": str(gid),
            "title": f"{keyword} {product['title']}",
            "price": round(price, 1),
            "image": f"https://picsum.photos/seed/{gid}/400/400",
            "url": f"https://mobile.yangkeduo.com/goods.html?goods_id={gid}",
            "shop_name": shop["name"],
            "shop_id": f"mall_{hash(shop['name']) % 100000}",
            "sales": shop["sales"],
            "score": shop["score"],
        })

    # 按店铺打乱，模拟真实搜索结果
    random.shuffle(goods)
    return goods


# ═══════════════════════════════════════════════════════════════════
# 3. 统一搜索入口
# ═══════════════════════════════════════════════════════════════════

async def search_pdd(keyword: str, page: int = 1, page_size: int = 20) -> dict:
    """
    搜索拼多多商品。

    优先使用多多进宝官方 API，不可用时使用演示数据。

    Returns:
        {"keyword": str, "total": int, "goods": [...]}
    """
    logger.info("搜索: keyword=%s, page=%d", keyword, page)

    goods = None

    # 优先官方 API
    if PDD_CLIENT_ID and PDD_CLIENT_SECRET:
        goods = await search_by_ddjb(keyword, page, page_size)

    # 降级到演示数据
    if goods is None:
        logger.info("使用演示数据（配置 PDD_CLIENT_ID 和 PDD_CLIENT_SECRET 切换为真实数据）")
        goods = _generate_demo_data(keyword, page_size)

    return {
        "keyword": keyword,
        "total": len(goods),
        "goods": goods,
    }


def group_by_shop(goods: list[dict]) -> list[dict]:
    """将商品列表按店铺分组"""
    shops = {}

    for g in goods:
        shop_key = g.get("shop_name", "其他店铺")
        if shop_key not in shops:
            shops[shop_key] = {
                "name": shop_key,
                "shop_id": g.get("shop_id", ""),
                "score": g.get("score", 0.0),
                "sales": g.get("sales", ""),
                "goods": [],
            }
        shops[shop_key]["goods"].append({
            "goods_id": g.get("goods_id", ""),
            "title": g.get("title", ""),
            "price": g.get("price", 0.0),
            "image": g.get("image", ""),
            "url": g.get("url", ""),
        })

    # 按商品数量降序
    sorted_shops = sorted(shops.values(), key=lambda s: len(s["goods"]), reverse=True)
    return sorted_shops
