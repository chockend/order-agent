# order-agent —— 异步电商订单智能客服后端

基于 **FastAPI + PydanticAI + Redis + Docker Compose** 构建的异步 AI Agent 后端服务，面向电商订单查询、状态筛选与取消场景，支持大模型 Tool Calling、SSE 流式对话、Redis 多轮会话持久化及多容器一键部署。

## 核心特性

- **Agent 工具编排与安全校验**：基于 PydanticAI 接入通义千问（`qwen-plus`），封装订单查询、按状态筛选、取消订单等业务工具；利用 Pydantic `BaseModel` 校验请求与响应结构，并在取消订单等写操作中加入状态前置校验与统一异常兜底。
- **全链路异步化与 SSE 流式输出**：使用 `aiosqlite` 替代同步 SQLite 操作，避免阻塞 FastAPI 事件循环；提供 `/chat/stream` 接口，基于 `StreamingResponse` 实现 `text/event-stream` 实时流式推送。
- **Redis 多轮会话持久化**：采用官方异步驱动 `redis.asyncio` 剥离进程内存状态，通过 `ModelMessagesTypeAdapter` 完成 Agent 消息对象的 JSON 序列化与反序列化；使用命名空间 Key（`chat:session_id:{session_id}`）并配置 30 分钟滑动 TTL 过期机制，解决服务重启“失忆”与僵尸会话内存堆积问题。
- **Docker 多容器编排与生命周期管理**：通过 `Dockerfile` 与 `docker-compose.yml` 编排后端与 `redis:7-alpine` 双容器，利用 Compose 内网服务名通信并隐藏 Redis 宿主机端口；结合 Volume 挂载实现 SQLite 业务数据落盘，并通过 FastAPI `lifespan` 钩子实现开机幂等建表与外部连接优雅关闭。

## 系统架构

```text
Client (curl / Web)
   │  POST /chat 或 POST /chat/stream (SSE)
   ▼
┌─────────────────────────────────────────────┐
│        order-agent (FastAPI Container)      │
│  ┌─────────────┐      ┌──────────────────┐  │
│  │  lifespan   │      │   PydanticAI     │  │
│  │ 自动建表/连库 │      │ Agent + Tools    │  │
│  └──────┬──────┘      └────────┬─────────┘  │
└─────────┼──────────────────────┼────────────┘
          │                      │
          │ Docker 内网           │ HTTPS (LLM API)
   ┌──────┴──────┐               ▼
   ▼             ▼         Qwen-Plus API
┌──────────┐ ┌──────────────────┐
│  SQLite  │ │ Redis (7-alpine) │
│ (Volume) │ │  会话历史 + TTL   │
└──────────┘ └──────────────────┘
```

## 技术栈

| 模块 | 技术选型 |
| :--- | :--- |
| Web 框架 | FastAPI + Uvicorn |
| Agent 框架 | PydanticAI + Qwen-Plus API |
| 业务数据库 | SQLite + `aiosqlite`（异步驱动） |
| 会话存储 | Redis 7 + `redis.asyncio` |
| 部署编排 | Docker + Docker Compose |

## 目录结构

```text
order-agent/
├── agent.py             # PydanticAI Agent 定义与订单业务 Tools
├── db.py                # aiosqlite 异步建表（幂等）与订单 CRUD
├── main.py              # FastAPI 路由、lifespan 钩子与 Redis 会话读写
├── Dockerfile           # 后端服务镜像构建文件
├── docker-compose.yml   # FastAPI + Redis 双容器编排配置
├── requirements.txt     # Python 依赖清单
└── .env                 # 本地环境变量（不纳入版本控制）
```

## 快速启动

### 方式一：Docker Compose 一键部署（推荐）

1. **克隆仓库并准备环境变量**

   ```bash
   git clone [https://github.com/chockend/order-agent.git](https://github.com/chockend/order-agent.git)
   cd order-agent
   ```

   在项目根目录创建 `.env` 文件，填入大模型 API 密钥（变量名以 `agent.py` 中实际读取的为准）：

   ```env
   DASHSCOPE_API_KEY=your_api_key_here
   ```

2. **构建并启动双容器**

   ```bash
   docker compose up -d --build
   ```

   启动后服务会自动执行幂等建表、初始化测试订单（如 `ORD-1001`）并校验 Redis 连通性，默认监听 `http://127.0.0.1:8000`。

3. **查看运行状态与日志**

   ```bash
   docker ps
   docker logs order-agent-box
   ```

### 方式二：本地开发启动

确保本地已安装 Python 3.11+ 并启动本地 Redis（默认 `redis://localhost:6379/0`）：

```bash
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## 接口调用与持久化验证

启动后可直接访问 `http://127.0.0.1:8000/docs` 查看交互式 API 文档，或通过终端测试：

### 1. 流式对话（`POST /chat/stream`）

```bash
curl -N -X POST [http://127.0.0.1:8000/chat/stream](http://127.0.0.1:8000/chat/stream) \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo1", "message": "帮我查一下 ORD-1001"}'
```

### 2. 非流式对话（`POST /chat`）

```bash
curl -X POST [http://127.0.0.1:8000/chat](http://127.0.0.1:8000/chat) \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo1", "message": "把已支付的订单列出来"}'
```

### 3. 验证“重启后端不失忆”与 Redis TTL

```bash
# 查看写入 Redis 的会话 Key 及剩余过期时间（默认 1800 秒）
docker exec order-agent-redis redis-cli KEYS "*"
docker exec order-agent-redis redis-cli TTL chat:session_id:demo1

# 仅重启后端容器清空进程内存
docker compose restart order-agent

# 30 分钟内追问同一 session_id，Agent 仍能准确承接上下文
curl -N -X POST [http://127.0.0.1:8000/chat/stream](http://127.0.0.1:8000/chat/stream) \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo1", "message": "刚才查的那笔订单多少钱？"}'
```
