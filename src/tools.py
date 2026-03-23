from typing import Any

import src.cache as cache

WARMING_MESSAGE = "数据正在初始化，请稍后重试"


def _warming_response(base: dict[str, Any]) -> dict[str, Any]:
    base["message"] = WARMING_MESSAGE
    return base


def _substr_match(name: str, query: str) -> bool:
    tokens = [token.lower() for token in query.split() if token.strip()]
    if not tokens:
        return True
    lower_name = name.lower()
    return all(token in lower_name for token in tokens)


def list_products(category: str, type_: str, limit: int = 20) -> dict:
    if cache.is_warming():
        return _warming_response({"found": False, "total": 0, "items": []})

    if type_ == "both":
        all_items = cache.get(category, "new") + cache.get(category, "refurbished")
    else:
        all_items = cache.get(category, type_)

    items = all_items[:limit]
    return {
        "found": True,
        "total": len(all_items),
        "items": [
            {
                "id": p["id"],
                "name": p["name"],
                "price": p["price"],
                "type": p["type"],
                "url": p["url"],
            }
            for p in items
        ],
    }


def search_products(query: str, category: str = "all", limit: int = 20) -> dict:
    if cache.is_warming():
        return _warming_response({"found": False, "total": 0, "items": []})

    if category == "all":
        pool = cache.get_all()
    else:
        pool = cache.get(category, "new") + cache.get(category, "refurbished")
    matched = [p for p in pool if _substr_match(p["name"], query)]
    matched.sort(key=lambda p: (0 if p.get("type") == "new" else 1, p.get("price", 0)))
    items = matched[:limit]
    return {
        "found": True,
        "total": len(matched),
        "items": [
            {
                "id": p["id"],
                "name": p["name"],
                "price": p["price"],
                "type": p["type"],
                "url": p["url"],
            }
            for p in items
        ],
    }


def get_product_specs(product_name: str) -> dict:
    if cache.is_warming():
        return {"found": False, "message": WARMING_MESSAGE}

    for product in cache.get_all():
        if _substr_match(product["name"], product_name):
            return {
                "found": True,
                "product": {
                    "id": product["id"],
                    "name": product["name"],
                    "price": product["price"],
                    "type": product["type"],
                    "specs": product["specs"],
                    "url": product.get("url"),
                },
            }
    return {"found": False, "message": "未找到匹配产品"}


def compare_new_vs_refurbished(product_name: str, limit: int = 10) -> dict:
    if cache.is_warming():
        return {"found": False, "message": WARMING_MESSAGE}

    candidates = [
        p
        for p in cache.get_all()
        if p.get("type") == "new" and _substr_match(p.get("name", ""), product_name)
    ]
    if not candidates:
        return {"found": False, "pairs": [], "message": "未找到匹配新品"}

    pairs: list[dict] = []
    for new_p in candidates:
        ref_list = cache.get(new_p["category"], "refurbished")
        for ref_p in ref_list:
            if (
                new_p.get("subcategory") == ref_p.get("subcategory")
                and new_p["specs"].get("memory") == ref_p["specs"].get("memory")
                and new_p["specs"].get("storage") == ref_p["specs"].get("storage")
            ):
                savings = new_p["price"] - ref_p["price"]
                discount_pct = round((savings / new_p["price"]) * 100, 1) if new_p["price"] else 0.0
                pairs.append(
                    {
                        "new": {
                            "name": new_p["name"],
                            "price": new_p["price"],
                            "url": new_p.get("url"),
                        },
                        "refurbished": {
                            "name": ref_p["name"],
                            "price": ref_p["price"],
                            "url": ref_p.get("url"),
                        },
                        "savings": savings,
                        "discount_pct": discount_pct,
                    }
                )
    pairs = pairs[:limit]
    result: dict[str, Any] = {"found": True, "pairs": pairs}
    if not pairs:
        result["message"] = "该产品当前无官翻在售"
    return result


def compare_models(model1: str, model2: str) -> dict:
    if cache.is_warming():
        return {"found": False, "message": WARMING_MESSAGE}

    def _find(query: str) -> dict | None:
        for item in cache.get_all():
            if _substr_match(item["name"], query):
                return item
        return None

    p1 = _find(model1)
    p2 = _find(model2)
    if p1 is None or p2 is None:
        return {"found": False, "message": "未找到可比较机型"}

    all_keys = set(p1["specs"].keys()) | set(p2["specs"].keys())
    spec_diff = {
        key: [p1["specs"].get(key), p2["specs"].get(key)]
        for key in all_keys
        if p1["specs"].get(key) != p2["specs"].get(key)
    }
    return {
        "found": True,
        "model1": {
            "name": p1["name"],
            "price": p1["price"],
            "specs": p1["specs"],
        },
        "model2": {
            "name": p2["name"],
            "price": p2["price"],
            "specs": p2["specs"],
        },
        "diff": {
            "price_diff": abs(p1["price"] - p2["price"]),
            "spec_diff": spec_diff,
        },
    }
