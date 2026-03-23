# Apple Products MCP Server — Design Spec

**Date:** 2026-03-19
**Status:** Approved
**Scope:** 国区 Apple 新品 + 官翻产品查询 MCP 服务，HTTP SSE，供 openclaw 接入

---

## 1. 目标

构建一个轻量 MCP 服务，提供 Apple 中国大陆官网新品和官方翻新产品的参数查询与价格比较能力，通过 HTTP SSE 协议接入 openclaw。

---

## 2. 技术栈

| 组件 | 选型 | 备注 |
|------|------|------|
| 语言 | Python 3.11+ | |
| MCP 框架 | FastMCP | HTTP SSE 支持 |
| HTTP 客户端 | httpx | 带真实浏览器 headers |
| 定时任务 | APScheduler 4.x | 使用 AsyncScheduler + asyncio |
| 缓存 | 本地 JSON 文件 | 内存加载 |
| 进程管理 | systemd | 非 root 用户运行 |

---

## 3. 文件结构

```
apple-mcp-lc/
├── src/
│   ├── server.py      # FastMCP 入口，HTTP SSE 服务
│   ├── fetcher.py     # 请求 Apple CN API，写入缓存
│   ├── cache.py       # 缓存读写、内存加载、重载
│   ├── scheduler.py   # APScheduler 每日定时刷新
│   ├── tools.py       # 5 个 MCP tool 实现
│   └── config.py      # 端口、刷新时间、品类列表等配置
├── cache/             # JSON 缓存（自动创建）
└── requirements.txt
```

---

## 4. 数据来源

### 数据获取策略

Apple CN 产品页为 JavaScript 渲染 SPA，页面通过 XHR 请求内部 API 加载数据。实现分两步：

**步骤 1（项目启动前）：** 使用浏览器 DevTools Network 面板，在 `apple.com.cn/shop/refurbished/mac` 等页面抓取实际 XHR 请求 URL 和 Headers，记录到 `src/config.py`。

**主要抓取方式：** `httpx` 携带真实浏览器 Headers（User-Agent、Referer、Accept-Language 等）请求已知 XHR 端点。

**兜底方案：** 若某品类 XHR 端点无法直接访问，使用 `playwright-python` 无头浏览器抓取该品类，按品类降级，不影响其他品类。

### 首期支持品类

| 品类 | category 值 | 支持新品 | 支持官翻 |
|------|------------|---------|---------|
| Mac | `mac` | ✓ | ✓ |
| iPhone | `iphone` | ✓ | ✓ |
| iPad | `ipad` | ✓ | ✓ |
| AirPods | `airpods` | ✓ | 待确认* |
| Apple Watch | `apple-watch` | ✓ | 待确认* |

> *Apple CN 官翻商店不一定提供 AirPods/Apple Watch 翻新，项目启动时实测确认，若无则仅保留新品。

### 反爬措施

- 每次请求携带真实浏览器 User-Agent 和 Headers
- 品类间抓取间隔 3–5 秒（随机）
- 失败最多重试 3 次，退避间隔 10s/30s/60s
- 重试全部失败后保留旧缓存并记录日志

---

## 5. 缓存设计

### metadata.json 结构

```json
{
  "timezone": "Asia/Shanghai",
  "categories": {
    "new_mac": "2026-03-19T06:00:00+08:00",
    "new_iphone": "2026-03-19T06:00:00+08:00",
    "new_ipad": "2026-03-19T06:00:00+08:00",
    "new_airpods": "2026-03-19T06:00:00+08:00",
    "new_apple-watch": "2026-03-19T06:00:00+08:00",
    "refurbished_mac": "2026-03-19T06:00:00+08:00",
    "refurbished_iphone": "2026-03-19T06:00:00+08:00",
    "refurbished_ipad": "2026-03-19T06:00:00+08:00"
  }
}
```

- 时间为带时区 ISO 8601 格式
- 文件不存在或字段缺失视为过期，触发抓取
- 各品类独立记录，单品类失败不影响其他品类
- metadata key 使用 slug 形式（含连字符，如 `new_apple-watch`），Python 代码中以字符串字面量引用
- `refurbished_airpods` 和 `refurbished_apple-watch` 暂不出现在 metadata 中，待实测确认国区有售后添加

### 缓存文件布局

