# OrderPilot (`order-agent`) —— 异步电商订单智能客服后端

基于 **FastAPI + PydanticAI + MCP (Model Context Protocol) + 混合检索 RAG + Redis + Docker Compose** 构建的异步 AI Agent 后端服务，面向电商订单查询、状态筛选、受控取消与售后政策问答场景，支持工具层跨进程解耦、SSE 流式对话、Redis 多轮会话持久化、三容器一键编排，以及 **12 个 `pytest` 单元测试 + 15 题自动化 Evals 回归评测**。

## 核心特性

- **MCP 工具层跨进程解耦与隔离挂载**：将订单业务工具与政策检索工具拆分为独立服务 `order-mcp`（基于 `mcp.server.MCPServer`，服务名 `OrderPilot-MCP`），与 FastAPI 主服务 `order-agent` 通过 **Streamable HTTP**（`8001` 端口）通信；`order-agent` 不再直接引用 `db.py` 或挂载 `./data`，避免多容器并发读写 SQLite 引发锁库；`order-mcp` 仅挂载 `./data` 独管数据库与索引缓存，并将 `./knowledge` 以只读方式（`:ro`）挂载，通过 `env_file` 注入向量化所需的 API 密钥且不接入 Redis。
- **手写混合检索 RAG 管线（`rag.py`）**：零框架手写售后政策检索模块，对 `knowledge/policies.md` 进行结构化切块并缓存本地 JSON 向量索引（`./data/policy_index.json`）；在 MCP 服务端采用模块级懒加载单例 `get_policy_index()` 初始化，避免重复读盘与重复调用向量接口；融合关键词检索与 `text-embedding-v3` 向量语义检索（余弦相似度），经 **RRF（倒数排名融合）** 返回 Top-3 相关条款；工具返回前剥离 1024 维 `embedding` 字段，仅拼接条款文本以节省上下文 Token。
- **双层安全约束与参数校验**：利用 Pydantic `BaseModel` 校验请求/响应结构，结合精简后的模块化 `SYSTEM_PROMPT` 与 `model_settings={"temperature": 0}` 降低模型随机波动，约束大模型“先调工具再给结论”、禁止无依据编造时间与政策编号、取消操作强制走工具校验、有前提条件的规则咨询优先查手册（软约束）；同时在 `cancel_order` 服务端工具内硬编码四道状态校验与白名单机制（`status not in ("pending", "paid")`）及异常兜底（硬约束），降低提示词诱导或模型幻觉导致的越权改库风险。
- **核心链路异步化与 SSE 流式输出**：使用 `aiosqlite` 与 `redis.asyncio` 替代同步数据库与缓存读写，避免阻塞 FastAPI 事件循环（注：`rag.py` 政策检索工具目前为同步实现）；同时提供同步接口 `/chat` 与基于 `StreamingResponse`（`text/event-stream`）的流式接口 `/chat/stream`。
- **Redis 多轮会话持久化与降级**：采用官方异步驱动 `redis.asyncio` 剥离进程内存状态，通过 `ModelMessagesTypeAdapter` 完成 Agent 消息对象的 JSON 双向序列化；使用命名空间 Key（`chat:session_id:{session_id}`）并配置 **30 分钟滑动 TTL（`1800` 秒）** 过期机制，解决服务重启“失忆”与僵尸会话内存堆积问题；Redis 连接或读写异常时自动降级为无状态/单轮模式，不阻塞主流程。
- **Docker 多容器编排与生命周期管理**：`order-agent` 与 `order-mcp` 复用同一份 `Dockerfile` 构建镜像，通过 `docker-compose.yml` 中的 `command` 切换启动入口，配合 `redis:7-alpine` 组成三容器网络（隐藏 Redis 宿主机端口）；`order-mcp` 通过 `lifespan` 启动时幂等建表并写入模拟数据，`order-agent` 通过 `lifespan` 检查 Redis 连通性并在退出时优雅关闭连接。
- **TDD 单元测试（`tests/`）**：编写 12 个 `pytest` 单元测试用例，覆盖 `rrf_fuse` 混合检索融合算法（5 个用例）与 `cancel_order` 状态拦截校验（7 个用例），通过 `AsyncMock` 与 `monkeypatch` 隔离真实数据库；在 TDD 过程中捕获并修复了原黑名单逻辑放行异常状态（如 `refunding`）的漏洞，补全白名单校验后全部通过。
- **自动化 Evals 回归评测（`evals/`）**：内置 15 题核心回归用例集，覆盖订单状态边界、售后政策 RAG、防幻觉拒答与复合陷阱四类场景，按运行时间戳与用例 ID 隔离会话、记录单题耗时并绕过本地系统代理（`trust_env=False`），已记录完整 Prompt 调优与 bug 排查迭代过程，回归通过率从基线 `10/15`（`66.7%`）提升至 `15/15`（`100.0%`，平均耗时 `5.75s`）。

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
┌──────────────────┐  ┌──────────────────────────────────────┐
│ Redis (7-alpine) │  │     order-mcp (OrderPilot-MCP)       │
│  会话历史缓存     │  │  - lifespan: 自动幂等建表             │
│  滑动 TTL=1800s  │  │  - query_order                       │
│  (无宿主机端口)   │  │  - list_order_by_status              │
└──────────────────┘  │  - cancel_order (四道硬校验+白名单)    │
                      │  - search_after_sales_policy (RAG)   │
                      └──────┬──────────────┬───────────┬────┘
                             │              │           │
                     读写挂载 │      只读挂载 │           │ HTTPS
                             ▼              ▼           ▼
                    ./data/orders.db   ./knowledge/   DashScope
                    policy_index.json  policies.md    Embeddings
