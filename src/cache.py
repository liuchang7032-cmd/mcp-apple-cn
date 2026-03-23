import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.config import CACHE_DIR, CATEGORIES, REFURBISHED_CATEGORIES, TIMEZONE

logger = logging.getLogger(__name__)

CST = timezone(timedelta(hours=8))

_store: dict[str, list[dict]] = {}
_metadata: dict[str, datetime] = {}
_loading: bool = False
_cache_dir: str = CACHE_DIR


def _load_metadata(cache_dir=None):
    global _metadata
    d = cache_dir or _cache_dir
    path = Path(d) / "metadata.json"
    if not path.exists():
        _metadata = {}
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        categories = data.get("categories", {})
        _metadata = {
            k: datetime.fromisoformat(v)
            for k, v in categories.items()
            if isinstance(v, str)
        }
    except Exception as exc:
        logger.error("Failed to load metadata: %s", exc)
        _metadata = {}


def _save_metadata(cache_dir=None):
    d = cache_dir or _cache_dir
    Path(d).mkdir(parents=True, exist_ok=True)
    data = {
        "timezone": TIMEZONE,
        "categories": {k: v.isoformat() for k, v in _metadata.items()},
    }
    (Path(d) / "metadata.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def is_stale(cache_key: str) -> bool:
    if cache_key not in _metadata:
        return True
    last = _metadata[cache_key]
    if last.tzinfo is None:
        last = last.replace(tzinfo=CST)
    return last.astimezone(CST).date() < datetime.now(tz=CST).date()


def is_warming() -> bool:
    return _loading


def reload(cache_key: str, cache_dir=None):
    d = cache_dir or _cache_dir
    path = Path(d) / f"{cache_key}.json"
    if not path.exists():
        logger.warning("Cache file not found: %s", path)
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        new_list = data.get("products", [])
        _store[cache_key] = new_list
        updated = data.get("updated_at")
        if isinstance(updated, str):
            _metadata[cache_key] = datetime.fromisoformat(updated)
        logger.info("Reloaded %s with %s products", cache_key, len(new_list))
    except Exception as exc:
        logger.error("Failed to reload %s: %s", cache_key, exc)


def get(category: str, type_: str) -> list[dict]:
    return _store.get(f"{type_}_{category}", [])


def get_all() -> list[dict]:
    items: list[dict] = []
    for chunk in _store.values():
        items.extend(chunk)
    return items


async def load_all(cache_dir=None):
    global _loading
    from src import fetcher

    d = cache_dir or _cache_dir
    Path(d).mkdir(parents=True, exist_ok=True)
    _load_metadata(d)
    _loading = True
    try:
        for internal_name, slug in CATEGORIES.items():
            new_key = f"new_{slug}"
            if is_stale(new_key):
                await fetcher.fetch(internal_name, "new", cache_dir=d)
            else:
                reload(new_key, d)

            if internal_name in REFURBISHED_CATEGORIES:
                ref_key = f"refurbished_{slug}"
                if is_stale(ref_key):
                    await fetcher.fetch(internal_name, "refurbished", cache_dir=d)
                else:
                    reload(ref_key, d)
        _save_metadata(d)
    finally:
        _loading = False
