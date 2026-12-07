# 生产部署：Ubuntu 22.04 + systemd + venv + Nginx

本目录是 **云端服务（`cloud/`）的裸机部署手册**，目标是「一台全新的 Ubuntu 22.04 服务器 → 可从公网访问的 API」。

- 方案：**systemd 托管 uvicorn + 本地 PostgreSQL + Nginx 反向代理**，不使用 Docker。
- 选它的原因：链路短、状态少、出问题能直接 `journalctl` 看到人话。容器化留到后续，需要时再看根目录 `docker-compose.yml`。
- 本文件只讲**怎么做**；接口语义见 [根目录 README](../../README.md)，开发纪律见 [AGENTS.md](../../AGENTS.md)。

配套示例文件：

| 文件 | 目标位置 |
| --- | --- |
| [`sysu-info-hub.service`](sysu-info-hub.service) | `/etc/systemd/system/sysu-info-hub.service` |
| [`nginx.conf`](nginx.conf) | `/etc/nginx/sites-available/sysu-info-hub` |

---

## 0. 先读：四个容易踩的坑

下面四条是本仓库的真实约定，**和你可能凭直觉写的不一样**。踩中任何一条，服务都不会报错，只会静默退化到不安全的开发默认值。

### 0.1 变量名：不是 `API_KEY` / `SECRET_KEY`

`cloud/src/app/core/config.py` 通过 pydantic-settings 读到的是这两个名字：

| 你的描述 | **实际变量名** | 说明 |
| --- | --- | --- |
| agent 上报用的 API Key | **`AGENT_API_KEYS`** | **复数**，逗号分隔可配多个；请求头是 `X-API-Key` |
| JWT 签名密钥 | **`JWT_SECRET`** | 不是 `SECRET_KEY` |

写错名字的后果：`Settings` 的 `extra="ignore"` 会**静默忽略**未知键，然后回落到开发默认值 —— agent key 变成 `dev-agent-key-change-me`，JWT 用 `dev-only-change-me-to-a-long-random-value`。服务照常启动，你会在完全无感的情况下用默认密钥上线。

### 0.2 `.env` 必须放在仓库根目录

配置代码是：

```python
CLOUD_ROOT = Path(__file__).resolve().parents[3]   # cloud/
PROJECT_ROOT = CLOUD_ROOT.parent                    # 仓库根
env_file=PROJECT_ROOT / ".env"
```

所以生产环境的路径是 **`/opt/sysu-info-hub/.env`**，**不是** `/opt/sysu-info-hub/cloud/.env`。

把 `.env` 放到 `cloud/` 下的后果：同样是静默的 —— 数据库退回 `sqlite+aiosqlite:///./sysu_info_hub.db`（会在 `cloud/` 里生成一个 `.db` 文件），alembic 也跟着迁到 SQLite，而你连的 PostgreSQL 里一张表都没有。

### 0.3 依赖清单在仓库根，不在 `cloud/`

```
requirements/base.txt   ← 生产用（本手册安装这个）
requirements/dev.txt    ← 本地开发用，含 pytest 等
```

没有 `cloud/requirements/` 这个目录。

### 0.4 Ubuntu 22.04 默认没有 Python 3.12

22.04（jammy）自带的是 **Python 3.10**，官方源里**没有** `python3.12-venv`。直接 `apt install python3.12-venv` 会得到 `Unable to locate package`。

本仓库要求 Python 3.12+，所以第 1 节先挂 **deadsnakes PPA** 再装。

> ⚠️ **不要**改 `/usr/bin/python3` 的指向，也不要卸载系统自带的 `python3.10`。Ubuntu 的 apt、aptdaemon 等系统工具依赖它，改指向会弄坏包管理器。下文一律显式写 `python3.12`。

---

## 1. 系统与基础软件

以具备 `sudo` 权限的普通用户登录服务器（不要直接用 root 跑应用）。

```bash
# 1.1 更新索引并升级已装软件
sudo apt update
sudo apt upgrade -y
sudo apt install -y software-properties-common ca-certificates curl git
```

### 1.1 安装 Python 3.12（deadsnakes PPA）

```bash
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt update
sudo apt install -y python3.12 python3.12-venv python3.12-dev

# 校验：应输出 Python 3.12.x
python3.12 --version
python3.12 -m venv --help >/dev/null && echo "venv 模块可用"
```