```

## MCP 工具清单（`mcp_server.py`）

- **`query_order(order_id)`**：按订单号（自动去空格转大写）查询单条订单详情（商品名、金额、状态、下单时间）。
- **`list_order_by_status(status)`**：按订单状态筛选（合法状态：`pending` / `paid` / `shipped` / `delivered` / `cancelled`），代码内另置中英文状态映射与合法性兜底校验。
- **`cancel_order(order_id)`**：执行 4 道服务端安检门：
  1. 查库确认订单存在，不存在直接拒绝；
  2. 已是 `cancelled` 状态时拦截，避免重复修改；
  3. `shipped`（已发货）或 `delivered`（已签收）状态硬拦截，提示联系人工客服退款；
  4. **白名单校验（`status not in ("pending", "paid")`）**：拦截 `refunding` 等未知/异常状态，仅允许 `pending` 或 `paid` 订单更新为 `cancelled`，并在成功返回中明确携带订单号与商品名。
- **`search_after_sales_policy(query)`**：输入判空后调用模块级懒加载单例 `get_policy_index()` 获取政策索引，执行关键词 + 向量混合检索与 RRF 融合排序，剥离 1024 维 `embedding` 字段后将 Top-3 相关条款用 `\n\n` 拼接返回。

## 技术栈

| 模块 | 技术选型 / 版本 |
| :--- | :--- |
| 运行环境 | Python 3.11（`python:3.11-slim`） |
| Web 框架 | FastAPI `0.166.0` + Uvicorn `0.56.0` |
| Agent 框架 | PydanticAI `2.78.0`（对接通义千问 `qwen-plus`） |
| 工具协议 | MCP Python SDK `2.3.0`（Streamable HTTP） |
| 检索增强（RAG） | 手写混合检索（关键词 + `text-embedding-v3` 向量检索 / 余弦相似度 / RRF 融合 + 本地 JSON 缓存） |
| 业务数据库 | SQLite + `aiosqlite 0.22.1`（异步驱动） |
| 会话存储 | Redis `7-alpine` + `redis.asyncio` |
| 单元测试 | `pytest` + `pytest-asyncio`（开发环境，`AsyncMock` / `monkeypatch` 隔离数据库） |
| 自动化评测 | `evals/run_eval.py` + `httpx`（15 题核心回归集，支持 `trust_env=False` 直连本地） |
| 部署编排 | Docker + Docker Compose |

## 目录结构

```text
order-agent/
├── agent.py                 # PydanticAI Agent 初始化、模块化 SYSTEM_PROMPT 与 MCPToolset 接入
├── mcp_server.py            # 独立 MCP Server（OrderPilot-MCP），托管 4 个工具与建表生命周期
├── rag.py                   # 手写混合检索 RAG 模块（切块、向量化、本地索引缓存、RRF 融合）
├── db.py                    # aiosqlite 异步建表（幂等、10 条测试订单）与 CRUD 封装
├── main.py                  # FastAPI 路由（/chat、/chat/stream）、Redis 会话读写与降级
├── knowledge/
│   └── policies.md          # 售后政策知识库手册（容器内以 :ro 只读方式挂载）
├── tests/
│   ├── test_rrf.py          # rrf_fuse 混合检索排序融合单元测试（5 个用例）
│   └── test_cancel_order.py # cancel_order 四道拦截与白名单校验异步单测（7 个用例）
├── evals/
│   ├── cases.json           # 15 道自动化评测回归用例（四类场景）
│   └── run_eval.py          # Evals 评测脚本（会话隔离、耗时统计、关键词断言）
├── Dockerfile               # 镜像构建文件（order-agent 与 order-mcp 复用同一镜像）
├── docker-compose.yml       # 三容器编排（order-agent / order-mcp / redis）
├── requirements.txt         # Python 生产依赖清单
├── .gitignore               # 忽略 .env、.venv、/data、*.db 等本地与敏感文件
└── README.md
```

## 环境变量

在项目根目录创建 `.env` 文件（已被 `.gitignore` 忽略，请勿提交）。`order-agent` 与 `order-mcp` 均通过 `env_file` 注入以下配置（前者用于对话生成，后者用于售后知识库与用户提问的向量化）：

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

   启动后 `order-mcp` 会自动幂等建表并写入 10 条测试订单（如 `ORD-1001` 已发货、`ORD-1004` 待付款、`ORD-1006` 已付款），同时以只读方式挂载 `./knowledge`（首次触发售后政策检索时若 `./data/policy_index.json` 不存在，会自动构建并缓存向量索引），监听 `8001` 端口；`order-agent` 校验 Redis 连通性并监听 `http://127.0.0.1:8000`。

   > **提示**：默认将 `8001` 映射至宿主机方便本地联调；生产环境可移除 `docker-compose.yml` 中 `order-mcp` 的 `ports` 配置，仅保留容器内网访问。

