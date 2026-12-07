# 生产服务器运行手册（阿里云 ECS）

本文件把「怎么操作这台服务器」固化下来，供后续 DSH 会话直接复用，不必重新摸连接参数。

配套入口：[`../../scripts/remote.cmd`](../../scripts/remote.cmd)

---

## 0. 一分钟上手

写一个本地脚本（**必须 LF 换行**），然后交给 `remote.cmd` 执行：

```powershell
# 1) 把要跑的命令写进临时脚本
$s = @'
set -u
systemctl is-active sysu-info-hub
curl -s http://127.0.0.1:8000/health
'@
[System.IO.File]::WriteAllText("$env:TEMP\probe.sh", ($s -replace "`r`n","`n"))

# 2) 在服务器上执行
.\scripts\remote.cmd run "$env:TEMP\probe.sh"

# 3) 上传单个文件
.\scripts\remote.cmd put .\cloud\deploy\nginx.conf /etc/nginx/sites-available/sysu-info-hub
```

> 不要用 `pwsh -File *.ps1`：本机 PowerShell 是 **5.1 + ExecutionPolicy Restricted**，`.ps1` 跑不了。`.cmd` 不受影响。

---

## 1. 连接事实（固定不变）

| 项 | 值 |
| --- | --- |
| 公网 IP | `8.138.242.92` |
| SSH 端口 | `22` |
| 登录用户 | `root`（仅密钥，服务器未开密码认证） |
| 私钥 | `<repo>\.deploy-keys\aliyun_deploy`（ed25519，**无口令**） |
| 公钥指纹 | `SHA256:qSctNj1YJ0DW1XDZRgHBAptJpBU5vdpfHB3vvjj2no8` |
| known_hosts | `<repo>\.deploy-keys\known_hosts` |
| 服务器 host key | `SHA256:R9vikBwJiV32rLw3bO30fDWaJ9v4/Daj736yMgf+H0M` |
| 实例 / 地域 | `i-7xvh5myfau2zmzqdcmaq` / `cn-guangzhou` |
| 系统 | Ubuntu 22.04.5（内核 5.15）· 1.7G 内存 · 40G 磁盘 |

**安全约束**

- 私钥未加密，只存在于本机工作区；已写入 `.gitignore` 与 `.git/info/exclude`，**任何情况下不得提交**。
- 撤销访问：在服务器上删除 `/root/.ssh/authorized_keys` 中对应行即可。
- `StrictHostKeyChecking=yes` 且固定 known_hosts：host key 变化会直接报错，不要用 `-o StrictHostKeyChecking=no` 绕过。

---

## 2. 服务器布局

```
/opt/sysu-info-hub/                    # 仓库根（sysuhub:sysuhub），.env 必须在这里
├── .env                               # 600 sysuhub，生产配置
├── .venv/                             # Python 3.12 venv
├── cloud/                             # 应用代码（uvicorn --app-dir src）
└── requirements/base.txt

/etc/systemd/system/sysu-info-hub.service
/etc/nginx/sites-available/sysu-info-hub   → sites-enabled 软链
/var/log/nginx/sysu-info-hub.{access,error}.log
/root/env.backup.<时间戳>                   # 部署期间对 .env 的备份
```

进程与端口：

| 组件 | 监听 | 说明 |
| --- | --- | --- |
| uvicorn | `127.0.0.1:8000` | 由 systemd 托管，**不对外** |
| nginx | `0.0.0.0:80` | 唯一公网入口 |
| postgresql | `127.0.0.1:5432` | 仅本机 |

---

## 3. 常用操作

以下命令写进 `.sh` 后用 `remote.cmd run` 执行。

### 3.1 体检

```bash
set -u
for s in sysu-info-hub nginx postgresql; do
  echo "$s: enabled=$(systemctl is-enabled $s) active=$(systemctl is-active $s)"
