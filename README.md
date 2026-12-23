# OrderPilot (`order-agent`) —— 异步电商订单智能客服后端

基于 **FastAPI + PydanticAI + MCP (Model Context Protocol) + Redis + Docker Compose** 构建的异步 AI Agent 后端服务，面向电商订单查询、状态筛选与取消场景，支持工具层跨进程解耦、SSE 流式对话、Redis 多轮会话持久化及三容器一键编排。

## 核心特性

- **MCP 工具层跨进程解耦与最小权限**：将订单业务工具拆分为独立服务 `order-mcp`（基于 `mcp.server.MCPServer`，服务名 `OrderPilot-MCP`），与 FastAPI 主服务 `order-agent` 通过 **Streamable HTTP**（`8001` 端口）通信；`order-agent` 不再直接引用 `db.py` 或挂载 `./data`，避免多容器并发读写 SQLite 引发锁库；`order-mcp` 不挂载 `.env`（隔离大模型 API Key）也不依赖 Redis，降低耦合与密钥暴露面。
- **双层安全约束与参数校验**：利用 Pydantic `BaseModel` 校验请求/响应结构，结合 `system_prompt` 约束大模型必须调用工具且不编造结果（软约束），并在 `cancel_order` 服务端工具内硬编码四道状态校验与异常兜底（硬约束），防止提示词诱导或模型幻觉导致的越权改库。
- **全链路异步化与 SSE 流式输出**：使用 `aiosqlite` 替代同步 SQLite 操作，避免阻塞 FastAPI 事件循环；同时提供同步接口 `/chat` 与基于 `StreamingResponse`（`text/event-stream`）的流式接口 `/chat/stream`。
- **Redis 多轮会话持久化与降级**：采用官方异步驱动 `redis.asyncio` 剥离进程内存状态，通过 `ModelMessagesTypeAdapter` 完成 Agent 消息对象的 JSON 双向序列化；使用命名空间 Key（`chat:session_id:{session_id}`）并配置 **30 分钟滑动 TTL（`1800` 秒）** 过期机制，解决服务重启“失忆”与僵尸会话内存堆积问题；Redis 连接或读写异常时自动降级为无状态/单轮模式，不阻塞主流程。
- **Docker 多容器编排与生命周期管理**：`order-agent` 与 `order-mcp` 复用同一份 `Dockerfile` 构建镜像，通过 `docker-compose.yml` 中的 `command` 切换启动入口，配合 `redis:7-alpine` 组成三容器网络（隐藏 Redis 宿主机端口）；`order-mcp` 通过 `lifespan` 启动时幂等建表并写入模拟数据，`order-agent` 通过 `lifespan` 检查 Redis 连通性并在退出时优雅关闭连接。

## 系统架构

```text
Client (curl / Swagger / Web)
        │
        ▼  POST /chat 或 POST /chat/stream (SSE, :8000)
┌───────────────────────────────────────┐
│     order-agent (FastAPI Container)   │
│  ┌──────────────┐  ┌───────────────┐  │
│  │   lifespan   │  │  PydanticAI   │  │
│  │ Redis 连接/关 │  │  qwen-plus    │  │
│  └──────┬───────┘  │  MCPToolset   │  │
│         │          └───────┬───────┘  │
└─────────┼──────────────────┼──────────┘
          │                  │
          │ Docker 内网       │ Streamable HTTP (POST /mcp, :8001)
          ▼                  ▼
┌──────────────────┐  ┌─────────────────────────────────┐
│ Redis (7-alpine) │  │    order-mcp (OrderPilot-MCP)   │
│  会话历史缓存     │  │  - lifespan: 自动幂等建表        │
│  滑动 TTL=1800s  │  │  - query_order                  │
│  (无宿主机端口)   │  │  - list_order_by_status         │
└──────────────────┘  │  - cancel_order (四道硬校验)     │
                      └────────────────┬────────────────┘
                                       │ Volume 挂载
                                       ▼
                             ./data/orders.db (SQLite)
```

## MCP 工具清单（`mcp_server.py`）

- **`query_order(order_id)`**：按订单号（自动去空格转大写）查询单条订单详情（商品名、金额、状态、下单时间）。
- **`list_order_by_status(status)`**：按订单状态筛选（合法状态：`pending` / `paid` / `shipped` / `delivered` / `cancelled`），代码内另置中英文状态映射与合法性兜底校验。
- **`cancel_order(order_id)`**：执行 4 道服务端安检门：
  1. 查库确认订单存在，不存在直接拒绝；
  2. 已是 `cancelled` 状态时拦截，避免重复修改；
  3. `shipped`（已发货）或 `delivered`（已签收）状态硬拦截，提示联系人工客服退款；
  4. 仅允许 `pending` 或 `paid` 订单更新为 `cancelled`，并在成功返回中明确携带订单号与商品名。

## 技术栈

| 模块 | 技术选型 / 版本 |
| :--- | :--- |
| 运行环境 | Python 3.11（`python:3.11-slim`） |
| Web 框架 | FastAPI `0.166.0` + Uvicorn `0.56.0` |
| Agent 框架 | PydanticAI `2.78.0`（对接通义千问 `qwen-plus`） |
| 工具协议 | MCP Python SDK `2.3.0`（Streamable HTTP） |
| 业务数据库 | SQLite + `aiosqlite 0.22.1`（异步驱动） |
| 会话存储 | Redis `7-alpine` + `redis.asyncio` |
| 部署编排 | Docker + Docker Compose |

