import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()  # 如果你平时项目里不是用 dotenv 读 .env 的，按你 agent.py 的写法来

client = OpenAI(
    api_key=os.getenv("QWEN_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

resp = client.embeddings.create(
    model="text-embedding-v3",  # 不通的话可以试试 v4，或者按百炼控制台里的名字填
    input="蓝牙耳机拆封了能退吗",
)

vec = resp.data[0].embedding
print("向量长度:", len(vec))
print("前 5 个数:", vec[:5])