done
echo "--- health ---"; curl -s -m 5 http://127.0.0.1:8000/health; echo
echo "--- 经 nginx ---"; curl -s -m 5 -o /dev/null -w "HTTP=%{http_code}\n" http://127.0.0.1/health
echo "--- 迁移 ---"; runuser -u sysuhub -- bash -lc 'cd /opt/sysu-info-hub/cloud && ../.venv/bin/alembic current'
echo "--- 监听 ---"; ss -lntp | grep -E ':(80|8000|5432) '
```

### 3.2 看日志

```bash
journalctl -u sysu-info-hub -n 50 --no-pager
journalctl -u sysu-info-hub -f                  # 实时（Ctrl-C 退出）
tail -50 /var/log/nginx/sysu-info-hub.access.log
tail -50 /var/log/nginx/sysu-info-hub.error.log
```

### 3.3 重启服务

```bash
systemctl restart sysu-info-hub && sleep 2 && systemctl is-active sysu-info-hub
nginx -t && systemctl reload nginx
```

### 3.4 更新代码（标准发布流程）

```bash
set -eu
runuser -u sysuhub -- bash -lc 'cd /opt/sysu-info-hub && git pull --ff-only'
runuser -u sysuhub -- bash -lc 'cd /opt/sysu-info-hub && .venv/bin/python -m pip install -r requirements/base.txt'
runuser -u sysuhub -- bash -lc 'cd /opt/sysu-info-hub/cloud && ../.venv/bin/alembic upgrade head'
systemctl restart sysu-info-hub
sleep 2
curl -s -m 5 http://127.0.0.1:8000/health; echo
```

要点：

- `git pull` 必须用 `runuser -u sysuhub`，否则 root 会因 `dubious ownership` 拒绝操作（**不要**给 root 加 `safe.directory`）。
- `.env` 被 `.gitignore` 忽略，`git pull` **不会**覆盖它，但新增配置项需要手工补。
- 迁移只能 `upgrade head`，禁止在服务器上 `alembic revision --autogenerate`。

### 3.5 改 `.env`

```bash
set -eu
cd /opt/sysu-info-hub
cp -a .env /root/env.backup.$(date +%Y%m%d-%H%M%S)     # 先备份
runuser -u sysuhub -- bash -c 'cd /opt/sysu-info-hub && sed -i "s|^KEY=.*|KEY=VALUE|" .env && chmod 600 .env'
stat -c '%n owner=%U:%G perms=%a' .env                  # 必须仍是 sysuhub:sysuhub 600
systemctl restart sysu-info-hub
```

用 `sed -i` 时**必须**以 sysuhub 身份执行，否则文件会变成 root 所有，服务读不到。

### 3.6 重置数据库角色密码（`.env` 与 database 不一致时）

```bash
set -eu
cd /opt/sysu-info-hub
PW=$(grep -m1 '^DATABASE_URL=' .env | sed -E 's#^[^:]+://[^:/@]+:([^@]*)@.*$#\1#')
printf "ALTER ROLE sysu WITH PASSWORD :'pw';\n" | su - postgres -c "psql -v pw='$PW'"
```

> ⚠️ 必须用 **stdin** 喂给 psql。`psql -c "ALTER ROLE ... :'pw'"` **不会**做变量插值，会报 `syntax error at or near ":"`。

### 3.7 数据库备份

```bash
su - postgres -c "pg_dump -Fc sysu_info_hub" > /root/backup-$(date +%F-%H%M).dump
ls -lh /root/backup-*.dump | tail -3
```

### 3.8 改 systemd / nginx 配置

```powershell
# 本地改 cloud/deploy/ 下的源文件，再上传（保持仓库与线上一致）
.\scripts\remote.cmd put .\cloud\deploy\sysu-info-hub.service /etc/systemd/system/sysu-info-hub.service
.\scripts\remote.cmd put .\cloud\deploy\nginx.conf /etc/nginx/sites-available/sysu-info-hub
```

```bash
systemctl daemon-reload && systemctl restart sysu-info-hub
nginx -t && systemctl reload nginx
```

**线上 `/etc` 下的文件必须与 `cloud/deploy/` 中的源文件保持一致**，改完顺手提交仓库。

---

## 4. 当前部署事实

| 项 | 值 |
| --- | --- |
| 部署分支 | `main` @ `e4d39b9`（服务器 clone 的是默认分支，工作区干净） |
| 迁移 head | `0001_initial`（`articles` 表；`alembic_version`） |
| 数据库 | `sysu_info_hub`，属主 `sysu`，密码在 `.env` 的 `DATABASE_URL` 中 |
| 服务 | `sysu-info-hub` enabled/active，`nginx` enabled/active，`postgresql` enabled/active |

已注册路由（`main` 分支）：

```
GET  /health
POST /api/v1/auth/token
GET  /api/v1/auth/me
POST /api/v1/ingest/articles          # X-API-Key，返回 {received, created, duplicates}
GET  /api/v1/sync/changes
GET  /api/v1/articles
GET  /api/v1/articles/{id}
PATCH /api/v1/articles/{id}/status
```

> 注意：`feat/ingest-sync-and-agent` 分支上的端点是 `/api/v1/ingest/batch`、响应 `{inserted, skipped}`，与本表不同。切换分支部署前先确认端点契约。

---

## 5. 已知坑（都实际踩过）

| 现象 | 根因 | 处理 |
| --- | --- | --- |
| 所有 DB 查询 500，日志 `PermissionError: '/home/sysuhub/.postgresql/postgresql.key'` | systemd `ProtectHome=true` 让家目录不可 stat，asyncpg 得到 EACCES 而非 ENOENT | unit 改为 `ProtectHome=read-only`（已修并复测） |
| `alembic upgrade head` 报 `password authentication failed for user "sysu"` | `.env` 里的密码与角色密码不一致 | 见 3.6，用 stdin 方式 `ALTER ROLE` |
| `psql -c "ALTER ROLE ... :'pw'"` 报 `syntax error at or near ":"` | `-c` 不做 psql 变量插值 | 改用 stdin |
| root 执行 `git` 报 `dubious ownership` | 仓库属主是 sysuhub | `runuser -u sysuhub -- ...` |
| `.cmd` 里命令被拆成乱码执行 | 文件是 LF 换行，cmd.exe 要求 **CRLF** | 用 `[System.IO.File]::WriteAllText` 写 CRLF |
| `.ps1` 报 "running scripts is disabled" | ExecutionPolicy Restricted | 用 `remote.cmd` |
| `.env` 多出一行 `EOS` | heredoc 结束符被写进文件 | 已删除；`EOS` 本身会被 pydantic-settings 忽略，不会报错但应清理 |
| 公网 80 连不通，本机 `127.0.0.1` 正常 | **阿里云安全组**未放行（系统防火墙 ufw/iptables 均为空） | 见第 6 节，需控制台操作 |

---

## 6. 未完成项：安全组放行 80/443

服务器侧已确认**不是**本机防火墙问题：

```
ufw: inactive
iptables -P INPUT ACCEPT（无规则）
nft: 空
```

但公网访问 `http://8.138.242.92/` 超时，而同 IP 的 22 端口正常 —— 只剩阿里云**安全组**这一层。

