import asyncio
import json
import logging
import random
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from src import cache
from src.config import (
    CACHE_DIR,
    CATEGORIES,
    HEADERS,
    INTER_CATEGORY_DELAY,
    MAX_RETRIES,
    NEW_PRODUCT_URLS,
    REFURBISHED_CATEGORIES,
    REFURBISHED_URLS,
    RETRY_DELAYS,
)

logger = logging.getLogger(__name__)
CST = timezone(timedelta(hours=8))


def _to_abs_url(path: str) -> str:
    if not path:
        return ""
    if path.startswith("http://") or path.startswith("https://"):
        return path
    return f"https://www.apple.com.cn{path}"


def _normalize_gb(value: str | None) -> str | None:
    if not value:
        return None
    m = re.search(r"(\d+)\s*gb", value, flags=re.IGNORECASE)
    if m:
        return f"{m.group(1)}GB"
    return value


def _normalize_display(value: str | None) -> str | None:
    if not value:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*inch", value, flags=re.IGNORECASE)
    if m:
        return f"{m.group(1)}英寸"
    return value


def _extract_chip(text: str) -> str | None:
    m = re.search(r"\b(M\d+|A\d+|S\d+)\b", text, flags=re.IGNORECASE)
    return m.group(1).upper() if m else None


def _extract_js_object(html: str, var_name: str) -> dict[str, Any] | None:
    anchor = html.find(var_name)
    if anchor < 0:
        return None
    eq_pos = html.find("=", anchor)
    if eq_pos < 0:
        return None
    start = html.find("{", eq_pos)
    if start < 0:
        return None

    depth = 0
    in_str = False
    quote = ""
    escaped = False
    end = -1
    for i in range(start, len(html)):
        ch = html[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                in_str = False
        else:
            if ch in ('"', "'"):
                in_str = True
                quote = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
    if end < 0:
        return None

    raw = html[start:end]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def _extract_json_value(html: str, key: str, opener: str) -> Any | None:
    """Extract a JSON value (dict or list) for a given key in an HTML/JSON string.

    Looks for `"key":<opener>...` and extracts until the matching closer.
    """
    closer = "}" if opener == "{" else "]"
    search = f'"{key}":'
    anchor = html.find(search)
    if anchor < 0:
        return None
    start = html.find(opener, anchor + len(search))
    if start < 0 or start - anchor > len(search) + 5:
        return None
    depth = 0
    in_str = False
    quote = ""
    escaped = False
    end = -1
    for i in range(start, len(html)):
        ch = html[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                in_str = False
        else:
            if ch in ('"', "'"):
                in_str = True
                quote = ch
            elif ch == opener:
                depth += 1
            elif ch == closer:
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
    if end < 0:
        return None
    try:
        return json.loads(html[start:end])
    except json.JSONDecodeError:
        return None


def _extract_js_array(html: str, key: str) -> list | None:
    """Extract a JSON array [ ... ] from HTML by key name."""
    anchor = html.find(f'"{key}":')
    if anchor < 0:
        return None
    start = html.find("[", anchor)
    if start < 0 or start - anchor > 20:
        return None
    depth = 0
    in_str = False
    quote = ""
    escaped = False
    end = -1
    for i in range(start, len(html)):
        ch = html[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                in_str = False
        else:
            if ch in ('"', "'"):
                in_str = True
                quote = ch
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
    if end < 0:
        return None
    try:
        return json.loads(html[start:end])
    except json.JSONDecodeError:
        return None


async def _fetch_html(url: str) -> str:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        resp = await client.get(url, headers=HEADERS)
        resp.raise_for_status()
        return resp.text


def _parse_refurbished_tiles(tiles: list[dict[str, Any]], slug: str) -> list[dict]:
    products: list[dict] = []
    for tile in tiles:
        part_number = tile.get("partNumber") or ""
        title = tile.get("title") or ""
        raw_amount = (
            tile.get("price", {})
            .get("currentPrice", {})
            .get("raw_amount")
        )
        price = int(float(raw_amount or 0))
        dimensions = tile.get("filters", {}).get("dimensions", {})
        memory = _normalize_gb(dimensions.get("tsMemorySize"))
        storage = _normalize_gb(dimensions.get("dimensionCapacity"))
        display = _normalize_display(dimensions.get("dimensionScreensize"))
        color = dimensions.get("dimensionColor")
        subcategory = dimensions.get("refurbClearModel") or ""
        products.append(
            {
                "id": part_number,
                "name": title,
                "price": price,
                "category": slug,
                "subcategory": subcategory,
                "type": "refurbished",
                "url": _to_abs_url(tile.get("productDetailsUrl", "")),
                "specs": {
                    "chip": _extract_chip(title),
                    "memory": memory,
                    "storage": storage,
                    "display": display,
                    "color": color,
                },
            }
        )
    return products


_CHIP_MAP: dict[str, str] = {
    "m4ultra": "M4 Ultra", "m4max": "M4 Max", "m4pro": "M4 Pro", "m4": "M4",
    "m3ultra": "M3 Ultra", "m3max": "M3 Max", "m3pro": "M3 Pro", "m3": "M3",
    "m2ultra": "M2 Ultra", "m2max": "M2 Max", "m2pro": "M2 Pro", "m2": "M2",
    "m1ultra": "M1 Ultra", "m1max": "M1 Max", "m1pro": "M1 Pro", "m1": "M1",
    "a17pro": "A17 Pro", "a16": "A16", "a15": "A15", "a14": "A14",
}
_COLOR_MAP: dict[str, str] = {
    "starlight": "星光色", "silver": "银色", "skyblue": "天蓝色",
    "midnight": "午夜色", "spaceblack": "深空黑色", "spacegray": "深空灰色",
    "spaceblue": "深空蓝色", "naturalblack": "黑色", "white": "白色",
    "black": "黑色", "blue": "蓝色", "pink": "粉色", "yellow": "黄色",
    "green": "绿色", "purple": "紫色", "red": "红色", "coral": "珊瑚色",
    "ultramarine": "群青色", "teal": "蓝绿色",
}


def _parse_price_key(price_key: str) -> tuple[str | None, str | None, str | None]:
    """Return (chip, display, color) from a priceKey like 'm4pro-12-16' or '13inch-silver-10-8'."""
    chip = None
    display = None
    color = None
    parts = price_key.lower().split("-")
    # Chip detection: try longest match first
    for length in (3, 2, 1):
        for i in range(len(parts) - length + 1):
            candidate = "".join(parts[i:i + length])
            if candidate in _CHIP_MAP:
                chip = _CHIP_MAP[candidate]
                break
        if chip:
            break
    # Display: look for Xinch pattern
    for part in parts:
        m = re.match(r"(\d+(?:\.\d+)?)inch", part)
        if m:
            display = f"{m.group(1)}英寸"
            break
    # Color
    for part in parts:
        if part in _COLOR_MAP:
            color = _COLOR_MAP[part]
            break
    return chip, display, color


def _extract_new_from_html(html: str, slug: str, source_url: str) -> list[dict]:
    """Extract new products from Apple CN buy page HTML.

    The HTML embeds a products array (with btrOrFdPartNumber + priceKey) and a
    prices object (priceKey → amount).  We join them to get part + price + specs.
    """
    products_list = _extract_json_value(html, "products", "[")
    prices_obj = _extract_json_value(html, "prices", "{")

    subcategory = source_url.rstrip("/").split("/")[-1]
    base_name_m = re.search(r'"productName"\s*:\s*"([^"]+)"', html)
    base_name = base_name_m.group(1) if base_name_m else subcategory.replace("-", " ").title()

    seen: set[str] = set()
    result: list[dict] = []

    # --- Mac-style: products[] + prices{} joined by priceKey ---
    if products_list and prices_obj:
        for item in products_list:
            part = item.get("btrOrFdPartNumber")
            if not part or part in seen:
                continue
            price_key = item.get("priceKey", "")
            price_info = prices_obj.get(price_key, {})
            amount = price_info.get("amount", 0)
            price = int(float(amount)) if amount else 0

            chip, display, color = _parse_price_key(price_key)
            name_parts = [base_name]
            if chip:
                name_parts.append(chip)
            if display:
                name_parts.append(display)
            if color:
                name_parts.append(color)
            name = " ".join(name_parts)

            result.append({
                "id": part,
                "name": name,
                "price": price,
                "category": slug,
                "subcategory": subcategory,
                "type": "new",
                "url": f"https://www.apple.com.cn/shop/product/{part}",
                "specs": {
                    "chip": chip,
                    "memory": None,
                    "storage": None,
                    "display": display,
                    "color": color,
                },
            })
            seen.add(part)
        if result:
            return result

    # --- iPhone-style: prices{} with partNumber-like keys + "product" field ---
    if prices_obj:
        for price_key, price_info in prices_obj.items():
            # iPhone pages: key is lowercase partNumber with _ replacing /
            part = price_info.get("product")
            if not part:
                # Derive from key: "mxu93ch_a" → "MXU93CH/A"
                part = price_key.replace("_", "/").upper()
            if part in seen:
                continue

            amount = price_info.get("amountBeforeTradeIn") or price_info.get("amount", 0)
            if not amount:
                raw = price_info.get("currentPrice", {}).get("raw_amount", "0")
                amount = float(raw.replace(",", ""))
            price = int(float(amount)) if amount else 0

            chip, display, color = _parse_price_key(price_key)
            name_parts = [base_name]
            # For watch-style keys like "watch_cases-aluminum-46mm-gpscell",
            # build a readable name from the key tokens
            if not chip and not display:
                # Parse watch/device config from price_key
                readable_parts = []
                for token in re.split(r"[-_]", price_key):
                    if re.match(r"^\d+mm$", token):
                        readable_parts.append(token)
                    elif token in {"gps", "gpscell"}:
                        readable_parts.append("GPS + 蜂窝" if token == "gpscell" else "GPS")
                    elif token in {"aluminum", "titanium", "stainless"}:
                        readable_parts.append({"aluminum": "铝金属", "titanium": "钛金属", "stainless": "不锈钢"}[token])
                if readable_parts:
                    name_parts.extend(readable_parts)
            else:
                if chip:
                    name_parts.append(chip)
                if display:
                    name_parts.append(display)
                if color:
                    name_parts.append(color)
            name = " ".join(name_parts)

            result.append({
                "id": part,
                "name": name,
                "price": price,
                "category": slug,
                "subcategory": subcategory,
                "type": "new",
                "url": f"https://www.apple.com.cn/shop/product/{part}",
                "specs": {
                    "chip": chip,
                    "memory": None,
                    "storage": None,
                    "display": display,
                    "color": color,
                },
            })
            seen.add(part)

    return result


async def _fetch_refurbished_html(internal_name: str) -> list[dict]:
    slug = CATEGORIES[internal_name]
    url = REFURBISHED_URLS.get(internal_name, "")
    if not url:
        return []
    html = await _fetch_html(url)
    data = _extract_js_object(html, "window.REFURB_GRID_BOOTSTRAP")
    if not data:
        return []
    tiles = data.get("tiles", [])
    if not isinstance(tiles, list):
        return []
    return _parse_refurbished_tiles(tiles, slug)


async def _fetch_new_html(internal_name: str) -> list[dict]:
    slug = CATEGORIES[internal_name]
    urls = NEW_PRODUCT_URLS.get(internal_name, [])
    merged: dict[str, dict] = {}
    for url in urls:
        html = await _fetch_html(url)
        for product in _extract_new_from_html(html, slug, url):
            if product["id"] not in merged:
                merged[product["id"]] = product
    return list(merged.values())


async def fetch(internal_name: str, type_: str, cache_dir=None):
    slug = CATEGORIES[internal_name]
    cache_key = f"{type_}_{slug}"
    d = cache_dir or CACHE_DIR
    cache_file = Path(d) / f"{cache_key}.json"
    Path(d).mkdir(parents=True, exist_ok=True)

    products: list[dict] | None = None
    delays = RETRY_DELAYS[:MAX_RETRIES]
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            if type_ == "refurbished":
                products = await _fetch_refurbished_html(internal_name)
            else:
                products = await _fetch_new_html(internal_name)
            break
        except Exception as exc:
            logger.warning("Fetch attempt %s/%s failed for %s: %s", attempt, MAX_RETRIES, cache_key, exc)
            if attempt < MAX_RETRIES:
                await asyncio.sleep(delays[attempt - 1])

    if products is None:
        logger.error("Failed to fetch %s after %s attempts; keeping previous cache", cache_key, MAX_RETRIES)
        return

    payload = {
        "updated_at": datetime.now(tz=CST).isoformat(),
        "products": products,
    }
    cache_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    cache.reload(cache_key, d)


async def fetch_all(cache_dir=None):
    for internal_name in CATEGORIES:
        await fetch(internal_name, "new", cache_dir=cache_dir)
        await asyncio.sleep(random.uniform(*INTER_CATEGORY_DELAY))
        if internal_name in REFURBISHED_CATEGORIES:
            await fetch(internal_name, "refurbished", cache_dir=cache_dir)
            await asyncio.sleep(random.uniform(*INTER_CATEGORY_DELAY))
