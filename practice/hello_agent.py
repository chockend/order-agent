import os
from dotenv import load_dotenv
from pydantic_ai import Agent
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.models.openai import OpenAIChatModel

load_dotenv()

#一、传接口地址和钥匙
provider = OpenAIProvider(
    base_url=os.getenv("OPENAI_BASE_URL"),
    api_key=os.getenv("QWEN_API_KEY")
)

#二、挑一个具体模型，接上地址和钥匙
model=OpenAIChatModel(
    "qwen-plus",
    provider=provider
)

agent = Agent(
    model,
    system_prompt="你是一个温柔且知识储配非常丰富的订单客服.",
)

result=agent.run_sync("你好，我想要一台运行流畅的手机。")
print(result.output)
print(result.usage)