需要在控制台操作（本机无 aliyun CLI，也没有 AccessKey，无法代做）：

1. 阿里云控制台 → ECS → 实例 `i-7xvh5myfau2zmzqdcmaq`（华南1/广州）→ 安全组
2. 入方向 → 手动添加：

| 协议 | 端口 | 授权对象 | 说明 |
| --- | --- | --- | --- |
| TCP | 80 | 0.0.0.0/0 | HTTP |
| TCP | 443 | 0.0.0.0/0 | HTTPS（后续上证书用） |

3. 添加后可实测：`curl http://8.138.242.92/health`

放行前，服务只能通过 SSH 隧道验证：

```powershell
ssh -i .\.deploy-keys\aliyun_deploy -p 22 -N -L 8080:127.0.0.1:80 root@8.138.242.92
# 另开窗口: curl http://127.0.0.1:8080/health
```

---

## 7. 变更纪律

1. 生产只跑 `alembic upgrade head`；schema 变更一律通过 migration，禁止手写 `ALTER TABLE`。
2. 改 `.env` 前先备份到 `/root/`，改完确认仍是 `sysuhub:sysuhub 600`。
3. 改 nginx 配置必须先 `nginx -t` 再 `reload`，不要直接 `restart`。
4. 线上 `/etc` 下的 unit 与站点文件必须与仓库 `cloud/deploy/` 一致。
5. 不提交 `.deploy-keys/`、`.env`、数据库备份。
6. 需要公网暴露新端口时，先改安全组，再改 nginx，最后验证。