> `python3.12-dev` 严格来说不是必需的（`asyncpg`、`uvloop`、`httptools` 都有 cp312 的 manylinux wheel）。它只是兜底：万一某个包只能源码编译，没有头文件会失败。同理，如果 `pip install` 阶段出现 `error: command 'gcc' failed`，再补 `sudo apt install -y build-essential`。

### 1.2 安装 Nginx、PostgreSQL

```bash
sudo apt install -y nginx postgresql postgresql-contrib

# 让两者开机自启并立即运行
sudo systemctl enable --now nginx
sudo systemctl enable --now postgresql

# 校验
nginx -v
sudo -u postgres psql -c "SELECT version();"
```

Ubuntu 22.04 装的是 PostgreSQL 14。Nginx 装完会自带一个默认站点，**第 9 节会先删掉它**。

---

## 2. 服务账号与目录

应用**不以 root 运行**，用一个专用的系统账号。

```bash
# 2.1 创建系统用户 sysuhub（UID < 1000，无密码，不可密码登录）
sudo useradd --system --create-home --home-dir /home/sysuhub \
  --shell /bin/bash --user-group \
  --comment "sysu-info-hub service account" sysuhub

# 双保险：即使将来被设置了密码也禁止密码登录
sudo passwd -l sysuhub

# 2.2 创建应用目录并交给 sysuhub
sudo install -d -o sysuhub -g sysuhub -m 755 /opt/sysu-info-hub

# 2.3 校验
id sysuhub
ls -ld /opt/sysu-info-hub
```

预期：

```
uid=9xx(sysuhub) gid=9xx(sysuhub) groups=9xx(sysuhub)
drwxr-xr-x 2 sysuhub sysuhub 4096 ... /opt/sysu-info-hub
```

几点说明：

- 用 `--system` 是为了符合「服务账号」语义；保留 `/bin/bash` 是为了能用 `sudo -u sysuhub -H bash -l` 以该身份执行 clone、`pip install` 这类需要 HOME 和 PATH 的命令。账号没有密码，SSH 进不来。
- `/opt/sysu-info-hub` 之后会被 clone 填满，所以**现在必须是空目录**。
- HOME 刻意放在 `/home/sysuhub` 而不是 `/opt/sysu-info-hub`：否则 `git clone` 会因为目标目录已有 `.bashrc` 等 dotfile 而拒绝执行。

---

## 3. 以 sysuhub 身份拉取代码

后面的应用级操作都切到 sysuhub 身份执行，避免产出 root 所有的文件（那样 venv 和 `.env` 会读不了，服务起不来）：

```bash
sudo -u sysuhub -H bash -l
```

进入后确认身份和目录：`whoami` → `sysuhub`，`cd /opt/sysu-info-hub`。

> 下文 **方式 A / 方式 B 二选一**。服务器是长期无人值守的，推荐 **A（Deploy Key）**：只读、按仓库授权、`git pull` 免交互。

### 方式 A：Deploy Key（推荐）

Deploy Key 是绑定到**单个仓库**的 SSH 公钥，默认只读，天生适合拉代码的服务器 —— 即使主机沦陷，攻击者也只能读这一个仓库。

**A1. 生成专用密钥（在 sysuhub shell 里，不要复用个人 SSH key）**

```bash
mkdir -p ~/.ssh && chmod 700 ~/.ssh

ssh-keygen -t ed25519 -C "sysu-info-hub-deploy@$(hostname)" \
  -f ~/.ssh/id_ed25519_sysu_hub -N ""

chmod 600 ~/.ssh/id_ed25519_sysu_hub
cat ~/.ssh/id_ed25519_sysu_hub.pub
```

复制输出的整行公钥（`ssh-ed25519 AAAA...`）。

**A2. 添加到 GitHub**

仓库页 → **Settings** → **Deploy keys** → **Add deploy key**：

- Title：`prod-server-<hostname>`（能认出是哪台机器）
- Key：粘贴 A1 的公钥
- **Allow write access：不要勾选**（部署只需要读）

**A3. 配置 SSH 使用这把密钥**

编辑（sysuhub shell 内）`~/.ssh/config`：

```bash
cat > ~/.ssh/config <<'EOF'
Host github-sysu-info-hub
    HostName github.com
    User git
    IdentityFile ~/.ssh/id_ed25519_sysu_hub
    IdentitiesOnly yes
EOF
chmod 600 ~/.ssh/config
```

**A4. 记录 GitHub 主机指纹**（避免首次连接时人机交互卡住）