```
cache/
├── new_mac.json
├── new_iphone.json
├── new_ipad.json
├── new_airpods.json
├── new_apple-watch.json
├── refurbished_mac.json
├── refurbished_iphone.json
├── refurbished_ipad.json
└── metadata.json
```

### 单条产品数据结构

```json
{
  "id": "MQKQ3CH/A",
  "name": "Mac mini (M4，8GB，256GB)",
  "price": 4499,
  "category": "mac",
  "subcategory": "mac-mini",
  "type": "new",
  "url": "https://www.apple.com.cn/shop/...",
  "specs": {
    "chip": "M4",
    "memory": "8GB",
    "storage": "256GB",
    "display": null,
    "color": null
  }
}
```

### 刷新策略

- 启动时读取 `metadata.json`，各品类独立判断是否当天已更新（Asia/Shanghai）
- APScheduler `AsyncScheduler` 每天 06:00 Asia/Shanghai 触发全量抓取
- 抓取完成后调用 `cache.reload()` 更新内存中的缓存对象（同进程内函数调用）
- 过期或缺失品类立即抓取，其余直接从内存加载

---

## 6. 内存缓存与重载机制

`cache.py` 维护一个模块级单例 `_store: dict[str, list[Product]]`，提供：

```python
async def load_all() -> None: ...   # 启动时从文件/网络加载全部品类到 _store（async，可await fetcher）
def reload(category: str) -> None: ...  # 抓取完成后重载单个品类（同步，单次引用赋值）
def get(category: str, type_: str) -> list[Product]: ...  # tools.py 读取（同步）
```

`scheduler.py` 中的定时任务调用 `fetcher.fetch_all()`，后者逐品类写文件后调用 `cache.reload(category)`，全程同进程内函数调用，无跨进程通信。

**原子性要求：** `reload()` 必须以单次引用赋值（`_store[category] = new_list`）更新内存，不得原地 mutation，确保 asyncio 环境下工具调用读取到完整列表。

**`apple-watch` 命名注意：** 该品类 key 含连字符，在代码中必须始终以字符串字面量引用（`"apple-watch"`），不得作为 Python 标识符使用。`config.py` 中统一用 `"apple_watch"` 作为内部变量名，再映射到 Apple API 的 `"apple-watch"` slug。

---

## 7. MCP Tools

### 工具列表

| Tool | 输入参数 | 返回类型 |
|------|---------|---------|
| `list_products` | `category: str`, `type: "new"\|"refurbished"\|"both"`, `limit: int = 20` | `ProductListResult` |
| `search_products` | `query: str`, `category: str = "all"`, `limit: int = 20` | `ProductListResult` |
| `get_product_specs` | `product_name: str` | `ProductSpecResult` |
| `compare_new_vs_refurbished` | `product_name: str`, `limit: int = 10` | `CompareNRResult` |
| `compare_models` | `model1: str`, `model2: str` | `CompareModelsResult` |

### 输出 Schema

**ProductListResult**
```json
{
  "total": 12,
  "items": [
    {"id": "MQKQ3CH/A", "name": "Mac mini (M4，8GB，256GB)", "price": 4499, "type": "new", "url": "..."}
  ]
}
```

**ProductSpecResult**
```json
{
  "found": true,
  "product": {
    "id": "MQKQ3CH/A", "name": "Mac mini (M4，8GB，256GB)",
    "price": 4499, "type": "new",
    "specs": {"chip": "M4", "memory": "8GB", "storage": "256GB"}
  }
}
```
未找到时：`{"found": false, "message": "未找到匹配产品，请尝试更宽泛的名称"}`

**CompareNRResult**（新品 vs 官翻）
```json
{
  "found": true,
  "pairs": [
    {
      "new": {"name": "...", "price": 4499},
      "refurbished": {"name": "...", "price": 3899},
      "savings": 600,
      "discount_pct": 13.4
    }
  ]
}
```
无官翻对应款时：`{"found": true, "pairs": [], "message": "该产品当前无官翻在售"}`

**CompareModelsResult**
```json
{
  "found": true,
  "model1": {"name": "...", "price": 4499, "specs": {...}},
  "model2": {"name": "...", "price": 5999, "specs": {...}},
  "diff": {"price_diff": 1500, "spec_diff": {"memory": ["8GB", "16GB"], "display": [null, "14 英寸"]}}
}
```

