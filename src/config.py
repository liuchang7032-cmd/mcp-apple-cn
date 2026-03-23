import os

PORT = int(os.environ.get("PORT", "8080"))
HOST = "0.0.0.0"
CACHE_DIR = "cache"
REFRESH_HOUR = 6
TIMEZONE = "Asia/Shanghai"
MAX_RETRIES = 3
RETRY_DELAYS = [10, 30, 60]
INTER_CATEGORY_DELAY = (3, 5)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://www.apple.com.cn/",
}

# category内部名 -> slug (product["category"]始终存储slug)
# 注意: apple-watch slug含连字符，代码中始终用字符串字面量引用
CATEGORIES: dict[str, str] = {
    "mac": "mac",
    "ipad": "ipad",
    "iphone": "iphone",
    "apple_watch": "apple-watch",
}

# 确认有官翻的品类（国区2026-03实测）
REFURBISHED_CATEGORIES: set[str] = {"mac", "ipad"}

# 官翻页面URL（GET HTML，提取 window.REFURB_GRID_BOOTSTRAP）
REFURBISHED_URLS: dict[str, str] = {
    "mac": "https://www.apple.com.cn/shop/refurbished/mac",
    "ipad": "https://www.apple.com.cn/shop/refurbished/ipad",
}

# 新品页面URL（GET HTML，提取嵌入的产品数据）
# Mac拆分为子页面以获取完整产品线
NEW_PRODUCT_URLS: dict[str, list[str]] = {
    "mac": [
        "https://www.apple.com.cn/shop/buy-mac/mac-mini",
        "https://www.apple.com.cn/shop/buy-mac/macbook-air",
        "https://www.apple.com.cn/shop/buy-mac/macbook-pro",
        "https://www.apple.com.cn/shop/buy-mac/imac",
    ],
    "iphone": [
        "https://www.apple.com.cn/shop/buy-iphone/iphone-16",
        "https://www.apple.com.cn/shop/buy-iphone/iphone-17e",
    ],
    "ipad": [],  # 暂无可用新品URL
    "apple_watch": [
        "https://www.apple.com.cn/shop/buy-watch/apple-watch",
        "https://www.apple.com.cn/shop/buy-watch/apple-watch-se",
        "https://www.apple.com.cn/shop/buy-watch/apple-watch-ultra",
    ],
}
