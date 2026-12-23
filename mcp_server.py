from contextlib import asynccontextmanager
from typing import Literal
from mcp.server import MCPServer
from db import init_db,get_order_by_id,get_orders_by_status,update_order_status


@asynccontextmanager
async def app_lifespan(server: MCPServer):
    await init_db()
    yield {}

mcp = MCPServer("OrderPilot-MCP",lifespan=app_lifespan)

@mcp.tool()
async def query_order(order_id: str) -> dict | str:
    """根据订单号查询单个订单的详细信息（商品名、金额、状态、下单时间）。

    Args:
        order_id: 订单号，例如 ORD-1001
    """
    order_id = order_id.strip().upper()
    print(f"🔧[工具触发] query_order,收到参数：{order_id}",flush=True)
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

    print(f"🔧[工具触发] list,收到参数:{status}",flush=True)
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
    print(f"🔧[工具触发]cancel_order,收到参数:{order_id}",flush=True)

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

    # 安检门 4：走到这里说明是 pending 或 paid,调用 update_order_status 改成 "cancelled"
    success = await update_order_status(order_id, "cancelled")
    if success:
        return f"取消成功：订单{order_id}({order['product_name']})状态已更新为 cancelled"
    return f"取消失败：数据库更新异常，请稍后再试"

if __name__ =="__main__":
    mcp.run(transport="streamable-http", host="0.0.0.0",port=8001)