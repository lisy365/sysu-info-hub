# sysu-info-hub

中山大学校园信息聚合平台。云端与校园网采集代理彻底解耦：

- `cloud/`：FastAPI + SQLAlchemy 2.0 async + Pydantic v2 + Alembic，提供条目接收、增量同步和只读查询 API。
- `agent/`：预留给运行在校园网 Windows 主机上的采集代理（当前仅有边界说明，尚未实现采集）。

## 目录

```text
.
├── AGENTS.md                 # 全局开发纪律
├── cloud/
│   ├── alembic/              # 数据库迁移
│   ├── src/app/
│   │   ├── auth/             # Agent API Key + 未来前端 JWT
│   │   ├── ingest/           # 带幂等去重的上报入口
│   │   ├── sync/             # 基于时间戳的拉取式同步
│   │   ├── articles/         # 条目查询与状态标记
│   │   ├── core/             # 配置、时间、通用 schema
│   │   ├── db/               # async engine/session、UTC 类型
│   │   └── main.py
│   ├── tests/
│   ├── deploy/               # 生产部署（systemd + venv + Nginx）
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── Dockerfile
├── agent/                    # 采集代理边界（预留）
├── requirements/
│   ├── base.txt
│   └── dev.txt
├── docker-compose.yml        # FastAPI + PostgreSQL
└── .env.example
```

每个领域都包含 `router.py`、`schemas.py`、`models.py`、`service.py`。`router.py` 只处理 HTTP 协议和依赖注入，业务逻辑在 `service.py`。

## 快速开始（SQLite，本地）

要求 Python 3.12+。

```powershell
# 项目根目录
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements\dev.txt

cd cloud
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\uvicorn.exe app.main:app --reload --app-dir src
```

- API 文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/health>
- 默认使用根目录 `.env` 中的 `DATABASE_URL=sqlite+aiosqlite:///./sysu_info_hub.db`。在 `cloud/` 下启动时，数据库文件生成在 `cloud/`（已被 `.gitignore` 忽略）。
- **不要覆盖已有 `.env`**；新增配置项时同步更新 `.env.example`。

运行测试：

```powershell
cd cloud
..\.venv\Scripts\python.exe -m pytest
```

## 一键启动 PostgreSQL（Docker）

```powershell
Copy-Item .env.example .env   # 已存在则不要覆盖，按需修改 POSTGRES_PASSWORD 和 JWT_SECRET
docker compose up --build
```

- PostgreSQL 数据存放在 `postgres_data` volume 中。
- `cloud` 容器的 `DATABASE_URL` 由 compose 强制指向 `db` 服务，与本地 SQLite 配置互不影响。
- 容器启动时先执行 `alembic upgrade head`，再启动 Uvicorn。

## 生产部署（systemd + venv）

裸机部署不走 Docker，用 systemd 托管 uvicorn + 本地 PostgreSQL + Nginx 反向代理。完整命令序列（含 Deploy Key / PAT 两种拉代码方式、`.env`、Alembic、验收清单与排错表）见 [cloud/deploy/README.md](cloud/deploy/README.md)，配套示例为 [nginx.conf](cloud/deploy/nginx.conf) 和 [sysu-info-hub.service](cloud/deploy/sysu-info-hub.service)。

> 注意：生产 `.env` 必须放在**仓库根目录**（`/opt/sysu-info-hub/.env`），变量名是 `AGENT_API_KEYS` 和 `JWT_SECRET`，不是 `API_KEY` / `SECRET_KEY`。

## API 概览

| 方法 | 路径 | 鉴权 | 说明 |
| --- | --- | --- | --- |
| GET | `/health` | 无 | 健康检查 |
| POST | `/api/v1/auth/token` | 无 | 前端登录占位接口，当前返回 `501` |
| GET | `/api/v1/auth/me` | Bearer JWT | 返回已验证的 JWT claims，暂不查用户表 |
| POST | `/api/v1/ingest/batch` | `X-API-Key` | 批量上报条目，`(source_id, external_id)` 幂等 |
| GET | `/api/v1/sync/changes` | 无 | 拉取 `since` 之后新增或变化的条目 |
| GET | `/api/v1/articles` | 无 | 分页查询，可按 `source_id` / `status` 过滤 |
| GET | `/api/v1/articles/{id}` | 无 | 查询单个条目 |
| PATCH | `/api/v1/articles/{id}/status` | 无（待接入 JWT） | 标记 `unread` / `read` / `archived` |

### 采集代理上报

```bash
curl -X POST http://127.0.0.1:8000/api/v1/ingest/batch \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-agent-key-change-me" \
  -d '{
    "entries": [
      {
        "source_id": "campus-notice",
        "external_id": "notice-2026-001",
        "title": "关于期末考试安排的通知",
        "url": "https://example.sysu.edu.cn/notice/2026-001",
        "summary": "考试周安排已发布。",
        "category": "notice",
        "published_at": "2026-12-01T08:00:00+08:00"
      }
    ]
  }'
```

响应示例：

```json
{"inserted": 1, "skipped": 0}
```