> `spec_diff` 中每个字段为 `[model1值, model2值]`，若某侧该字段为 `null` 则填 `null`，仅列出两侧不同的字段。

### compare_new_vs_refurbished 匹配逻辑

1. 在**全部品类新品**中按 `product_name` 子串匹配（大小写不敏感），得到候选新品列表；搜索跨品类，品类由命中产品自身的 `category` 字段确定
2. 对每个候选新品，**使用该产品的 `category`** 在对应品类官翻缓存中按 `specs`（chip + memory + storage）精确匹配
3. 将所有匹配对截取前 `limit` 条后返回；无匹配对时返回 `pairs: []` 并附说明

### search_products 匹配逻辑

1. `category = "all"` 时，搜索范围为全部品类的新品 + 官翻缓存；指定品类时仅搜索该品类
2. 将 `query` 按空格分词，每个 token 对产品 `name` 做子串匹配（大小写不敏感），所有 token 均命中的产品入选
3. 结果按 `type`（new 优先）排序，截取前 `limit` 条返回

### compare_models 解析逻辑

1. `model1` 和 `model2` 各自在全缓存（新品 + 官翻）中按名称子串匹配，取第一个命中的产品作为代表
2. 若某个参数无匹配，返回 `{"found": false, "message": "未找到 model1/model2，请提供更精确的名称"}`
3. 取两款产品的 `specs` 字段做键级对比，不同的字段列入 `spec_diff`，相同的字段不列出

---

## 8. 数据流

**冷启动说明：** 启动时若有过期品类，抓取任务以后台异步任务运行，SSE 端点立即上线接受连接。在缓存就绪前，Tool 调用返回 `{"found": false, "message": "数据正在初始化，请稍后重试"}`。

`server.py` 的 FastMCP lifespan hook 中以 `asyncio.create_task(cache.load_all())` 触发后台加载，`load_all()` 本身为 `async def`，内部对每个过期品类调用 `await fetcher.fetch(category)` 后调用 `cache.reload(category)`。

```
启动
  └→ SSE 端点立即上线
  └→ asyncio.create_task(cache.load_all())（后台协程）
       ├→ metadata 各品类均为当天 → 从文件加载到内存
       └→ 有过期品类 → await fetcher.fetch(category) → cache.reload(category)

每天 06:00 Asia/Shanghai
  └→ AsyncScheduler → fetcher.fetch_all()（含相同重试逻辑：3次，10s/30s/60s 退避）
       └→ 逐品类：请求 API → 写文件 → cache.reload(category)

Tool 调用
  └→ cache.get(category, type_) → 内存读取，无网络请求
```

---

## 9. 部署

### systemd 服务

```ini
[Unit]
Description=Apple MCP Server
After=network.target

[Service]
User=mcp
Group=mcp
WorkingDirectory=/home/mcp/apple-mcp-lc
ExecStart=/home/mcp/apple-mcp-lc/.venv/bin/python src/server.py
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

> 使用专用非特权用户 `mcp` 运行，避免 root 权限风险。

### 日志

- 输出到 stdout/stderr，由 systemd journald 收集
- 格式：`%(asctime)s [%(levelname)s] %(name)s: %(message)s`
- 关键事件：抓取开始/完成、品类失败、缓存重载、Tool 调用

### openclaw 接入配置

服务默认监听端口 **8080**，可通过 `config.py` 中的 `PORT` 变量修改。

```json
{
  "name": "apple-products",
  "transport": "sse",
  "url": "http://localhost:8080/sse"
}
```

---

## 10. 错误处理

| 场景 | 处理方式 |
|------|---------|
| 单品类 XHR 请求失败（含重试） | 保留旧缓存，记录 ERROR 日志，其他品类不受影响 |
| Tool 查无结果 | 返回 `found: false` + 明确提示文字 |
| Apple API 结构变化 | 解析异常记录 ERROR，人工排查后更新 fetcher |
| metadata.json 缺失/损坏 | 视为全部过期，重新全量抓取 |
| 启动时抓取失败 | 记录日志，服务仍正常启动，返回空缓存提示 |

---

## 11. 后续扩展（不在本期范围）

- 多国区支持（美区、香港区）
- 价格历史记录与趋势
- 主动推送降价通知
- AirPods / Apple Watch 官翻（视国区实际库存确认后添加）
