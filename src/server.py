import asyncio
import logging
from contextlib import asynccontextmanager

from fastmcp import FastMCP

from src import cache, tools
from src.config import HOST, PORT
from src.scheduler import create_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

@asynccontextmanager
async def lifespan(app):
    _ = app
    asyncio.create_task(cache.load_all())
    scheduler = create_scheduler()
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown()


mcp = FastMCP("apple-products", lifespan=lifespan)


@mcp.tool()
def list_products(category: str, type_: str = "both", limit: int = 20) -> dict:
    return tools.list_products(category, type_, limit)


@mcp.tool()
def search_products(query: str, category: str = "all", limit: int = 20) -> dict:
    return tools.search_products(query, category, limit)


@mcp.tool()
def get_product_specs(product_name: str) -> dict:
    return tools.get_product_specs(product_name)


@mcp.tool()
def compare_new_vs_refurbished(product_name: str, limit: int = 10) -> dict:
    return tools.compare_new_vs_refurbished(product_name, limit)


@mcp.tool()
def compare_models(model1: str, model2: str) -> dict:
    return tools.compare_models(model1, model2)


if __name__ == "__main__":
    logging.getLogger(__name__).info("Starting server on %s:%s", HOST, PORT)
    mcp.run(transport="sse", host=HOST, port=PORT)