```bash
ssh-keyscan -t ed25519 github.com >> ~/.ssh/known_hosts
chmod 644 ~/.ssh/known_hosts

# 校验指纹，必须与 GitHub 公布的一致：
#   SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU
ssh-keygen -lf ~/.ssh/known_hosts | grep github
```

**A5. clone**

```bash
git clone git@github-sysu-info-hub:lisy365/sysu-info-hub.git /opt/sysu-info-hub
```

**A6. 验证远程可用**

```bash
cd /opt/sysu-info-hub
git remote -v      # 应显示 github-sysu-info-hub:lisy365/...
git fetch --dry-run && echo "SSH 认证 OK"
```

### 方式 B：HTTPS + Personal Access Token

适用场景：组织策略不允许给服务器加 SSH key，或走的是云厂商的 Git 镜像。

**B1. 建 Token**

GitHub → **Settings** → **Developer settings** → **Personal access tokens**：

- 优先用 **Fine-grained token**：Repository access 只选 `lisy365/sysu-info-hub`；Permissions 只给 **Contents: Read-only**，其余全部 No access。
- 老式 classic token 至少要 `repo` scope，权限明显更宽，不推荐。

Token 形如 `github_pat_11AB...`，**只显示一次**，马上用掉。

**B2. clone（一次性输入，不落盘）**

```bash
git clone https://github.com/lisy365/sysu-info-hub.git /opt/sysu-info-hub
# Username for 'https://github.com': <你的 GitHub 用户名>
# Password for 'https://<user>@github.com': <粘贴 PAT，不是账号密码>
```

> 用户名处填 GitHub 用户名即可（也可填 `x-access-token`）。密码处填 **PAT**。PAT 只存在于这次进程内存里，不会写进 `.git/config`，也不会留在 shell history。

**B3. 后续 `git pull` 免交互（可选）**

如果不做这一步，每次 `git pull` 都要重新输 PAT。用 credential store：

```bash
git config --global credential.helper store
cd /opt/sysu-info-hub
git pull        # 提示时再输一次用户名 + PAT
chmod 600 ~/.git-credentials
```

之后 `~/.git-credentials` 会以**明文**保存 token。所以务必：文件权限 600、token 只给只读、定期轮换、别把 `~` 打包分享。如果这套要求接受不了，回到方式 A 或改用 `GIT_ASKPASS` 脚本从受限文件读 token。

> ❌ **不要**用 `git clone https://<token>@github.com/...` 或写进 `git remote set-url`：token 会永久留在 `/opt/sysu-info-hub/.git/config` 里，并在 `git remote -v`、备份、截图里到处泄漏。

### 关于分支

`git clone` 默认取默认分支（`main`）。**部署以 `main` 为准**，等 PR 合并后再上服务器。

如果确实要部署尚未合并的特性分支：

```bash
git clone -b feat/<branch> git@github-sysu-info-hub:lisy365/sysu-info-hub.git /opt/sysu-info-hub
```

注意这会让服务器上的代码偏离 `main`，后续 `git pull` 也会在那个分支上走。临时验证可以，长期运行不建议。

---

## 4. 虚拟环境与依赖

仍然在 **sysuhub shell** 中，工作目录 `/opt/sysu-info-hub`：

```bash
cd /opt/sysu-info-hub

# 4.1 创建 venv（放在仓库根的 .venv，.gitignore 已忽略）
python3.12 -m venv .venv

# 4.2 升级 pip
.venv/bin/python -m pip install --upgrade pip wheel

# 4.3 安装生产依赖（注意路径是仓库根，不是 cloud/）
.venv/bin/python -m pip install -r requirements/base.txt

# 4.4 校验
.venv/bin/python --version                 # Python 3.12.x
.venv/bin/python -c "import fastapi, sqlalchemy, asyncpg, alembic; print('deps OK')"
.venv/bin/python -m pip check
```

`requirements/base.txt` 包含：fastapi、uvicorn[standard]、SQLAlchemy[asyncio]、pydantic、pydantic-settings、alembic、aiosqlite、**asyncpg**、PyJWT。

> 为什么装 `aiosqlite`（生产用不上）？它和 `asyncpg` 一起在 `base.txt` 里，因为 `config.py` 允许 SQLite 和 PostgreSQL 两种 `DATABASE_URL`。生产只走 `postgresql+asyncpg`，`aiosqlite` 装而不启用，不用管。

---

## 5. 准备 PostgreSQL

回到**普通 sudo 用户**（`exit` 退出 sysuhub shell），或者另开一个终端。

