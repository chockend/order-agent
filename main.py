import json
from fastapi.responses import StreamingResponse
from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,Field
from agent import agent
from db import init_db
from contextlib import asynccontextmanager
import os
import redis.asyncio as redis
from pydantic_ai import ModelMessagesTypeAdapter
from redis.exceptions import RedisError


#1.创建一个 FastAPI 后端服务实例
@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    app.state.redis = redis.from_url(
        redis_url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2
    )
    try:
        await app.state.redis.ping()
        print("Redis 连接成功！", flush=True)
    except RedisError as e:
        print(f"警告: Redis 启动连接失败，已降级为无状态模式：{e}",flush=True)
    yield
    await app.state.redis.aclose()

app = FastAPI(title="电商订单客服 Agent API",lifespan=lifespan)

SESSION_TTL = 1800

#2. 进门安检（请求体）：前端发过来的JSON必须长成{"message":"用户的话"}
class ChatRequest(BaseModel):
    session_id: str = Field(default="default",min_length=1,description="会话ID，用于隔离多轮记忆")
    message: str = Field(...,min_length=1,description="用户输入的问题或指令")

#3. 出门打包（响应体）：我返回给前端的JSON长成{"reply":"Agent的回复"}
class ChatResponse(BaseModel):
    session_id: str = Field(...,description="会话id，同样用来隔离多轮记忆")
    reply: str = Field(...,description="Agent 生成的回复文本")

async def get_history(session_id: str) ->list:
    key = f"chat:session_id:{session_id}"
    try:
        raw_data = await app.state.redis.get(key)
        if raw_data is None:
            return []
        else:
            return ModelMessagesTypeAdapter.validate_json(raw_data)
    except RedisError as e:
        print(f"读取会话历史失败，已降级为单论模式：{e}",flush=True)

async def save_history(session_id: str,messages: list) ->None:
    key = f"chat:session_id:{session_id}"
    try:
        data = ModelMessagesTypeAdapter.dump_json(messages).decode("utf-8")
        await app.state.redis.set(key,data,ex=SESSION_TTL)
    except RedisError as e:
        print(f"存储会话失败，已跳过写入: {e}",flush=True,)

@app.post("/chat",response_model=ChatResponse)
async def chat(req: ChatRequest):
    try:
        history = await get_history(req.session_id)

        #调用异步版的 agent.run()，把用户消息传进去
        result = await agent.run(req.message,message_history=history)

        await save_history(req.session_id, result.all_messages())

        #把大模型最终生成的文本塞进 ChatResponse返回
        return ChatResponse(session_id=req.session_id,reply=result.output)
    except Exception as e:
        #万一阿里云接口超时或断网，别让程序直接吐乱码崩溃，转成标准的500错误
        raise HTTPException(status_code=500,detail=f"Agent处理异常：{str(e)}")
@app.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    history = await get_history(req.session_id)
    async def event_generator():
        try:
            async with agent.run_stream(req.message,message_history=history) as result:
                async for chunk in result.stream_text(delta=True):
                    payload = json.dumps({"content":chunk},ensure_ascii=False)
                    yield f"data: {payload}\n\n"

                await save_history(req.session_id, result.all_messages())
            yield"data: [DONE]\n\n"
        except Exception as e:
            err_payload = json.dumps({"error": str(e)},ensure_ascii=False)
            yield f"data: {err_payload}\n\n"
    return StreamingResponse(event_generator(),media_type="text/event-stream")