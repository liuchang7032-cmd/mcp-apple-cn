import pytest

SAMPLE_PRODUCTS = [
    {
        "id": "MQKQ3CH/A",
        "name": "Mac mini (M4, 8GB, 256GB)",
        "price": 4499,
        "category": "mac",
        "subcategory": "mac-mini",
        "type": "new",
        "url": "https://www.apple.com.cn/shop/product/MQKQ3CH/A",
        "specs": {
            "chip": "M4",
            "memory": "8GB",
            "storage": "256GB",
            "display": None,
            "color": None,
        },
    },
    {
        "id": "MQKR3CH/A",
        "name": "Mac mini (M4, 16GB, 256GB)",
        "price": 5499,
        "category": "mac",
        "subcategory": "mac-mini",
        "type": "new",
        "url": "https://www.apple.com.cn/shop/product/MQKR3CH/A",
        "specs": {
            "chip": "M4",
            "memory": "16GB",
            "storage": "256GB",
            "display": None,
            "color": None,
        },
    },
    {
        "id": "FQKQ3CH/A",
        "name": "Refurbished Mac mini (M4, 8GB, 256GB)",
        "price": 3899,
        "category": "mac",
        "subcategory": "mac-mini",
        "type": "refurbished",
        "url": "https://www.apple.com.cn/shop/product/FQKQ3CH/A",
        "specs": {
            "chip": "M4",
            "memory": "8GB",
            "storage": "256GB",
            "display": None,
            "color": None,
        },
    },
    {
        "id": "IPHONE16A",
        "name": "iPhone 16 (128GB, Blue)",
        "price": 5999,
        "category": "iphone",
        "subcategory": "iphone-16",
        "type": "new",
        "url": "https://www.apple.com.cn/shop/product/IPHONE16A",
        "specs": {
            "chip": "A18",
            "memory": None,
            "storage": "128GB",
            "display": "6.1-inch",
            "color": "Blue",
        },
    },
    {
        "id": "WATCH10A",
        "name": "Apple Watch Series 10 (42mm, Blue)",
        "price": 2999,
        "category": "apple-watch",
        "subcategory": "apple-watch-series-10",
        "type": "new",
        "url": "https://www.apple.com.cn/shop/product/WATCH10A",
        "specs": {
            "chip": "S10",
            "memory": None,
            "storage": None,
            "display": "42mm",
            "color": "Blue",
        },
    },
]


@pytest.fixture
def sample_products():
    return SAMPLE_PRODUCTS
