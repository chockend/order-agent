from unittest.mock import AsyncMock
import pytest
import mcp_server


@pytest.mark.asyncio
async def test_cancel_shipped_blocked(monkeypatch):
    fake_get = AsyncMock(
        return_value={
            "order_id": "ORD-1001",
            "status": "shipped",
            "product_name": "测试耳机",
        },
    )
    fake_update = AsyncMock(return_value=True)

    monkeypatch.setattr(mcp_server, "get_order_by_id", fake_get)
    monkeypatch.setattr(mcp_server, "update_order_status", fake_update)

    result = await mcp_server.cancel_order("ORD-1001")

    assert "发货" in result
    assert "人工" in result
    fake_update.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancel_unknown_status_blocked(monkeypatch):
    fake_get = AsyncMock(
        return_value={
            "order_id": "ORD-1001",
            "status": "refunding",
            "product_name": "测试耳机",
        },
    )
    fake_update = AsyncMock(return_value=True)

    monkeypatch.setattr(mcp_server, "get_order_by_id", fake_get)
    monkeypatch.setattr(mcp_server, "update_order_status", fake_update)

    result = await mcp_server.cancel_order("ORD-1001")

    assert "取消失败" in result
    fake_update.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancel_not_found(monkeypatch):
    fake_get = AsyncMock(return_value=None)
    fake_update = AsyncMock(return_value=True)

    monkeypatch.setattr(mcp_server, "get_order_by_id", fake_get)
    monkeypatch.setattr(mcp_server, "update_order_status", fake_update)

    result = await mcp_server.cancel_order("ORD-1001")

    assert "未找到" in result
    fake_update.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancel_shipped_already_cancelled(monkeypatch):
    fake_get = AsyncMock(
        return_value={
            "order_id": "ORD-1001",
            "status": "cancelled",
            "product_name": "测试耳机",
        },
    )
    fake_update = AsyncMock(return_value=True)

    monkeypatch.setattr(mcp_server, "get_order_by_id", fake_get)
    monkeypatch.setattr(mcp_server, "update_order_status", fake_update)

    result = await mcp_server.cancel_order("ORD-1001")

    assert "已取消" in result
    fake_update.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancel_delivered_blocked(monkeypatch):
    fake_get = AsyncMock(
        return_value={
            "order_id": "ORD-1001",
            "status": "delivered",
            "product_name": "测试耳机",
        },
    )
    fake_update = AsyncMock(return_value=True)

    monkeypatch.setattr(mcp_server, "get_order_by_id", fake_get)
    monkeypatch.setattr(mcp_server, "update_order_status", fake_update)

    result = await mcp_server.cancel_order("ORD-1001")

    assert "人工" in result
    fake_update.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancel_pending_success(monkeypatch):
    fake_get = AsyncMock(
        return_value={
            "order_id": "ORD-1004",
            "status": "pending",
            "product_name": "测试耳机",
        },
    )
    fake_update = AsyncMock(return_value=True)

    monkeypatch.setattr(mcp_server, "get_order_by_id", fake_get)
    monkeypatch.setattr(mcp_server, "update_order_status", fake_update)

    result = await mcp_server.cancel_order("  ord-1004  ")

    assert "取消成功" in result
    assert "ORD-1004" in result
    fake_update.assert_awaited_once_with("ORD-1004", "cancelled")


@pytest.mark.asyncio
async def test_cancel_db_failed(monkeypatch):
    fake_get = AsyncMock(
        return_value={
            "order_id": "ORD-1001",
            "status": "paid",
            "product_name": "测试耳机",
        },
    )
    fake_update = AsyncMock(return_value=False)

    monkeypatch.setattr(mcp_server, "get_order_by_id", fake_get)
    monkeypatch.setattr(mcp_server, "update_order_status", fake_update)

    result = await mcp_server.cancel_order("ORD-1001")

    assert "数据库更新异常" in result
