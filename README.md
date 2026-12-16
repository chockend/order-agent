# Order-Agent · 电商订单管理 AI Agent 后端系统

基于 **FastAPI + PydanticAI + aiosqlite** 构建的异步电商订单智能体后端服务。面向电商售后场景，支持自然语言查单、按状态筛选、受控取消订单、多轮会话隔离与 SSE 流式响应，通过“提示词软约束 + 后端代码硬拦截”防范大模型越权操作。

---

## 核心特性

* **Function Calling 工具挂载：** 通过 `@agent.tool_plain` 暴露 `query_order`、`list_order_by_status`、`cancel_order` 三个业务工具，结合 Pydantic 结构化模型（`OrderResponse`）实现自然语言到本地数据库的动态路由。
* **双重业务风控（软约束 + 硬拦截）：** 结合 System Prompt 约束与 Python 代码级前置校验（订单存在性检查、状态合法性白名单、中英文状态映射兼容、已发货/已签收订单取消拦截），将写操作执行权严格收口在后端；SQL 全面采用参数化查询防范 SQL 注入。
* **全链路异步与流式响应：** 基于 FastAPI `async/await` 与 `aiosqlite` 构建非阻塞异步数据访问链路，支持 `POST /chat` 与 `POST /chat/stream`（SSE 逐字流式输出）。
* **多轮会话隔离与 Token 监控：** 通过 `session_id` 与 `message_history` 维护多用户独立上下文及代词指代消解；接入 Token 消耗统计，辅助精简提示词、控制推理开销。

---

## 目录结构

```text
order-agent/
├── main.py            # FastAPI 入口、路由（/chat、/chat/stream）与会话管理
├── agent.py           # PydanticAI Agent 定义、系统提示词、OrderResponse 与工具注册
├── db.py              # aiosqlite 异步数据访问层、建表初始化与订单状态校验
├── requirements.txt   # 项目依赖
├── .env.example       # 环境变量配置模板
└── README.md
```

---

## 快速启动

### 1. 克隆项目并安装依赖

```bash
git clone https://github.com/chockend/order-agent.git
cd order-agent
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 配置环境变量

在根目录新建 `.env` 文件并填入阿里云百炼接口配置：

```env
OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_API_KEY=你的百炼API_KEY
PYDANTIC_AI_NO_BANNER=1
```

### 3. 初始化数据库与启动服务

```bash
python db.py
uvicorn main:app --reload --port 8000
```

启动后访问 `http://127.0.0.1:8000/docs`，即可在 Swagger 页面调试 `POST /chat` 与 `POST /chat/stream` 接口。

---

## 演进规划（Roadmap）

* [x] FastAPI + `aiosqlite` 全链路异步改造
* [x] `/chat/stream` SSE 流式响应与 `session_id` 多轮会话隔离
* [x] 双重业务风控拦截与 Token 消耗监控
* [ ] 使用 Redis 替换内存会话存储（支持多 Worker 与 TTL 过期）
* [ ] 对话历史滑动窗口与摘要压缩（控制超长上下文 Token 消耗）
* [ ] 补充 Docker Compose 一键部署配置与自动化单元测试
