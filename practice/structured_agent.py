import os
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai import Agent
from dotenv import load_dotenv
from pydantic import BaseModel,Field
from typing import Literal

load_dotenv()

Provider=OpenAIProvider(
    base_url=os.getenv("OpenAI_BASE_URL"),
    api_key=os.getenv("QWEN_API_KEY")
)

model=OpenAIChatModel(
    "qwen-plus",
    provider=Provider
)

class OrderResponse(BaseModel):
    intent: Literal["query_order","cancel_order","other"]=Field(
        description="用户的意图分类:query_order 表示查询订单状态或物流进度;cancel_order 表示用户取消订单的时候;other 当用户打招呼或询问其他预订单无关信息的时候"
    )

    reply:str = Field(
        description="参考淘宝客服的风格和语气,偶尔可以回复几个表情;如果用户要查单或取消但没提供订单号，在这里礼貌引导对方补充订单号"
    )

    order_id: str | None = Field(
        default=None,
        description="从用户原话中提取的订单号(例如 ORD-1001);如果用户没有提,必须返回null,严禁自己编造",
    )

agent = Agent(
    model,
    output_type=OrderResponse,
    system_prompt="你是一个专业的电商订单客服助手，负责识别用户意图并提取订单号。",
)

result=agent.run_sync("急死了，那个号是 ORD-9527 的快递三天没动静了，帮我看看")

print(result.output)
print(result.usage)
print("类型：",type(result.output))
print("直接取字段：",result.output.intent,result.output.order_id)
print("转成标准JSON：\n",result.output.model_dump_json(indent=2))