```bash
# 5.1 生成数据库密码（URL 安全，不会出现 @ : / # 等需要转义的特殊字符）
python3.12 -c "import secrets; print(secrets.token_urlsafe(32))"
```

把输出记下来，记作 `<DB_PASSWORD>`。

```bash
# 5.2 建角色和库（密码换成上一步生成的值）
sudo -u postgres psql <<'SQL'
CREATE ROLE sysu WITH LOGIN PASSWORD '<DB_PASSWORD>';
CREATE DATABASE sysu_info_hub OWNER sysu ENCODING 'UTF8';
SQL
```

> `OWNER sysu` 很关键。PostgreSQL 15+ 收紧了 `public` schema 的写权限，库属主才能在库里建表；用别人建的库跑 alembic 会报 `permission denied for schema public`。22.04 上是 PG 14，暂时宽松，但按属主建库是正确姿势。

```bash
# 5.3 校验角色能经 TCP 登录
psql "host=127.0.0.1 port=5432 dbname=sysu_info_hub user=sysu password=<DB_PASSWORD>" \
  -c "SELECT current_user, current_database();"
```

预期输出 `sysu | sysu_info_hub`。

- 用 `127.0.0.1` 而不是 unix socket 连接：`DATABASE_URL` 里写的就是 TCP，这样测的才是真实链路。
- Ubuntu 默认 `pg_hba.conf` 对 `host all all 127.0.0.1/32` 用 `scram-sha-256`，密码认证默认就能用，**不需要改** `pg_hba.conf`。
- PostgreSQL 默认只监听 `localhost`（`listen_addresses = 'localhost'`），这正好：**数据库不暴露公网**，只允许本机 uvicorn 连接。

---

## 6. 生成 `.env`

切回 sysuhub 身份：

```bash
sudo -u sysuhub -H bash -l
cd /opt/sysu-info-hub
```

先生成两个密钥：

```bash
python3.12 -c "import secrets; print('JWT_SECRET=' + secrets.token_urlsafe(48))"
python3.12 -c "import secrets; print('AGENT_API_KEYS=agent-' + secrets.token_urlsafe(32))"
```

写入 `.env`（**位置是 `/opt/sysu-info-hub/.env`**）：

```bash
cat > /opt/sysu-info-hub/.env <<'EOF'
# 生产环境配置。属于密钥，禁止提交（.gitignore 已忽略 .env）。
# 变量名必须与 cloud/src/app/core/config.py 完全一致，写错会被静默忽略。

# --- Application ---
APP_NAME=sysu-info-hub
ENVIRONMENT=production
API_V1_PREFIX=/api/v1
CORS_ORIGINS=https://REPLACE_WITH_FRONTEND_ORIGIN
SQL_ECHO=false

# --- Database ---
# 必须是 async 驱动：postgresql+asyncpg://
DATABASE_URL=postgresql+asyncpg://sysu:REPLACE_WITH_DB_PASSWORD@127.0.0.1:5432/sysu_info_hub

# --- Authentication ---
# agent 上报用的 key，逗号分隔可配多个；请求头 X-API-Key
AGENT_API_KEYS=REPLACE_WITH_GENERATED_AGENT_KEY
# JWT 签名密钥
JWT_SECRET=REPLACE_WITH_GENERATED_JWT_SECRET
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440
EOF

chmod 600 /opt/sysu-info-hub/.env
ls -l /opt/sysu-info-hub/.env    # 期望 -rw------- 1 sysuhub sysuhub
```

然后把四处 `REPLACE_WITH_...`（CORS 域名、数据库密码、agent key、JWT secret）换成真实值（`nano /opt/sysu-info-hub/.env`，或 `sudo -u sysuhub -H nano ...`）。

### 填值要点

| 变量 | 生产取值 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | 上一步的密码 | 密码若含 `@ : / # ?` 必须 percent-encode，用 `token_urlsafe` 生成可完全避开 |
| `CORS_ORIGINS` | 前端正式域名，如 `https://hub.example.com` | 逗号分隔多个。留在 `localhost:5173` 会让浏览器前端全部跨域失败 |
| `ENVIRONMENT` | `production` | 当前仅作标识，不切换代码行为；别指望它自动关掉 `/docs` |
| `SQL_ECHO` | `false` | 改成 `true` 会把每条 SQL 打到 journal，仅供排查 |
| `POSTGRES_*` | **不写** | 那是 `docker-compose.yml` 专用的，systemd 部署下无意义 |

