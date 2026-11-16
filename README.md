# ecom_my — 电商数据问答（NL2SQL + 语义检索）

基于 FastAPI + Vue3 的电商数据问答 demo：用户用自然语言提问，后端先做**规则路由**，再选择一条链路：

- **SQL 查询**：大模型生成 `SELECT` → `sqlglot` 结构校验 → 只读库执行（默认 20 行、硬上限 200 行、5 秒超时）
- **语义检索**：embedding + 本地 JSON 向量索引（暴力余弦相似度 Top5）→ 回查商品/评价原文

结果通过 SSE 流式返回，前端用统一的表格组件展示。

## 功能

- 登录/注册、JWT 鉴权、用户管理、头像/文件上传（脚手架能力）
- 商品 / 订单 / 评价分页查询
- 对话式 NL2SQL：只读、表白名单、函数白名单、防写
- 语义检索商品与评价：JSON 索引 + 余弦相似度
- SSE 过程区：`status` / `token` / `done` / `error`

## 技术栈

| 层 | 技术 |
| --- | --- |
| 后端 | FastAPI 0.115 · SQLAlchemy 2.0 · MySQL 8 · JWT（PyJWT） · bcrypt · pydantic-settings |
| 大模型 | OpenAI 兼容 SDK（DeepSeek / Qwen / 硅基流动等），非流式生成 SQL |
| 向量 | OpenAI 兼容 embeddings（默认百炼 qwen3.7-text-embedding-flash） |
| SQL 安全 | sqlglot 30：单条 SELECT、表白名单、函数白名单、行数/超时限制 |
| 前端 | Vue 3.5 · Element Plus · Axios · Vue Router 5 · marked + DOMPurify · Vite 8 |
| 协议 | HTTP + SSE |

## 架构

```text
浏览器 (Vue3)
  └─ POST /api/chat/stream  (Bearer JWT, SSE)
       └─ chat_service.stream_chat
            ├─ query_router_service.decide_query_route   # 规则路由
            │    ├─ SQL 路由
            │    │    ├─ llm_service.complete_text       # 生成 SELECT
            │    │    ├─ nl2sql_service.validate_sql     # sqlglot 校验
            │    │    └─ QuerySessionLocal (只读库)      # 执行 + 截断
            │    └─ 语义路由
            │         ├─ embedding_service.embed_texts   # 问题向量化
            │         ├─ semantic_service.search_ids     # JSON 索引 + 余弦 Top5
            │         └─ QuerySessionLocal               # 按 ID 回查原文
            └─ SSE: status / token / done
```

## 目录

```text
ecom_my/
├── backend/
│   ├── app/
│   │   ├── api/          # auth / user / files / ecommerce / chat
│   │   ├── services/     # chat / nl2sql / query_router / semantic / embedding / llm
│   │   ├── models/       # user / product / order / review
│   │   ├── schemas/      # Pydantic 请求/响应
│   │   ├── common/       # 统一返回、异常处理
│   │   └── database.py   # 业务库 + 只读查询库
│   ├── data/
│   │   └── semantic_index.json   # 本地向量索引（66 条示例）
│   ├── uploads/          # 头像与评价示例图
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/              # Vue3：登录、聊天、商品/订单/评价列表
├── sql/backend.sql       # 用户表 + 演示账号
└── README.md
```

## 快速开始

前置：Python 3.12+、Node.js 22+、MySQL 8.0+。

### 1. 数据库

```sql
CREATE DATABASE backend DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

```powershell
mysql -u root -p backend < sql/backend.sql
```

`sql/backend.sql` 只含**用户表**和演示账号；商品/订单/评价三张表由后端启动时的 `Base.metadata.create_all` 创建。

### 2. 后端

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

复制 `.env.example` 为 `.env`，至少填写：

- `DATABASE_URL`：业务库
- `QUERY_DATABASE_URL`：只读查询库（本地演示可与 `DATABASE_URL` 相同；生产建议单独只读账号）
- `JWT_SECRET_KEY`
- `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`
- `EMBEDDING_BASE_URL` / `EMBEDDING_API_KEY` / `EMBEDDING_MODEL`

启动一次后端（会自动建商品/订单/评价表）：

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 3. 导入最小演示数据

业务表初始为空。先在后端已启动过一次、表已创建的前提下执行：

```sql
INSERT INTO products
  (name, category, description, price, stock, shelf_status, review_status, create_time, update_time)
VALUES
  ('洗衣液 2L', '日化', '深层清洁，低泡易漂洗，适合机洗与手洗。', 29.90, 100, 'on_sale', 'normal', NOW(), NOW()),
  ('无线蓝牙耳机', '数码', '主动降噪，续航 30 小时，支持蓝牙 5.3。', 199.00, 50, 'on_sale', 'normal', NOW(), NOW()),
  ('轻便跑鞋', '运动', '缓震中底，透气网面，适合日常慢跑。', 259.00, 30, 'on_sale', 'normal', NOW(), NOW());

INSERT INTO orders
  (order_no, product_id, buyer_name, quantity, amount, status, create_time, update_time)
