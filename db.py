import asyncio
import aiosqlite
import os
from pathlib import Path

DB_PATH = os.getenv("DB_PATH","orders.db")
Path(DB_PATH).parent.mkdir(parents=True,exist_ok=True)

async def init_db():
    async with aiosqlite.connect(DB_PATH)as db:
        await db.execute('''
        CREATE TABLE IF NOT EXISTS orders(
        order_id TEXT PRIMARY KEY,
        product_name TEXT NOT NULL,
        amount REAL NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL
        )
        ''')
    
        sample_orders = [
            ("ORD-1001", "无线机械键盘", 299.0, "shipped", "2026-12-01 10:30:00"),
            ("ORD-1002", "人体工学鼠标", 189.5, "pending", "2026-12-04 21:15:00"),
            ("ORD-1003", "27寸4K显示器", 1899.0, "delivered", "2026-11-25 09:00:00"),
            ("ORD-1004", "Type-C拓展坞", 149.0, "pending", "2026-12-05 08:40:00"),
            ("ORD-1005", "笔记本散热支架", 89.0, "cancelled", "2026-11-28 16:45:00"),
            ("ORD-1006", "桌面屏幕挂灯", 169.0, "paid", "2026-12-03 19:20:00"),
            ("ORD-1007", "硅胶腕托", 45.9, "delivered", "2026-11-22 11:10:00"),
            ("ORD-1008", "氮化镓65W充电头", 99.0, "pending", "2026-12-05 11:05:00"),
            ("ORD-2008", "降噪蓝牙耳机", 599.0, "paid", "2026-12-02 14:20:00"),
            ("ORD-9527", "便携充电宝", 129.0, "shipped", "2026-12-03 09:15:00"),
        ]

        await db.executemany(
        "INSERT OR IGNORE INTO orders VALUES(?,?,?,?,?)",
        sample_orders,
    )
        await db.commit()

async def get_order_by_id(order_id:str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM orders WHERE order_id=?",(order_id,))as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

async def get_orders_by_status(status: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM orders WHERE status=?",(status,))as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def update_order_status(order_id: str, new_status: str) ->bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "UPDATE orders SET status = ? WHERE order_id=?",
            (new_status,order_id)
        ) as cursor:
            await db.commit()
            return cursor.rowcount > 0

async def main():
    #1.建表 + 写入测试数据
    await init_db()
    print("1.数据初始化完成")

    #测试按照订单号查询数据

    print("2.查ORD-1001:",await get_order_by_id("ORD-1001"))
    print("2.查询不存在的数据:",await get_order_by_id("ORD-0000"))

    #测试按照状态查询数据
    await init_db()
    print("3.所有待付款的订单:",await get_orders_by_status("pending"))
    #测试修改状态

    print("4.修改 ORD-1002 结果:",await update_order_status("ORD-1002","cancelled"))
    print("4.改完再查ORD-1002 结果:",await get_order_by_id("ORD-1002"))
    print("4.修改不存在的单号结果:",await update_order_status("ORD-0000","cancelled"))

if __name__ == "__main__":
    asyncio.run(main())