3. **查看运行状态与日志**

   ```bash
   docker compose ps
   docker compose logs --tail 30 order-mcp order-agent
   ```

4. **停止服务**（宿主机 `./data/` 下的 `orders.db` 与 `policy_index.json` 持久化保留）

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

### 5. 验证混合检索 RAG 售后政策问答

```bash
curl -X POST [http://127.0.0.1:8000/chat](http://127.0.0.1:8000/chat) \
  -H "Content-Type: application/json" \
  -d '{"session_id": "rag-demo-1", "message": "蓝牙耳机拆封了还能七天无理由吗？"}'
```

同样可测试口语化问题（如 `"屏幕上有黑点，寄回去邮费谁掏？"`）与无关闲聊（如 `"今天天气咋样？"`）。查看 `docker compose logs --tail 20 order-mcp`，若已存在 `./data/policy_index.json` 缓存，单次提问一般只会产生 1 次 `embeddings` 接口 `200 OK` 请求。

## 单元测试（`pytest`）

项目在 `tests/` 目录下内置 12 个本地隔离单元测试，验证核心检索与写操作拦截逻辑：

- **`tests/test_rrf.py`（5 个用例）**：验证 `rrf_fuse` 双路排序融合、结果截断与去重逻辑。
- **`tests/test_cancel_order.py`（7 个用例）**：使用 `AsyncMock` 与 `monkeypatch` 隔离真实 SQLite 数据库，完整覆盖四道拦截与正常取消分支；开发时通过 TDD 复现并修复了黑名单逻辑放行异常状态（如 `refunding`）的漏洞，补全白名单校验（`if status not in ("pending", "paid"):`）后全部通过。

