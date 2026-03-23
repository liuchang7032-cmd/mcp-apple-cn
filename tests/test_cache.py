import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import src.cache as cache_module

CST = timezone(timedelta(hours=8))


@pytest.fixture(autouse=True)
def reset_store():
    cache_module._store.clear()
    cache_module._metadata.clear()
    cache_module._loading = False
    yield
    cache_module._store.clear()
    cache_module._metadata.clear()
    cache_module._loading = False


@pytest.fixture
def tmp_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(cache_module, "_cache_dir", str(tmp_path))
    return tmp_path


def write_cache_file(path: Path, products: list, updated_at: str) -> None:
    path.write_text(json.dumps({"updated_at": updated_at, "products": products}), encoding="utf-8")


def test_reload_loads_products_into_store(tmp_cache, sample_products):
    mac_new = [p for p in sample_products if p["category"] == "mac" and p["type"] == "new"]
    write_cache_file(tmp_cache / "new_mac.json", mac_new, "2026-03-19T06:00:00+08:00")
    cache_module.reload("new_mac")
    result = cache_module.get("mac", "new")
    assert len(result) == len(mac_new)
    assert result[0]["id"] == mac_new[0]["id"]


def test_reload_is_atomic_reference_swap(tmp_cache, sample_products):
    mac_new = [sample_products[0]]
    write_cache_file(tmp_cache / "new_mac.json", mac_new, "2026-03-19T06:00:00+08:00")
    cache_module.reload("new_mac")
    old_list = cache_module._store["new_mac"]

    write_cache_file(tmp_cache / "new_mac.json", [sample_products[1]], "2026-03-19T06:01:00+08:00")
    cache_module.reload("new_mac")
    new_list = cache_module._store["new_mac"]

    assert old_list is not new_list


def test_get_returns_empty_list_when_not_loaded():
    assert cache_module.get("mac", "new") == []


def test_get_filters_by_category_and_type(tmp_cache, sample_products):
    write_cache_file(
        tmp_cache / "new_mac.json",
        [p for p in sample_products if p["category"] == "mac" and p["type"] == "new"],
        "2026-03-19T06:00:00+08:00",
    )
    write_cache_file(
        tmp_cache / "refurbished_mac.json",
        [p for p in sample_products if p["category"] == "mac" and p["type"] == "refurbished"],
        "2026-03-19T06:00:00+08:00",
    )
    cache_module.reload("new_mac")
    cache_module.reload("refurbished_mac")
    assert all(p["type"] == "new" for p in cache_module.get("mac", "new"))
    assert all(p["type"] == "refurbished" for p in cache_module.get("mac", "refurbished"))


def test_get_apple_watch_uses_slug(tmp_cache, sample_products):
    watch = [p for p in sample_products if p["category"] == "apple-watch"]
    write_cache_file(tmp_cache / "new_apple-watch.json", watch, "2026-03-19T06:00:00+08:00")
    cache_module.reload("new_apple-watch")
    result = cache_module.get("apple-watch", "new")
    assert len(result) == len(watch)


def test_is_stale_true_for_missing_key():
    assert cache_module.is_stale("new_mac") is True


def test_is_stale_false_for_today(tmp_cache):
    now = datetime.now(tz=CST)
    meta = {"timezone": "Asia/Shanghai", "categories": {"new_mac": now.isoformat()}}
    (tmp_cache / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    cache_module._load_metadata(str(tmp_cache))
    assert cache_module.is_stale("new_mac") is False


def test_is_stale_true_for_yesterday(tmp_cache):
    yesterday = datetime.now(tz=CST) - timedelta(days=1)
    meta = {"timezone": "Asia/Shanghai", "categories": {"new_mac": yesterday.isoformat()}}
    (tmp_cache / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    cache_module._load_metadata(str(tmp_cache))
    assert cache_module.is_stale("new_mac") is True


def test_loading_flag_starts_false():
    assert cache_module._loading is False


def test_is_warming_reflects_loading_flag():
    cache_module._loading = True
    assert cache_module.is_warming() is True
    cache_module._loading = False
    assert cache_module.is_warming() is False
