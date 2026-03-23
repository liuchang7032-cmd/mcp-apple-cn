import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest

import src.fetcher as fetcher_module

MOCK_REFURBISHED_PRODUCTS = [
    {
        "id": "FQKQ3CH/A",
        "name": "Refurbished Mac mini (M4, 8GB, 256GB)",
        "price": 3899,
        "category": "mac",
        "subcategory": "mac-mini",
        "type": "refurbished",
        "url": "https://www.apple.com.cn/shop/product/FQKQ3CH/A",
        "specs": {"chip": "M4", "memory": "8GB", "storage": "256GB", "display": None, "color": None},
    }
]


@pytest.mark.asyncio
async def test_fetch_refurbished_writes_cache_file(tmp_path):
    with patch("src.fetcher._fetch_refurbished_html", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = MOCK_REFURBISHED_PRODUCTS
        await fetcher_module.fetch("mac", "refurbished", cache_dir=str(tmp_path))

    cache_file = tmp_path / "refurbished_mac.json"
    assert cache_file.exists()
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    assert len(data["products"]) == 1
    p = data["products"][0]
    assert p["id"] == "FQKQ3CH/A"
    assert p["price"] == 3899
    assert p["type"] == "refurbished"
    assert p["category"] == "mac"


@pytest.mark.asyncio
async def test_fetch_apple_watch_stores_slug_as_category(tmp_path):
    mock_products = [
        {
            "id": "WATCH10A",
            "name": "Apple Watch Series 10",
            "price": 2999,
            "category": "apple-watch",
            "subcategory": "buy-watch",
            "type": "new",
            "url": "https://www.apple.com.cn/shop/product/WATCH10A",
            "specs": {"chip": "S10", "memory": None, "storage": None, "display": "42mm", "color": None},
        }
    ]
    with patch("src.fetcher._fetch_new_html", new_callable=AsyncMock, return_value=mock_products):
        await fetcher_module.fetch("apple_watch", "new", cache_dir=str(tmp_path))

    data = json.loads((tmp_path / "new_apple-watch.json").read_text(encoding="utf-8"))
    assert data["products"][0]["category"] == "apple-watch"


@pytest.mark.asyncio
async def test_fetch_retries_on_failure(tmp_path):
    call_count = 0

    async def fail_twice_then_succeed(_):
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise httpx.HTTPError("timeout")
        return MOCK_REFURBISHED_PRODUCTS

    with patch("src.fetcher._fetch_refurbished_html", side_effect=fail_twice_then_succeed):
        with patch("asyncio.sleep", new_callable=AsyncMock):
            await fetcher_module.fetch("mac", "refurbished", cache_dir=str(tmp_path))

    assert call_count == 3
    assert (tmp_path / "refurbished_mac.json").exists()


@pytest.mark.asyncio
async def test_fetch_preserves_old_cache_on_total_failure(tmp_path):
    old_data = {"updated_at": "2026-03-18T06:00:00+08:00", "products": [{"id": "OLD"}]}
    (tmp_path / "refurbished_mac.json").write_text(json.dumps(old_data), encoding="utf-8")

    with patch("src.fetcher._fetch_refurbished_html", side_effect=httpx.HTTPError("blocked")):
        with patch("asyncio.sleep", new_callable=AsyncMock):
            await fetcher_module.fetch("mac", "refurbished", cache_dir=str(tmp_path))

    data = json.loads((tmp_path / "refurbished_mac.json").read_text(encoding="utf-8"))
    assert data["products"][0]["id"] == "OLD"


def test_extract_new_from_html_parses_part_number_and_price():
    html = (
        '"productName":"Mac mini"'
        '"products":[{"btrOrFdPartNumber":"MQKQ3CH/A","type":"PRECONFIGURED_BTR",'
        '"priceKey":"m4-10-10","isComingSoon":false}]'
        '"prices":{"m4-10-10":{"amount":4499.00}}'
    )
    parsed = fetcher_module._extract_new_from_html(html, "mac", "https://www.apple.com.cn/shop/buy-mac/mac-mini")
    assert len(parsed) == 1
    assert parsed[0]["id"] == "MQKQ3CH/A"
    assert parsed[0]["price"] == 4499
    assert parsed[0]["category"] == "mac"
    assert parsed[0]["specs"]["chip"] == "M4"


def test_extract_new_from_html_iphone_style_falls_through_accessories_products():
    """iPhone pages have a products[] of accessories (no btrOrFdPartNumber) + prices{} with actual SKUs.
    The Mac-style path should fall through to iPhone-style when no btrOrFdPartNumber items are found."""
    html = (
        '"productName":"iPhone 16"'
        '"products":[{"partNumber":"ACCESSORY1","type":"ACCESSORY"}]'
        '"prices":{"mxu93ch_a":{"product":"MXU93CH/A","amountBeforeTradeIn":5999}}'
    )
    parsed = fetcher_module._extract_new_from_html(html, "iphone", "https://www.apple.com.cn/shop/buy-iphone/iphone-16")
    assert len(parsed) == 1
    assert parsed[0]["id"] == "MXU93CH/A"
    assert parsed[0]["price"] == 5999
    assert parsed[0]["category"] == "iphone"


def test_extract_new_from_html_watch_style_descriptive_keys():
    """Watch pages use descriptive priceKey like 'watch_cases-aluminum-46mm-gpscell'."""
    html = (
        '"productName":"Apple Watch"'
        '"prices":{"watch_cases-aluminum-46mm-gpscell":{"amount":3299}}'
    )
    parsed = fetcher_module._extract_new_from_html(html, "apple-watch", "https://www.apple.com.cn/shop/buy-watch/apple-watch")
    assert len(parsed) == 1
    assert parsed[0]["price"] == 3299
    assert parsed[0]["category"] == "apple-watch"
    assert "铝金属" in parsed[0]["name"]