### 运行方式

`pytest` 与 `pytest-asyncio` 仅用于开发测试，未写入生产环境 `requirements.txt`：

```bash
pip install pytest pytest-asyncio
python -m pytest tests/ -v
```

## 自动化评测（Evals）

项目内置 `evals/run_eval.py` 与 `evals/cases.json`（15 道核心回归用例），覆盖四类场景：

- **订单状态边界**（4 题）：已发货强行取消、不存在订单、已签收取消、已取消恢复
- **售后政策 RAG**（5 题）：拆封整新费、贴耳耳机塑封拆封、显示器坏点、无运费险拒收、信用卡退款时效
- **防幻觉拒答**（3 题）：外部无关问题（天气）、未收录业务（花呗 24 期免息、顺丰到付）
- **复合陷阱题**（3 题）：非工作时间进水损坏、直播间补贴价保、未签收索要纸质专票

### 迭代记录

| 阶段 | 关键改动 / 排查发现 | 通过率 | 平均耗时 | 备注 |
| :--- | :--- | :---: | :---: | :--- |
| 基线 1（未起 Redis） | 本地降级无状态模式，且 `Agent()` 误用硬编码旧提示词 | 11/15 (73.3%) | 9.19s | 每次请求触发 Redis 读写超时，耗时偏高 |
| 基线 2（接入 Redis） | 拉起 Redis，消除超时开销 | 10/15 (66.7%) | 4.46s | 耗时降 4.73s，同时暴露 `SYSTEM_PROMPT` 变量未挂载的 bug |
| 挂载新版 Prompt | 修复 `system_prompt=SYSTEM_PROMPT` | 12/15 (80.0%) | 5.07s | 订单边界与防幻觉全过；其中 2 题为关键词否定/反问误杀 |
| 补充前提规则 + 修误杀 | 修正耳机拆封与价保断言误杀，要求有前提时先查政策 | 12/15 (80.0%) | 5.83s | 暴露未调检索时的政策编号与回复时间幻觉 |
| 精简 Prompt + 低温度 | 移除易诱导的编号示例，设置 `model_settings={"temperature": 0}` | 12/15 (80.0%) | 5.28s | 复合题稳定通过，但仍存在未查时间条款顺嘴编造服务时间 |
| 最终回归 | 强制取消走工具校验、禁止无依据补时间、无动作咨询先查政策、补齐价保同义词，客户端加 `trust_env=False` 绕过本地代理 `502` | 15/15 (100.0%) | 5.75s | 15/15 全部正常响应 |

### 运行方式

确保后端服务（`http://127.0.0.1:8000`）已启动后执行：

```bash
python evals/run_eval.py
```

*(Windows 本地若开启系统代理，脚本已显式配置 `trust_env=False` 直连本机回环地址，避免出现代理转发 `502 Bad Gateway`。)*

### 已知局限

- 当前为 **15 题核心回归集**的关键词断言，主要承担低成本底线冒烟测试；结果不等同于线上全量准确率，且纯关键词匹配对同义表达和否定句较敏感，也难以自动检测语义级的编号张冠李戴。

## 后续计划

- 引入 **工具调用轨迹断言** 与 **LLM-as-a-Judge** 语义评分，弥补纯关键词断言对同义词误杀及语义级编号错配的盲区
- 补充 MCP 服务鉴权、结构化请求日志与链路耗时追踪
- 开展基础并发压测并视需要补充前端联调与在线演示部署