- 幂等键是 `(source_id, external_id)`，由数据库唯一约束保证。重复上报返回 `inserted: 0, skipped: 1`。
- 重复条目**不会被更新**：重试上报不得覆盖已有行，否则会把已经标记的状态和 `updated_at` 游标重置。
- 同一批次内的重复键也会被合并，`inserted + skipped` 恒等于本批 `entries` 条数。
- 并发重试安全：插入走唯一约束 + `ON CONFLICT DO NOTHING`，不存在"先查询再写入"的竞态。
- 新条目插入时 `created_at` 与 `updated_at` 都取当前时间（同一批次共用同一时刻）。
- 全局 API Key 由逗号分隔的 `AGENT_API_KEYS` 配置；生产环境务必替换 `.env.example` 中的开发值。

### 增量同步

```bash
curl "http://127.0.0.1:8000/api/v1/sync/changes?since=2026-12-01T00:00:00Z&client_id=windows-agent-1"
```

- `since` **可选**：省略时返回全部文章与该客户端的全部状态；`client_id` 必填。
- `since` 必须是带时区的 ISO 8601，不带时区返回 `422`。
- 响应包含两组增量：
  - `articles`：`updated_at > since` 的文章（`ArticleRead` 列表）。
  - `article_states`：当前 `client_id` 名下 `updated_at > since` 的已读/收藏记录，字段为 `article_id`、`is_read`、`is_starred`、`updated_at`。
- 比较用 **`updated_at`** 而不是 `created_at`，这样"标记已读/收藏"这类不修改 `articles` 行的变更也能同步出去。
- 边界是**严格大于**：`updated_at` 恰好等于 `since` 的行不会返回。因此把上一次响应的 `server_time` 直接当作下次 `since` 不会重复收到同一批数据。
- `server_time` 是查询前捕获的服务器时间，客户端应把它作为下次轮询的 `since`。
- 状态按 `client_id` 隔离：只返回调用方自己的标记，不会泄露其他客户端的已读/收藏。
- 并发写入可能导致少量重复，客户端应按条目 `id` 做 upsert；当前没有删除同步和分页。数据量上来后应引入 change-log 表与单调递增序号。

`sync/changes` 响应形状：

```json
{
  "client_id": "windows-agent-1",
  "since": "2026-12-01T00:00:00Z",
  "server_time": "2026-12-06T14:30:00Z",
  "articles": [ /* ArticleRead */ ],
  "article_states": [
    {"article_id": 42, "is_read": true, "is_starred": false, "updated_at": "2026-12-06T14:29:00Z"}
  ]
}
```

> `article_states` 目前只由 `sync/changes` 读取，还没有写入端点（已读/收藏的设置接口尚未实现）。需要产品决策后再补。

## 数据库迁移

```powershell
cd cloud
..\.venv\Scripts\alembic.exe revision --autogenerate -m "describe change"
..\.venv\Scripts\alembic.exe upgrade head
```

- schema 的唯一变更入口是 Alembic migration，禁止手写 SQL 改表。
- 修改 ORM 模型后，务必检查自动生成的 migration，再应用。
- 当前迁移链：`0001_initial_schema.py`（articles）→ `0002_article_states.py`（article_states）。

## 配置

所有配置项见根目录 `.env.example`。关键项：

| 变量 | 默认值 / 说明 |
| --- | --- |
| `DATABASE_URL` | 本地默认 `sqlite+aiosqlite:///./sysu_info_hub.db`；生产或用 compose 时为 `postgresql+asyncpg://...` |
| `AGENT_API_KEYS` | 逗号分隔的 Agent API Key |
| `JWT_SECRET` | JWT 签名密钥；部署前必须替换 |
| `JWT_ALGORITHM` | 默认 `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 默认 1440 分钟 |
| `CORS_ORIGINS` | 逗号分隔的前端来源 |

## 当前边界与下一步

- `auth/token` 尚未接入用户表和密码校验，只保留了 Pydantic schema、响应模型与 JWT 工具；`auth/me` 可验证手工签发的 token。
- `PATCH /articles/{id}/status` 目前未鉴权，接入用户登录后必须改为 JWT 保护；该端点的 `status` 是全局标记，与按客户端隔离的 `article_states` 尚未打通。
- `article_states` 只有读取路径（`sync/changes`），没有写入端点；设置已读/收藏的接口待产品决策后再补。
- `agent/` 已提供可运行的采集代理骨架（`run.py` + `sync_client.py` + 两个 collector），但数据源仍是 `agent/fixtures/` 下的静态快照，真实抓取、登录态维护和 Windows 计划任务注册尚未实现；详见 [agent/README.md](agent/README.md)。
- 前端尚未开始；CORS 已为本地 Vite 开发服务器预留。
- 生产部署前应补充结构化日志、请求限流、密钥轮换和 change-log 同步机制。

## 开发纪律

见 [AGENTS.md](AGENTS.md)。提交前必须运行测试并检查 `git diff --stat`；不得提交 `.env`、数据库文件或虚拟环境。
