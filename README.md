# 电商订单智能客服 Agent (order-agent)

基于 **Python 3.11 + Pydantic-AI + FastAPI + SQLite** 构建的电商订单智能客服后端服务，接入阿里云百炼 `qwen-plus` 模型，支持自然语言查单、状态筛选、业务规则校验取消订单及多轮会话记忆隔离。

## 目录结构

```text
order-agent/
├── db.py               # 数据访问层：SQLite 建表、初始化及参数化 CRUD 操作
├── agent.py            # Agent 核心层：模型配置、System Prompt 与工具函数挂载
├── main.py             # Web 接口层：FastAPI 异步路由、Pydantic 数据校验与会话隔离
├── orders.db           # 本地 SQLite 数据库文件（运行 db.py 自动生成）
├── practice/           # 前期学习归档脚本（基础对话与结构化输出实验）
├── .env                # 环境变量配置（API Key 与 Base URL，不纳入版本控制）
└── requirements.txt    # 项目依赖清单

核心特性
Function Calling 工具挂载：通过 @agent.tool_plain 暴露 query_order、list_order_by_status、cancel_order 三个业务工具，实现大模型与本地数据库的读写交互。

双重业务风控（软约束 + 硬拦截）：结合 System Prompt 约束与 Python 代码级前置校验（订单存在性检查、状态合法性白名单、中英文状态映射兼容、已发货/已签收订单取消拦截），杜绝模型幻觉或越权修改数据。

异步接口与多轮记忆隔离：基于 FastAPI async/await 异步调用 agent.run()，通过 session_id 与 message_history 实现多用户上下文隔离及代词指代追问。

快速启动

安装依赖
Bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

配置环境变量
在根目录新建 .env 文件并填入百炼接口配置：

代码段
OPENAI_BASE_URL=[https://dashscope.aliyuncs.com/compatible-mode/v1](https://dashscope.aliyuncs.com/compatible-mode/v1)
QWEN_API_KEY=你的百炼API_KEY
PYDANTIC_AI_NO_BANNER=1
初始化数据库与启动服务

Bash
python db.py
uvicorn main:app --reload
服务启动后访问 http://127.0.0.1:8000/docs 即可在 Swagger 页面调试 POST /chat 接口。