## 目录结构

```text
order-agent/
├── agent.py             # PydanticAI Agent 初始化与 MCPToolset 客户端接入
├── mcp_server.py        # 独立 MCP Server（OrderPilot-MCP），托管 3 个工具与建表生命周期
├── db.py                # aiosqlite 异步建表（幂等、10 条测试订单）与 CRUD 封装
├── main.py              # FastAPI 路由（/chat、/chat/stream）、Redis 会话读写与降级
├── Dockerfile           # 镜像构建文件（order-agent 与 order-mcp 复用同一镜像）
├── docker-compose.yml   # 三容器编排（order-agent / order-mcp / redis）
├── requirements.txt     # Python 依赖清单
├── .gitignore           # 忽略 .env、.venv、/data、*.db 等本地与敏感文件
└── README.md
```

## 环境变量

在项目根目录创建 `.env` 文件（已被 `.gitignore` 忽略，请勿提交）：

```env
OPENAI_BASE_URL=你的 OpenAI 兼容接口地址（如阿里云百炼 DashScope 兼容端点）
QWEN_API_KEY=your_api_key_here
```

其余服务地址由 `docker-compose.yml` 按容器注入，本地直接运行时使用代码内默认值：

| 变量名 | 容器内值 | 本地默认值 | 作用 |
| :--- | :--- | :--- | :--- |
| `REDIS_URL` | `redis://redis:6379/0` | `redis://localhost:6379/0` | Redis 连接地址（仅 `order-agent` 使用） |
| `MCP_SERVER_URL` | `http://order-mcp:8001/mcp` | `http://127.0.0.1:8001/mcp` | MCP Server 地址（仅 `order-agent` 使用） |
| `DB_PATH` | `/app/data/orders.db` | `orders.db` | SQLite 文件路径（仅 `order-mcp` 使用） |

## 快速启动

### 方式一：Docker Compose 一键部署（推荐）

1. **克隆仓库并准备 `.env`**

   ```bash
   git clone [https://github.com/chockend/order-agent.git](https://github.com/chockend/order-agent.git)
   cd order-agent
   ```

   按上一节说明创建 `.env` 并填入 `OPENAI_BASE_URL` 与 `QWEN_API_KEY`。

2. **构建并启动三容器**

   ```bash
   docker compose up --build -d
   ```

   启动后 `order-mcp` 会自动幂等建表并写入 10 条测试订单（如 `ORD-1001` 已发货、`ORD-1004` 待付款、`ORD-1006` 已付款），监听 `8001` 端口；`order-agent` 校验 Redis 连通性并监听 `http://127.0.0.1:8000`。

   > **提示**：默认将 `8001` 映射至宿主机方便本地联调；生产环境可移除 `docker-compose.yml` 中 `order-mcp` 的 `ports` 配置，仅保留容器内网访问。

3. **查看运行状态与日志**

   ```bash
   docker compose ps
   docker compose logs --tail 30 order-mcp order-agent
   ```

4. **停止服务**（宿主机 `./data/orders.db` 持久化保留）

   ```bash
   docker compose stop
   ```

### 方式二：本地开发启动

确保本地已安装 Python 3.11+、依赖已安装（`pip install -r requirements.txt`）并启动本地 Redis（默认 `redis://localhost:6379/0`），开两个终端分别运行：

```bash
# 终端 1：启动 MCP Server（8001 端口）
python mcp_server.py

# 终端 2：启动 FastAPI 服务（8000 端口）
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## 接口调用与持久化验证

启动后可直接访问 `http://127.0.0.1:8000/docs` 使用 Swagger UI 在线调试，或通过终端测试（Windows PowerShell 5.1 若出现中文参数乱码，或本机开启了代理拦截本地请求，建议改用 Swagger 或 Python `httpx` 且设置 `trust_env=False`）：

### 1. 流式对话（`POST /chat/stream`）

```bash
curl -N -X POST [http://127.0.0.1:8000/chat/stream](http://127.0.0.1:8000/chat/stream) \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo1", "message": "帮我查一下 ORD-1001"}'
```

SSE 返回示例：

```text
data: {"content": "订单 ORD-1001 的信息如下..."}
data: [DONE]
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

# 仅重启 API 容器清空进程内存
docker compose restart order-agent

# 30 分钟内追问同一 session_id，Agent 仍能承接上下文
curl -N -X POST [http://127.0.0.1:8000/chat/stream](http://127.0.0.1:8000/chat/stream) \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo1", "message": "刚才查的那笔订单多少钱？"}'
```

### 4. 验证写操作落盘与 MCP 工具日志

可向 `/chat` 发送取消待付款订单 `ORD-1004` 的请求后，查看工具层是否触发 `cancel_order`：

```bash
docker compose logs --tail 20 order-mcp
```

## 后续计划

- 接入 RAG 售后规则知识库，支持退换货政策与常见售后问答检索
- 补充 MCP 服务鉴权、结构化请求日志追踪与自动化测试用例