VALUES
  ('EO20261116001', 1, 'aaa', 1, 29.90, 'completed', NOW(), NOW()),
  ('EO20261116002', 2, 'bbb', 2, 398.00, 'shipped', NOW(), NOW()),
  ('EO20261116003', 3, 'aaa', 1, 259.00, 'completed', NOW(), NOW());

INSERT INTO reviews
  (product_id, order_id, rating, content, img, create_time, update_time)
VALUES
  (3, 3, 2, '鞋底开胶，穿了两次就出现问题。', NULL, NOW(), NOW()),
  (1, 1, 5, '去污效果不错，味道也不刺鼻。', NULL, NOW(), NOW()),
  (2, 2, 3, '降噪一般，续航还可以。', NULL, NOW(), NOW());
```

> 若库中已有数据，请按实际商品 ID 调整订单/评价的 `product_id`。

### 4. 重建语义索引

语义检索读的是 `backend/data/semantic_index.json`，它与数据库内容和 embedding 模型绑定：

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -c "from app.services.semantic_service import rebuild_index; print('indexed', rebuild_index())"
```

**换 embedding 模型或 base_url 后必须重建**，否则 `semantic_service` 会拒绝旧索引。

### 5. 前端

```powershell
cd frontend
npm install
npm run dev
```

打开 <http://127.0.0.1:5173>。前端默认把 `/api`、`/uploads` 代理到 `127.0.0.1:8000`。

### 6. 演示账号

`sql/backend.sql` 内置：

| 用户名 | 密码 | 角色 |
| --- | --- | --- |
| `admin` | `admin` | 管理员 |
| `aaa` | `123` | 普通用户 |
| `bbb` | `123` | 普通用户 |

若登录失败，直接用注册页新建账号即可。

## 配置项

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | 是 | 业务库（用户、商品、订单、评价） |
| `QUERY_DATABASE_URL` | 是 | 只读查询库；对话里的 SQL 与语义回查都走它 |
| `JWT_SECRET_KEY` | 是 | JWT 签名密钥 |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | 是 | 生成 SQL 的模型 |
| `LLM_TIMEOUT_SECONDS` | 否 | 模型请求超时，默认 60 |
| `EMBEDDING_BASE_URL` / `EMBEDDING_API_KEY` / `EMBEDDING_MODEL` | 是 | 向量模型 |
| `EMBEDDING_TIMEOUT_SECONDS` | 否 | 向量请求超时，默认 15 |

## 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/chat/stream` | SSE 对话（需 Bearer Token） |
| GET | `/api/ecommerce/products` | 商品分页（page / page_size / keywords） |
| GET | `/api/ecommerce/orders` | 订单分页 |
| GET | `/api/ecommerce/reviews` | 评价分页 |
| — | `/api/auth/*`、`/api/user/*`、`/api/files/*` | 登录注册、用户信息、文件上传（脚手架） |

SSE 事件：

```text
event:status
data:{"message":"路由选择：【SQL查询】，原因：检测到统计条件"}

event:token
data:{"content":"查询完成，共查询到 3 行；统计值请查看表格"}

event:done
data:{"result":{"sql":"SELECT ...","columns":["id","name"],"rows":[...],"truncated":false}}
```

语义检索的 `result.sql` 为空字符串，`rows` 每行多一个 `similarity` 字段。

## 安全设计

- 只允许**单条 SELECT**；DDL/DML、`SELECT INTO`、锁读、CTE、UNION、变量与优化器提示一律拒绝
- 表白名单：`products`、`orders`、`reviews`；禁止跨库与动态表名
- 函数白名单：COUNT / SUM / AVG / MIN / MAX / COALESCE
- 默认 20 行，硬上限 200 行；数据库侧 `MAX_EXECUTION_TIME(5000)`
- SQL 只通过只读查询引擎执行；生产建议单独的只读账号
- 模型输出先清洗代码围栏，再解析、校验、执行；校验失败直接报错，不降级执行

## 示例问题

- `商品 ID=1 的价格和库存` → SQL
- `销售额最高的商品` → SQL
- `低分评价有哪些` → SQL
- `洗衣液的评价` → 语义检索（评价）
- `有没有适合跑步的鞋` → 语义检索（商品）

## 已知限制

- 语义检索使用 JSON 索引 + 暴力余弦，适合几十到几百条数据；数据量大时建议换 Chroma / 向量数据库
- 语义结果只取 Top5，暂未做相关度阈值过滤，弱相关问题也可能返回候选
- 对话是单轮的：没有历史上下文、没有反馈、没有多 Agent 编排
- 仓库内暂无自动化测试
- `semantic_index.json` 是示例数据构建的；导入自己的数据后必须重建
- 前端 `Chat.vue` 仍保留多 Agent 过程解析（`ROLE_RULES`），当前后端不发送 `agent_step`，属于可清理的遗留代码

## 说明

本项目是在 FastAPI + Vue3 业务脚手架基础上的二次开发，AI 问答链路（规则路由、NL2SQL 安全校验、语义检索、SSE）为本人实现/改造。完整的多 Agent / MCP / Chroma / 诊断报告版本不在本仓库。