### 配置自检（强烈建议）

不要等 Nginx 起来才发现读错了配置。直接让应用自己报一遍**生效值**：

```bash
cd /opt/sysu-info-hub
.venv/bin/python - <<'PY'
import sys
sys.path.insert(0, "/opt/sysu-info-hub/cloud/src")
from app.core.config import get_settings

s = get_settings()

# 隐去密码，只显示 scheme 和 host 部分
scheme, _, rest = s.database_url.partition("://")
if "@" in rest:
    rest = "***@" + rest.rsplit("@", 1)[-1]

print("DATABASE_URL  ->", scheme + "://" + rest)
print("ENVIRONMENT   ->", s.environment)
print("AGENT keys    ->", len(s.agent_api_key_set), "个")
print("JWT_SECRET    ->", "已自定义" if s.jwt_secret.get_secret_value()
      != "dev-only-change-me-to-a-long-random-value" else "!!! 仍在用开发默认值 !!!")
print("CORS          ->", s.cors_origin_list)
PY
```

要求全部满足：`postgresql+asyncpg`、`production`、key 数量 ≥ 1、JWT 已自定义、CORS 是真实域名。

若显示 `sqlite+aiosqlite` 或「仍在用开发默认值」，说明 `.env` 路径错了（见 [0.2](#02-env-必须放在仓库根目录)）。

---

## 7. 执行数据库迁移

**在启动服务之前**跑，否则第一个请求就会 500（表不存在）。

```bash
cd /opt/sysu-info-hub/cloud
../.venv/bin/alembic upgrade head
```

`alembic.ini` 里 `script_location` / `prepend_sys_path` 都用 `%(here)s` 定位，所以**必须在 `cloud/` 目录下执行**，从别处跑会找不到迁移脚本或 `app` 包。

```bash
# 校验：current 与 heads 输出的 revision 应一致
../.venv/bin/alembic current
../.venv/bin/alembic heads

# 校验表已建好
psql "host=127.0.0.1 dbname=sysu_info_hub user=sysu password=<DB_PASSWORD>" -c "\dt"
```

`alembic_version` 表必然出现；业务表由**当前分支的迁移链**决定。截至本文件写作时：`main` 的迁移链到 `0001_initial`（建 `articles`），`0002_article_states`（建 `article_states`）还停留在未合并的 `feat/ingest-sync-and-agent` 分支上。所以部署哪个分支，就以那个分支的 `alembic heads` 为准，不要照抄本页的 revision 号。

迁移纪律（详见 [AGENTS.md](../../AGENTS.md)）：

- 生产环境**只允许** `alembic upgrade head`。
- **禁止**在服务器上 `alembic revision --autogenerate`；迁移脚本在本地生成、review、随 PR 合并。
- **禁止**手写 `ALTER TABLE` / `CREATE TABLE`。

---

## 8. systemd 托底 uvicorn

服务文件示例见 [`sysu-info-hub.service`](sysu-info-hub.service)。安装：

```bash
# 8.1 安装 unit（用 sudo 用户执行）
sudo install -o root -g root -m 644 \
  /opt/sysu-info-hub/cloud/deploy/sysu-info-hub.service \
  /etc/systemd/system/sysu-info-hub.service

# 8.2 让 systemd 重读
sudo systemctl daemon-reload

# 8.3 开机自启 + 立即启动
sudo systemctl enable --now sysu-info-hub

# 8.4 观察状态
sudo systemctl status sysu-info-hub --no-pager
sudo journalctl -u sysu-info-hub -n 50 --no-pager
```

正常日志尾部大致是：

```
INFO:     Started server process [12345]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

```bash
# 8.5 本机直连验收（绕过 Nginx，验证应用本身）
curl -sS http://127.0.0.1:8000/health
# {"status":"ok","service":"sysu-info-hub","version":"..."}
```

### 关键点

| 配置 | 为什么 |
| --- | --- |
| `ExecStart=/opt/sysu-info-hub/.venv/bin/uvicorn app.main:app --app-dir src` | 代码在 `cloud/src/app`，用绝对路径的 venv 可执行文件，不依赖 PATH |
| `WorkingDirectory=/opt/sysu-info-hub/cloud` | `alembic.ini` 与 `src/` 的相对基准 |
| `Restart=always` + `RestartSec=3` | 崩溃自动拉起；崩溃循环的日志也能在 journal 里看到 |
| `KillSignal=SIGINT` | uvicorn 认 SIGINT 做优雅退出（lifespan 里 `engine.dispose()` 才会执行） |
| `--proxy-headers --forwarded-allow-ips 127.0.0.1` | 只信任本机 Nginx 传来的 `X-Forwarded-*`，让访问日志拿到真实客户端 IP |
| `--host 127.0.0.1` | 应用**只监听回环**，公网流量必须过 Nginx。这样 TLS、限流、日志集中在一层 |
| `ReadWritePaths=/opt/sysu-info-hub` + `ProtectSystem=strict` | 整机只读，只有应用目录可写；即使被 RCE 也难改系统 |

> `.env` 通过 pydantic-settings 在进程内读取，unit 里**不需要** `EnvironmentFile=`。想用 systemd 注入环境变量也行（`EnvironmentFile=` 优先于 `.env`），但那样密钥就散在两处，容易对不上。保持单一来源。

---

## 9. Nginx 反向代理

示例文件见 [`nginx.conf`](nginx.conf)。

```bash
# 9.1 安装站点配置
sudo install -o root -g root -m 644 \
  /opt/sysu-info-hub/cloud/deploy/nginx.conf \
  /etc/nginx/sites-available/sysu-info-hub

# 9.2 启用，并移除自带的默认站点（否则 default_server 会抢走请求）
sudo ln -sfn /etc/nginx/sites-available/sysu-info-hub /etc/nginx/sites-enabled/sysu-info-hub
sudo rm -f /etc/nginx/sites-enabled/default

# 9.3 先测语法，再 reload（永远不要直接 restart）
sudo nginx -t
sudo systemctl reload nginx
```

```bash
# 9.4 经 Nginx 访问验收
curl -sS -i http://127.0.0.1/health
# HTTP/1.1 200 OK
# server: nginx/1.18.0 (Ubuntu)
# {"status":"ok",...}

# 9.5 公网访问（把 IP 换成你的服务器地址）
curl -sS http://<公网IP>/health
```

`server_name` 现在是占位符 `_`（匹配任意 Host，用 IP 访问也能通）。**上线前改成真实域名或公网 IP**：

```nginx
server_name hub.example.com;   # 域名
# 或
server_name 203.0.113.10;      # 公网 IP
```

改完 `sudo nginx -t && sudo systemctl reload nginx`。

### 关于 HTTPS

当前配置只开 80。拿到域名解析后，最省事的是 certbot：

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d hub.example.com
```

它会自动改写本文件加 443 和证书路径，并把 80 重定向到 443。`nginx.conf` 里已预留一段注释掉的 443 模板，手工加证书时可直接改。

> 纯 IP 无法签发公信证书。如果暂时只有 IP，就用 80；要 HTTPS 就先配域名。

---

## 10. 防火墙

```bash
# 如果启用了 ufw
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'     # 80 + 443
sudo ufw enable
sudo ufw status verbose
```

要点：**只放行 22 / 80 / 443，不要放行 8000**。uvicorn 绑在 `127.0.0.1`，从外面本来就访问不到；若你在云厂商控制台还有安全组，同样只开这三个端口。

---

## 11. 验收清单

按顺序打勾，全过才算部署完成：

- [ ] `systemctl is-active sysu-info-hub` → `active`
- [ ] `curl -sS http://127.0.0.1:8000/health` → `{"status":"ok",...}`
- [ ] `curl -sS http://127.0.0.1/health`（经 Nginx）→ 200
- [ ] `curl -sS http://<公网IP>/health` → 200
- [ ] `alembic current` 与 `alembic heads` 输出一致（已应用到最新迁移）
- [ ] 配置自检脚本输出 `postgresql+asyncpg` 与 `production`
- [ ] OpenAPI 文档可达：`http://<公网IP>/docs`
- [ ] 首页/文档访问日志里能看到真实客户端 IP（而不是 `127.0.0.1`）
- [ ] `sudo reboot` 后服务与 Nginx 自动恢复（这是 `enable` 的验证点）

带鉴权的上报冒烟测试：

```bash
# 用 .env 里的 AGENT_API_KEYS 值
curl -sS -X POST http://<公网IP>/api/v1/ingest/batch \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <你的 agent key>" \
  -d '{"entries":[{"source_id":"deploy-smoke","external_id":"smoke-001","title":"部署冒烟测试","url":"https://example.sysu.edu.cn/smoke","summary":"可以删除","category":"notice","published_at":"2026-12-01T08:00:00+08:00"}]}'
# {"inserted":1,"skipped":0}
```

再发一次同样的请求，应返回 `{"inserted":0,"skipped":1}` —— 这同时验证了 `(source_id, external_id)` 幂等约束在 PostgreSQL 上确实生效。

> **端点与响应形状随分支不同**：上面的 `/api/v1/ingest/batch` 来自 `feat/ingest-sync-and-agent` 分支。`main` 分支上的端点是 `/api/v1/ingest/articles`，响应模型为 `{"received":1,"created":1,"duplicates":0}`（重复投递时 `created:0, duplicates:1`）。冒烟前先用 `curl -s http://127.0.0.1:8000/openapi.json` 确认实际路由。

不带 key 的负向验证（应为 401/403）：

```bash
curl -sS -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1/api/v1/ingest/batch \
  -H "Content-Type: application/json" -d '{"entries":[]}'
```

---

## 12. 日常运维

### 更新代码

```bash
sudo -u sysuhub -H bash -l
cd /opt/sysu-info-hub

git pull                       # 方式 A 免交互；方式 B 需已配 credential store

# 只有 requirements/*.txt 变了才需要
.venv/bin/python -m pip install -r requirements/base.txt

# 有待应用的迁移就升级（先看 current 再 upgrade）
cd cloud && ../.venv/bin/alembic current
../.venv/bin/alembic upgrade head

exit
sudo systemctl restart sysu-info-hub
curl -sS http://127.0.0.1:8000/health
```

`.env` 已在 `.gitignore` 中，`git pull` **不会**覆盖它 —— 但也意味着**新增配置项不会自动出现**。看到新版本读不到某个变量时，对照 `.env.example` 手工补。

### 查看状态与日志

```bash
sudo systemctl status sysu-info-hub
sudo journalctl -u sysu-info-hub -f              # 实时
sudo journalctl -u sysu-info-hub --since "1 hour ago"
sudo journalctl -u sysu-info-hub -p err          # 只看错误

sudo tail -f /var/log/nginx/sysu-info-hub.access.log
sudo tail -f /var/log/nginx/sysu-info-hub.error.log
```

### 重启 / 停止

```bash
sudo systemctl restart sysu-info-hub
sudo systemctl stop sysu-info-hub
```

### 数据库备份

```bash
sudo -u postgres pg_dump -Fc sysu_info_hub > /var/backups/sysu_info_hub-$(date +%F).dump
```

建议加成 root cron，并定期做**恢复演练**（只备份不验证等于没备份）：

```bash
sudo -u postgres pg_restore -d sysu_info_hub_restore_test /var/backups/xxx.dump
```

### 轮换密钥

- `AGENT_API_KEYS` 支持逗号分隔多个，可**先加新的 → 重启 → 通知 agent 换 → 再删旧的**，实现无中断轮换。
- 改完 `.env` 必须 `systemctl restart`（配置在进程启动时读取，不会热更新）。

### 回滚

```bash
cd /opt/sysu-info-hub
git log --oneline -5
git checkout <上一个已知良好 commit>
sudo systemctl restart sysu-info-hub
```

数据库迁移**不会**自动回退。若新版本含破坏性 schema 变更，回滚前需人工评估（必要时 `alembic downgrade -1`，但先备份）。

---

## 13. 故障排查

| 现象 | 大概率原因 | 处理 |
| --- | --- | --- |
| `apt install python3.12-venv` → `Unable to locate package` | 没加 deadsnakes PPA | 回到 [1.1](#11-安装-python-312deadsnakes-ppa) |
| `systemctl status` 显示 `code=exited, status=203/EXEC` | `ExecStart` 路径不对，或 venv 没建 | `ls -l /opt/sysu-info-hub/.venv/bin/uvicorn` |
| `status=200/CHDIR` | `WorkingDirectory` 不存在 | 确认 `/opt/sysu-info-hub/cloud` |
| 服务 `active` 但 `curl` 返回 500 | 没跑迁移，或 `.env` 路径错落到 SQLite | 看 journal；跑第 6 节自检脚本 |
| 所有 DB 查询 500，journal 报 `PermissionError: ... '/home/<user>/.postgresql/postgresql.key'` | unit 里 `ProtectHome=true` 让家目录不可 stat，asyncpg 探测客户端证书路径时得到 EACCES 而非 ENOENT | 改为 `ProtectHome=read-only`，`daemon-reload` + `restart` |
| 启动报 `DATABASE_URL must use an async driver` | 写成了 `postgresql://` | 改成 `postgresql+asyncpg://` |
| 启动报 `password authentication failed` | 密码含未转义字符，或角色没建对 | 用 `token_urlsafe` 重生成密码；`psql` 手测第 5.3 步 |
| 启动报 `permission denied for schema public` | 库属主不是 `sysu` | `ALTER DATABASE sysu_info_hub OWNER TO sysu;` 后重跑迁移 |
| Nginx 返回 **502 Bad Gateway** | uvicorn 没起或没监听 8000 | `systemctl status sysu-info-hub`；`ss -lntp \| grep 8000` |
| Nginx 返回 **404**，但 `:8000` 直连正常 | 默认站点还在抢占，或 `server_name` 不匹配 | 删 `sites-enabled/default`；确认 `nginx -T \| grep server_name` |
| 浏览器跨域报错 | `CORS_ORIGINS` 还是 `localhost:5173` | 填真实前端 origin 后重启 |
| `/health` 正常但页面很慢 | 未开 gzip、或上游读超时 | 看 `proxy_read_timeout`，查 journal 里的慢请求 |
| 访问日志全是 `127.0.0.1` | 缺 `--proxy-headers` / `--forwarded-allow-ips` | 核对 unit 文件，改完 `daemon-reload` + `restart` |
| `alembic upgrade head` 报 `Can't locate revision` | 不在 `cloud/` 下执行，或代码没拉全 | `cd /opt/sysu-info-hub/cloud` 再跑 |
| `.env` 明明改了却不生效 | 忘了 `restart`；或改到了 `cloud/.env` | `systemctl restart`；确认只有一个 `/opt/sysu-info-hub/.env` |

排查三步走：`systemctl status` → `journalctl -u sysu-info-hub -n 100` → `curl 127.0.0.1:8000/health`。先分清是**应用层**挂还是**Nginx 层**挂，再看对应日志。

---

## 14. 上线前安全清单

- [ ] `JWT_SECRET`、`AGENT_API_KEYS`、数据库密码全部是生成的随机值，不是 `.env.example` 里的 `dev-*`
- [ ] `.env` 权限 `600`、属主 `sysuhub`；`git status` 里没有 `.env`
- [ ] uvicorn 只监听 `127.0.0.1`，8000 端口未对公网开放
- [ ] PostgreSQL 只监听 `localhost`
- [ ] 应用不以 root 运行（`User=sysuhub`）
- [ ] SSH 关闭密码登录（`PasswordAuthentication no`），只用密钥
- [ ] `sudo apt update && sudo apt upgrade -y` 已执行，后续开启 `unattended-upgrades`
- [ ] 已配置 `restart`/`reboot` 后的自动恢复并实测
- [ ] 数据库备份任务已生效且做过一次恢复演练
- [ ] `/docs`、`/openapi.json` 是否允许公网访问已确认（当前无鉴权，会暴露完整接口清单）

---

## 15. 与 Docker 方案的关系

本手册与根目录 `docker-compose.yml` **互不干扰，二选一**：

| | 本方案（systemd + venv） | Docker compose |
| --- | --- | --- |
| 依赖 | 宿主机直装 Python/PostgreSQL/Nginx | 只需 Docker |
| 调试 | `journalctl` 直读，改文件即生效 | 需 `docker compose logs` / 重建镜像 |
| 隔离 | systemd 硬化（`ProtectSystem` 等） | 容器隔离 |
| 现状 | **生产首选** | 本地起 PostgreSQL 用 |

后续要容器化时，`cloud/Dockerfile` 与 `docker-compose.yml` 已就绪；注意那时 `DATABASE_URL` 会指向 compose 的 `db` 服务而不是 `127.0.0.1`。

---

## 附：本手册涉及的路径速查

```
/opt/sysu-info-hub/                 # 仓库根（= PROJECT_ROOT，.env 在这里）
├── .env                            # 600，sysuhub 所有
├── .venv/                          # Python 3.12 虚拟环境
├── requirements/base.txt           # 生产依赖
└── cloud/
    ├── alembic.ini                 # 迁移入口（必须在 cloud/ 下执行）
    ├── alembic/versions/           # 迁移脚本
    ├── src/app/                    # 应用代码（uvicorn --app-dir src）
    └── deploy/                     # 本手册与示例配置

/etc/systemd/system/sysu-info-hub.service
/etc/nginx/sites-available/sysu-info-hub
/var/log/nginx/sysu-info-hub.{access,error}.log
```
