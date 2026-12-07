# sysu-info-hub

中山大学校园信息聚合平台：**云端 API + 安卓客户端 + 校园网采集代理**，三者在一个仓库里演进。

- `cloud/`：FastAPI + SQLAlchemy 2.0 async + Pydantic v2 + Alembic，提供条目接收、设备令牌、增量同步与只读查询 API。
- `android/`：**逸仙课表**（Kotlin / Android，MIT，基于 [HITA_X](https://github.com/StupidTrees/HITA_X) 适配 SYSU）。课表、成绩、考试、提醒等原有功能全部离线可用；新增的「校园信息」从云端拉取聚合通知。
- `agent/`：运行在校园网 Windows 主机上的采集代理，把通知/公众号文章上报到 cloud。

## 目录

```text
.
├── AGENTS.md                 # 全局开发纪律（按 cloud / android / agent 分节）
├── LICENSE / NOTICE.md       # MIT 与上游署名（HITA_X / StupidTrees）
├── android/                  # 逸仙课表（独立 Gradle 工程，见 android/README.md）
│   ├── app/ component/ style/ sync/ user/ theta/
│   ├── keystore/             # 开源演示签名（勿用于上架）
│   └── HANDOVER.md           # 安卓端的构建/发版/坑位手册
├── cloud/
│   ├── alembic/              # 数据库迁移（0001 → 0002 → 0003）
│   ├── src/app/
│   │   ├── auth/             # Agent API Key + 设备令牌（devices）
│   │   ├── ingest/           # 带幂等去重的上报入口
│   │   ├── sync/             # 基于时间戳的拉取式同步
│   │   ├── articles/         # 条目查询、分类聚合、按设备已读/收藏
│   │   ├── core/             # 配置、时间、通用 schema
│   │   ├── db/               # async engine/session、UTC 类型
│   │   └── main.py
│   ├── tests/                # pytest（43 个用例）
│   └── deploy/               # 生产部署（systemd + venv + Nginx）
├── agent/                    # 采集代理（可运行的骨架 + fixtures）
├── scripts/                  # 认证冒烟、构建辅助等运维脚本
├── requirements/             # Python 依赖
├── docker-compose.yml        # FastAPI + PostgreSQL
└── .env.example
```

每个云端领域都包含 `router.py`、`schemas.py`、`models.py`、`service.py`。`router.py` 只处理 HTTP 协议和依赖注入，业务逻辑在 `service.py`。

## 快速开始（云端，SQLite）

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

运行测试与端到端冒烟：

```powershell
cd cloud
..\.venv\Scripts\python.exe -m pytest

# 终端 A：启动一个本地服务（冒烟脚本默认打 8123）
..\.venv\Scripts\uvicorn.exe app.main:app --port 8123 --app-dir src

# 终端 B：跑 HTTP 级冒烟（注册设备→列表→已读/收藏→sources→sync→负路径）
..\.venv\Scripts\python.exe ..\scripts\e2e_smoke.py
```

冒烟脚本支持 `HUB_BASE_URL` 与 `HUB_API_KEY` 环境变量，每次运行使用新的 `device_id`，
因此可以在已有数据的库上重复执行；默认写入 `e2e-*` 开头的测试条目，**不要指向生产环境写入**。

## 安卓客户端（android/）

要求 JDK 17、Android SDK Platform 35 + Build-Tools 35.0.0、Gradle 8.7（或用工程自带 wrapper）。

```powershell
cd android
# 指定 SDK 路径（只需一次；local.properties 不入库）
"set sdk.dir=C:\\path\\to\\Android\\Sdk" > local.properties
.\gradlew.bat :app:assembleDebug
# 产物：app/build/outputs/apk/debug/app-debug.apk
```

- 安装包不再提交进 git，构建产物走 GitHub Release，见 [android/release/README.md](android/release/README.md)。
- 应用内新增 **小工具 → 校园信息**：列表 + 分类筛选 + 下拉刷新 + 滑到底加载更多 + 详情页（打开原文 / 收藏 / 自动已读）。
- 服务器地址默认取 `BuildConfig.HUB_BASE_URL`（`app/build.gradle`，release 可用 `-PhubBaseUrl=https://...` 覆盖），也可在「校园信息 → 右上角菜单 → 服务器地址」里随时改；改地址会清空设备令牌。
- 设备身份是**匿名设备令牌**：首次打开自动生成 `device_id` 并调用 `POST /api/v1/auth/device` 换取一年期 JWT，不需要账号密码。
- 课表/成绩/考试/提醒等原有功能仍只存在本机 Room，不会上传云端。

安卓端的构建、测试、发版和已知坑见 [android/HANDOVER.md](android/HANDOVER.md)。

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

> 当前 Nginx 只监听 80（HTTPS 段在配置文件里被注释）。安卓客户端默认地址是 HTTP，正式对外前应配好域名与证书，再把默认地址改成 `https://`。

部署后可以用只读校验脚本确认新接口真的生效（不写入任何内容，可安全对生产执行）：

```powershell
$env:HUB_BASE_URL = "http://8.138.242.92"
.\.venv\Scripts\python.exe scripts\verify_deploy.py
```

它依次检查 `/health`、`/api/v1/articles/sources`、匿名列表、设备注册、按设备已读状态与 `sync`；
在还没部署新版本的服务器上会明确报出 `sources endpoint FAIL (422)` 与 `device registration FAIL (404)`。

## API 概览

| 方法 | 路径 | 鉴权 | 说明 |
| --- | --- | --- | --- |
| GET | `/health` | 无 | 健康检查 |
| POST | `/api/v1/auth/device` | 无 | 设备注册，返回一年期 bearer token |
| GET | `/api/v1/auth/me` | Bearer JWT | 返回已验证的 JWT claims |
| POST | `/api/v1/auth/token` | 无 | 账号密码登录占位接口，当前返回 `501` |
| POST | `/api/v1/ingest/batch` | `X-API-Key` | 批量上报条目，`(source_id, external_id)` 幂等 |
| GET | `/api/v1/sync/changes` | 可选 Bearer | 拉取 `since` 之后的文章与本设备状态 |
| GET | `/api/v1/articles` | 可选 Bearer | 分页查询，可按 `source_id` / `category` / `status` 过滤；带令牌时返回 `is_read` / `is_starred` |
| GET | `/api/v1/articles/sources` | 无 | 来源与分类的计数，供客户端筛选菜单 |
| GET | `/api/v1/articles/{id}` | 可选 Bearer | 查询单个条目（带令牌时含本设备状态） |
| PATCH | `/api/v1/articles/{id}/state` | Bearer | 设置本设备的 `is_read` / `is_starred` |
| PATCH | `/api/v1/articles/{id}/status` | 无（待接入 JWT） | 设置共享行的 `unread` / `read` / `archived`（未来 Web/管理端用） |

### 设备令牌

```bash
curl -X POST http://127.0.0.1:8000/api/v1/auth/device \
  -H "Content-Type: application/json" \
  -d '{"device_id":"6f1c2a9e-2c7c-4b9a-a9b1-1f0f2f9d7c11","platform":"android","app_version":"1.0.7"}'
```

```json
{"access_token":"eyJ...","token_type":"bearer","expires_in":31536000,"device_id":"6f1c2a9e-..."}
```

- `device_id` 由客户端生成（建议 UUID），8–128 位、只含 `[A-Za-z0-9._:-]`；重复注册是幂等的。
- 令牌只授予「该设备自己的已读/收藏状态」，不含任何学生身份信息；服务端不保存 NetID、教务 Cookie 或密码。
- 令牌有效期由 `DEVICE_TOKEN_EXPIRE_MINUTES` 控制（默认 365 天），过期后客户端重新注册即可。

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
- 并发重试安全：插入走唯一约束 + `ON CONFLICT DO NOTHING`，不存在"先查询再写入"的竞态。

### 增量同步

```bash
curl "http://127.0.0.1:8000/api/v1/sync/changes?since=2026-12-01T00:00:00Z" \
  -H "Authorization: Bearer <device token>"
```

- `since` 可选：省略时返回全部文章与本设备的全部状态。
- 客户端身份优先取设备令牌；没有令牌时才回落到 `client_id` 查询参数，两者都没有返回 `422`。
- 响应包含两组增量：
  - `articles`：`updated_at > since` 的文章（`ArticleRead` 列表）。
  - `article_states`：当前设备名下 `updated_at > since` 的已读/收藏记录。
- 比较用 **`updated_at`** 而不是 `created_at`，这样"标记已读/收藏"这类不修改 `articles` 行的变更也能同步出去。
- 边界是**严格大于**：把上一次响应的 `server_time` 直接当作下次 `since` 不会重复收到同一批数据。
- 并发写入可能导致少量重复，客户端应按条目 `id` 做 upsert；当前没有删除同步和分页。

`sync/changes` 响应形状：

```json
{
  "client_id": "6f1c2a9e-...",
  "since": "2026-12-01T00:00:00Z",
  "server_time": "2026-12-06T14:30:00Z",
  "articles": [ /* ArticleRead */ ],
  "article_states": [
    {"article_id": 42, "is_read": true, "is_starred": false, "updated_at": "2026-12-06T14:29:00Z"}
  ]
}
```

## 数据库迁移

```powershell
cd cloud
..\.venv\Scripts\alembic.exe revision --autogenerate -m "describe change"
..\.venv\Scripts\alembic.exe upgrade head
```

- schema 的唯一变更入口是 Alembic migration，禁止手写 SQL 改表。
- 修改 ORM 模型后，务必检查自动生成的 migration，再应用。
- 当前迁移链：`0001_initial_schema.py`（articles）→ `0002_article_states.py`（article_states）→ `0003_devices.py`（devices）。

## 配置

所有配置项见根目录 `.env.example`。关键项：

| 变量 | 默认值 / 说明 |
| --- | --- |
| `DATABASE_URL` | 本地默认 `sqlite+aiosqlite:///./sysu_info_hub.db`；生产或用 compose 时为 `postgresql+asyncpg://...` |
| `AGENT_API_KEYS` | 逗号分隔的 Agent API Key |
| `JWT_SECRET` | JWT 签名密钥；部署前必须替换 |
| `JWT_ALGORITHM` | 默认 `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 账号令牌默认 1440 分钟（占位） |
| `DEVICE_TOKEN_EXPIRE_MINUTES` | 设备令牌有效期，默认 525600 分钟（365 天） |
| `CORS_ORIGINS` | 逗号分隔的前端来源 |

## 当前边界与下一步

- **账号体系未实现**：`auth/token` 仍是 `501`。当前只有匿名设备令牌，没有任何学生身份数据。
- **课表不上云**：`android/` 的课表、成绩、考试等仍在本机 Room；如需多端同步，要单独立项（涉及隐私与合规）。
- **Web 端未开始**：`PATCH /articles/{id}/status` 与全局 `status` 字段就是为未来的 Web/管理端预留的；CORS 已为本地 Vite 预留。
- **HTTPS 未启用**：生产 Nginx 只有 80，客户端默认 HTTP。正式分发前必须配证书并改默认地址。
- **限流与审计缺失**：`/auth/device` 与匿名读接口没有速率限制；上线前应加 Nginx `limit_req` 或应用级限流。
- **agent 仍是骨架**：数据源目前是 `agent/fixtures/` 下的静态快照；真实抓取、登录态维护、Windows 计划任务尚未实现，详见 [agent/README.md](agent/README.md)。
- 生产部署前应补充结构化日志、密钥轮换与 change-log 同步机制。

## 开发纪律

见 [AGENTS.md](AGENTS.md)。提交前必须运行测试并检查 `git diff --stat`；不得提交 `.env`、数据库文件、APK 或虚拟环境。
