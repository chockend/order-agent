import aiosqlite
import asyncio

async def fake_llm_stream(text: str):
    async with