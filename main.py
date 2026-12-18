import json
from fastapi.responses import StreamingResponse
from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,Field
from agent import agent
from db import init_db
from contextlib import asynccontextmanager

#1.创建一个 FastAPI 后端服务实例
@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield

app = FastAPI(title="电商订单客服 Agent API",lifespan=lifespan)

SESSION: dict[str,list]={}

#2. 进门安检（请求体）：前端发过来的JSON必须长成{"message":"用户的话"}
class ChatRequest(BaseModel):
    session_id: str = Field(default="default",min_length=1,description="会话ID，用于隔离多轮记忆")
    message: str = Field(...,min_length=1,description="用户输入的问题或指令")

#3. 出门打包（响应体）：我返回给前端的JSON长成{"reply":"Agent的回复"}
class ChatResponse(BaseModel):
    session_id: str = Field(...,description="会话id，同样用来隔离多轮记忆")
    reply: str = Field(...,description="Agent 生成的回复文本")

@app.post("/chat",response_model=ChatResponse)
async def chat(req: ChatRequest):
    try:
        history = SESSION.get(req.session_id,[])

        #调用异步版的 agent.run()，把用户消息传进去
        result = await agent.run(req.message,message_history=history)

        SESSION[req.session_id]=result.all_messages()

        #把大模型最终生成的文本塞进 ChatResponse返回
        return ChatResponse(session_id=req.session_id,reply=result.output)
    except Exception as e:
        #万一阿里云接口超时或断网，别让程序直接吐乱码崩溃，转成标准的500错误
        raise HTTPException(status_code=500,detail=f"Agent处理异常：{str(e)}")
@app.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    history = SESSION.get(req.session_id,[])
    async def event_generator():
        try:
            async with agent.run_stream(req.message,message_history=history) as result:
                async for chunk in result.stream_text(delta=True):
                    payload = json.dumps({"content":chunk},ensure_ascii=False)
                    yield f"data: {payload}\n\n"

                SESSION[req.session_id] = result.all_messages()
            yield"data: [DONE]\n\n"
        except Exception as e:
            err_payload = json.dumps({"error": str(e)},ensure_ascii=False)
            yield f"data: {err_payload}\n\n"
    return StreamingResponse(event_generator(),media_type="text/event-stream")