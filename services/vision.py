"""Vision AI 识图服务 — 调用 OpenCode Go 代理识别商品并生成搜索词"""

import base64
import json
import logging
import os
import re
from typing import Optional

import httpx

logger = logging.getLogger("tongkuantong.vision")

# ─── 配置 ───────────────────────────────────────────────────────────
API_BASE_URL = os.getenv("OPENCODE_GO_BASE_URL", "http://127.0.0.1:8082")
API_KEY = os.getenv("OPENCODE_GO_API_KEY", "")
MODEL = os.getenv("VISION_MODEL", "deepseek-v4-flash")
TIMEOUT = int(os.getenv("VISION_TIMEOUT", "60"))

IDENTIFY_PROMPT = """你是一个商品识别专家。用户会上传一张商品图片，请仔细观察并返回严格的 JSON 格式信息。

请返回如下 JSON（不要添加任何其他文字，只返回 JSON）：
```json
{
  "brand": "品牌名（如能识别则填写，否则留空字符串）",
  "category": "品类（如：男鞋、连衣裙、手机壳、手表 等）",
  "features": ["核心特征1", "核心特征2", "核心特征3"],
  "style": "风格描述（如：运动、休闲、商务、街头 等）"
}
```

注意：
- brand 如无法确定品牌，填空字符串 ""
- features 列出 2-4 个最显著的视觉特征（颜色、材质、图案、设计元素等）
- category 尽量具体到细分品类
- style 描述整体风格"""


def _build_candidates(raw: dict) -> list[str]:
    """从结构化识别结果生成 3-5 个候选搜索词"""
    brand: str = raw.get("brand", "").strip()
    category: str = raw.get("category", "").strip()
    features: list[str] = raw.get("features", [])
    style: str = raw.get("style", "").strip()

    candidates = []

    # 主搜索词
    if brand:
        # 有品牌：品牌 + 品类
        candidates.append(f"{brand} {category}")
        # 变体1：品牌 + 风格 + 品类
        if style:
            candidates.append(f"{brand} {style} {category}")
    else:
        # 无品牌：品类 + 核心特征
        primary = category
        if features:
            primary = f"{category} {features[0]}"
        candidates.append(primary)
        # 变体1：品类 + 风格
        if style:
            candidates.append(f"{category} {style}")

    # 特征变体
    if len(features) >= 2:
        feat_combo = f"{category} {' '.join(features[:2])}"
        if feat_combo not in candidates:
            candidates.append(feat_combo)

    # 品类 + 第一个特征 风格 变体
    if features and style and not brand:
        variant = f"{category} {features[0]} {style}"
        if variant not in candidates:
            candidates.append(variant)

    # 去重 & 限制 3-5 个
    seen = set()
    unique = []
    for c in candidates:
        c_norm = c.strip()
        if c_norm and c_norm not in seen:
            seen.add(c_norm)
            unique.append(c_norm)

    return unique[:5] if len(unique) >= 3 else unique


def _extract_json(text: str) -> Optional[dict]:
    """从模型输出中提取 JSON 对象"""
    # 尝试直接解析
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试从 markdown code block 中提取
    pattern = r"```(?:json)?\s*\n?(.*?)\n?```"
    matches = re.findall(pattern, text, re.DOTALL)
    for m in matches:
        try:
            return json.loads(m.strip())
        except json.JSONDecodeError:
            continue

    # 尝试找 { ... } 的最外层
    start = text.find("{")
    end = text.rfind("}") + 1
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass

    return None


async def identify_product(image_bytes: bytes) -> dict:
    """
    识别图片中的商品，返回候选搜索词。

    Args:
        image_bytes: 图片原始字节数据

    Returns:
        {
            "candidates": ["搜索词1", "搜索词2", ...],
            "raw": {"brand": "...", "category": "...", "features": [...], "style": "..."}
        }

    Raises:
        ValueError: 图片格式不支持或模型返回解析失败
        RuntimeError: API 调用失败
    """
    # 检测图片格式（通过文件头 magic bytes）
    header = image_bytes[:8]
    if header[:8] == b'\x89PNG\r\n\x1a\n':
        mime = "image/png"
    elif header[:3] == b'\xff\xd8\xff':
        mime = "image/jpeg"
    elif header[:4] == b'RIFF' and image_bytes[8:12] == b'WEBP':
        mime = "image/webp"
    elif header[:6] in (b'GIF87a', b'GIF89a'):
        mime = "image/gif"
    else:
        raise ValueError(f"不支持的图片格式，仅支持 JPEG/PNG/WebP/GIF")

    # base64 编码
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    data_url = f"data:{mime};base64,{b64}"

    # 构建 OpenAI 格式的 vision 请求
    messages = [
        {
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {"url": data_url}
                },
                {
                    "type": "text",
                    "text": IDENTIFY_PROMPT
                }
            ]
        }
    ]

    payload = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": 1024,
        "temperature": 0.3,
        "stream": False,
    }

    headers = {
        "Content-Type": "application/json",
    }
    if API_KEY:
        headers["Authorization"] = f"Bearer {API_KEY}"

    url = f"{API_BASE_URL.rstrip('/')}/v1/chat/completions"

    logger.info("调用 vision API: %s, model=%s", url, MODEL)

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        try:
            resp = await client.post(url, json=payload, headers=headers)
        except httpx.RequestError as exc:
            raise RuntimeError(f"vision API 请求失败: {exc}") from exc

    if resp.status_code != 200:
        logger.error("vision API 返回 %d: %s", resp.status_code, resp.text[:500])
        raise RuntimeError(f"vision API 返回 HTTP {resp.status_code}: {resp.text[:200]}")

    try:
        result = resp.json()
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"vision API 返回非 JSON: {resp.text[:200]}") from exc

    # 提取助手回复文本
    try:
        content = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"vision API 响应格式异常: {json.dumps(result, ensure_ascii=False)[:300]}") from exc

    logger.debug("vision 模型原始输出: %s", content[:500])

    # 解析 JSON
    raw = _extract_json(content)
    if raw is None:
        raise ValueError(f"无法从模型输出中解析 JSON: {content[:300]}")

    # 生成候选搜索词
    candidates = _build_candidates(raw)

    return {
        "candidates": candidates,
        "raw": raw,
    }