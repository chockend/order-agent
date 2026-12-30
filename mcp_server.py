from contextlib import asynccontextmanager
from typing import Literal
from mcp.server import MCPServer
from db import init_db,get_order_by_id,get_orders_by_status,update_order_status
from pathlib import Path
from rag import load_and_chunk_policies, build_or_load_index, search_policy
import sys


BASE_DIR = Path(__file__).resolve().parent
POLICY_MD = BASE_DIR / "knowledge" / "policies.md"
INDEX_JSON = BASE_DIR / "data" / "policy_index.json"

_policy_index = None


def get_policy_index():
    global _policy_index
    if _policy_index is None:
        chunks = load_and_chunk_policies(POLICY_MD)
        _policy_index = build_or_load_index(chunks,str(INDEX_JSON))
    return _policy_index

@asynccontextmanager
async def app_lifespan(server: MCPServer):
    await init_db()
    yield {}

mcp = MCPServer("OrderPilot-MCP",lifespan=app_lifespan)

@mcp.tool()
def search_after_sales_policy(query: str) -> str:
    """
    查询商城售后政策手册。当用户询问退换货、七天无理由、拆封规则、显示器坏点、运费谁出、
    质保或人工客服时间调用
    """
    index = get_policy_index()
    hits = search_policy(query,index,top_k=3)
    if not hits:
        return "未检索到相关售后政策，建议转人工客服确认。"
    lines = []
    for item in hits:
        policy_id = item["id"]
        title = item["title"]
        content = item["content"]
        line = f"{policy_id} | {title}\n{content}"
        lines.append(line)

    return "\n\n".join(lines)

@mcp.tool()
async def query_order(order_id: str) -> dict | str:
    """根据订单号查询单个订单的详细信息（商品名、金额、状态、下单时间）。

    Args:
        order_id: 订单号，例如 ORD-1001
    """
    order_id = order_id.strip().upper()
    print(f"🔧[工具触发] query_order,收到参数：{order_id}",flush=True,file=sys.stderr)
    order = await get_order_by_id(order_id)
    if order is None:
        return f"未找到订单号为{order_id}的记录"
    return order

@mcp.tool()
async def list_order_by_status(status: Literal["pending", "paid", "delivered", "shipped", "cancelled"]) -> list[dict] | str:
    """根据订单状态查询一个或多个订单的详细信息（商品名、金额、状态、下单时间）。

    Args:
        status: 状态，例如 pending(待付款), paid(已付款), cancelled(已取消), shipped(已发货), delivered(已签收)
    """
    STATUS_MAP = {
        "待付款": "pending",
        "未付款": "pending",
        "已付款": "paid",
        "已发货": "shipped",
        "已签收": "delivered",
        "已取消": "cancelled",
    }
    VALID_STATUSES = {"pending", "paid", "shipped", "delivered", "cancelled"}

    status = status.strip().lower()
    status = STATUS_MAP.get(status, status)

    if status not in VALID_STATUSES:
        return f"查询失败：不支持的状态 '{status}',合法状态仅有：{','.join(sorted(VALID_STATUSES))}"

    print(f"🔧[工具触发] list,收到参数:{status}",flush=True,file=sys.stderr)
    orders = await get_orders_by_status(status)
    if not orders:
        return f"未找到状态为{status}的记录"
    return orders


@mcp.tool()
async def cancel_order(order_id: str) -> str:
    """取消指定订单号的订单。只有待付款（pending）或已付款（paid）的订单允许取消。

    Args:
        order_id: 订单号，例如：ORD-1004
    """
    order_id = order_id.strip().upper()
    print(f"🔧[工具触发]cancel_order,收到参数:{order_id}",flush=True,file=sys.stderr)

    # 安检门 1:先查库，单号不存在直接拦掉
    order = await get_order_by_id(order_id)
    if order is None:
        return f"取消失败：未找到订单号{order_id}"

    status = order["status"]

    # 安检门 2: 如果已经是 "cancelled",返回提示(不要重复改库)
    if status == "cancelled":
        return f"取消失败：订单 {order_id} 此前已经是已取消状态，无需重复取消。"

    # 安检门 3: 如果是 "shipped" 或 "delivered",写死拦住，提示联系人工售后
    if status in ("shipped", "delivered"):
        return f"订单已发货或签收，请联系人工客服进行退款"

    # 白名单兜底：只放行 pending 或 paid，拦住任何未知/异常状态
    if status not in ("pending", "paid"):
        return f"取消失败：订单 {order_id} 当前状态为 {status}，不支持取消，请联系人工客服。"

    # 安检门 4：走到这里说明是 pending 或 paid,调用 update_order_status 改成 "cancelled"
    success = await update_order_status(order_id, "cancelled")
    if success:
        return f"取消成功：订单{order_id}({order['product_name']})状态已更新为 cancelled"
    return f"取消失败：数据库更新异常，请稍后再试"

if __name__ =="__main__":
    mcp.run(transport="streamable-http", host="0.0.0.0",port=8001)