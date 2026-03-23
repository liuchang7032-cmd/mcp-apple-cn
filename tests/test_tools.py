import pytest

import src.cache as cache_module
import src.tools as tools_module


@pytest.fixture(autouse=True)
def populate_cache(sample_products):
    cache_module._store.clear()
    cache_module._loading = False
    cache_module._store["new_mac"] = [
        p for p in sample_products if p["category"] == "mac" and p["type"] == "new"
    ]
    cache_module._store["refurbished_mac"] = [
        p for p in sample_products if p["category"] == "mac" and p["type"] == "refurbished"
    ]
    cache_module._store["new_iphone"] = [
        p for p in sample_products if p["category"] == "iphone" and p["type"] == "new"
    ]
    cache_module._store["new_apple-watch"] = [
        p for p in sample_products if p["category"] == "apple-watch" and p["type"] == "new"
    ]
    yield
    cache_module._store.clear()
    cache_module._loading = False


def test_list_products_new_only():
    result = tools_module.list_products("mac", "new")
    assert result["total"] == 2
    assert all(p["type"] == "new" for p in result["items"])


def test_list_products_refurbished_only():
    result = tools_module.list_products("mac", "refurbished")
    assert result["total"] == 1
    assert result["items"][0]["type"] == "refurbished"


def test_list_products_both():
    result = tools_module.list_products("mac", "both")
    assert result["total"] == 3


def test_list_products_total_reflects_pre_limit_count():
    result = tools_module.list_products("mac", "both", limit=2)
    assert result["total"] == 3
    assert len(result["items"]) == 2


def test_list_products_warming_returns_message():
    cache_module._loading = True
    result = tools_module.list_products("mac", "new")
    assert result["total"] == 0
    assert "初始化" in result.get("message", "")


def test_list_products_apple_watch_slug():
    result = tools_module.list_products("apple-watch", "new")
    assert result["total"] == 1


def test_search_products_finds_by_name():
    result = tools_module.search_products("Mac mini")
    assert result["total"] > 0
    assert all("Mac mini" in p["name"] for p in result["items"])


def test_search_products_multi_token_all_must_match():
    result = tools_module.search_products("Mac mini 16GB")
    assert result["total"] == 1
    assert "16GB" in result["items"][0]["name"]


def test_search_products_no_match_returns_empty():
    result = tools_module.search_products("nonexistent product xyz")
    assert result["total"] == 0
    assert result["items"] == []


def test_search_products_new_first():
    result = tools_module.search_products("Mac mini 8GB")
    assert result["items"][0]["type"] == "new"


def test_search_products_category_filter():
    result = tools_module.search_products("mini", category="iphone")
    assert result["total"] == 0


def test_get_product_specs_found():
    result = tools_module.get_product_specs("Mac mini M4 8GB")
    assert result["found"] is True
    assert result["product"]["specs"]["chip"] == "M4"


def test_get_product_specs_not_found():
    result = tools_module.get_product_specs("nonexistent gadget")
    assert result["found"] is False
    assert "message" in result


def test_compare_nr_finds_pair():
    result = tools_module.compare_new_vs_refurbished("Mac mini M4 8GB")
    assert result["found"] is True
    assert len(result["pairs"]) == 1
    pair = result["pairs"][0]
    assert pair["new"]["price"] == 4499
    assert pair["refurbished"]["price"] == 3899
    assert pair["savings"] == 600
    assert abs(pair["discount_pct"] - 13.4) < 0.2


def test_compare_nr_no_refurbished_match():
    result = tools_module.compare_new_vs_refurbished("Mac mini M4 16GB")
    assert result["found"] is True
    assert result["pairs"] == []
    assert "message" in result


def test_compare_nr_respects_limit():
    for i in range(1, 6):
        cache_module._store["new_mac"].append(
            {
                "id": f"EXTRA{i}",
                "name": f"Mac mini (M4, 8GB, {256 * i}GB)",
                "price": 4499 + i * 100,
                "category": "mac",
                "subcategory": "mac-mini",
                "type": "new",
                "url": "",
                "specs": {
                    "chip": "M4",
                    "memory": "8GB",
                    "storage": f"{256 * i}GB",
                    "display": None,
                    "color": None,
                },
            }
        )
    result = tools_module.compare_new_vs_refurbished("Mac mini", limit=1)
    assert len(result["pairs"]) <= 1


def test_compare_models_found():
    result = tools_module.compare_models("Mac mini M4 8GB 256GB", "Mac mini M4 16GB 256GB")
    assert result["found"] is True
    assert result["diff"]["price_diff"] == 1000
    assert "memory" in result["diff"]["spec_diff"]
    assert result["diff"]["spec_diff"]["memory"] == ["8GB", "16GB"]


def test_compare_models_one_not_found():
    result = tools_module.compare_models("Mac mini M4 8GB", "nonexistent device xyz")
    assert result["found"] is False
    assert "message" in result
