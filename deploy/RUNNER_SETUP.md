# GitHub Actions self-hosted runner 安装与注册（sysu-cloud）

本文说明如何在生产云服务器上安装 GitHub Actions self-hosted runner，并把它注册到
[`lisy365/sysu-info-hub`](https://github.com/lisy365/sysu-info-hub) 仓库。

对应工作流：[`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml)

| 项 | 值 |
| --- | --- |
| 服务器 | 阿里云 ECS `8.138.242.92`（Ubuntu 22.04，x86_64） |
| Runner 标签 | `sysu-cloud` |
| Runner 名称 | `sysu-cloud-prod`（可改，但建议保持唯一） |
| 运行账号 | `sysuhub`（**不是 root**） |
| 部署目录 | `/opt/sysu-info-hub` |
| 服务 | `sysu-info-hub` |

---

## 0. 先读：为什么 runner 必须以 `sysuhub` 运行

工作流的 preflight 会检查 `id -un`，只要不是 `sysuhub` 就直接失败。这不是形式主义：

- `/opt/sysu-info-hub`、`.venv/`、`.env` 都属于 `sysuhub`。以 root 跑 `git pull` 会触发
  `dubious ownership`；以 root 跑 `pip install` 会生成 root 所有的文件，之后 systemd 以
  `sysuhub` 启动时可能读不到，服务直接起不来。
- Runner 只需要两项额外权限：重启服务和查看服务状态。本文用一条**范围极窄**的 sudoers
  规则授予，不把 `sysuhub` 加进 `sudo` 组，也不给 `ALL`。
- Self-hosted runner 会在生产机上执行仓库里的任意命令。能 push 到 `main` 的人，等价于能以
  `sysuhub` 身份登录这台机器。**必须保护 `main` 分支**，不要把 fork PR 的工作流指向这个 runner。

> 如果这台机器上已经有以 root 运行的 runner，不要直接复用。先按 GitHub 页面移除旧 runner，
> 再按本文以 `sysuhub` 重新注册。

---

## 1. 前置检查

在服务器上以有 sudo 权限的账号执行：

```bash
id sysuhub

sudo -u sysuhub -H bash -lc '
  cd /opt/sysu-info-hub
  git remote -v
  git status -sb
  git rev-parse --abbrev-ref HEAD
  .venv/bin/python --version
'

systemctl is-active sysu-info-hub
```

期望：

- `sysuhub` 用户存在；
- 当前分支是 `main`，工作区干净；
- `.venv/bin/python` 是 Python 3.12；
- `systemctl is-active` 输出 `active`。

如果 `.venv` 还没建好，先按 [`cloud/deploy/README.md`](../cloud/deploy/README.md) 第 4 节完成。
如果 `git pull` 还没配好免交互认证，先按同文件第 3 节配置 Deploy Key。

---

## 2. 下载 runner

先看 [actions/runner releases](https://github.com/actions/runner/releases) 的最新版本。本文写作时
（2026-12）最新为 `2.338.2`，下面用它举例；**安装时请替换成当时的 latest**。

```bash
# 2.1 建独立目录，不要放进 /opt/sysu-info-hub，避免污染仓库
sudo install -d -o sysuhub -g sysuhub -m 755 /opt/actions-runner

# 2.2 下载 x86_64 包
cd /tmp
RUNNER_VERSION="2.338.2"
curl -fLO "https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz"

# 2.3 核对 SHA256：与 release notes 中的 hash 对比，不一致就不要解压
sha256sum "actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz"

# 2.4 解压并交给 sysuhub
sudo tar -xzf "actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz" -C /opt/actions-runner
sudo chown -R sysuhub:sysuhub /opt/actions-runner
rm -f "actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz"

# 2.5 确认关键文件存在
ls -l /opt/actions-runner/config.sh /opt/actions-runner/run.sh
```

如果是 ARM64 机器，把包名里的 `linux-x64` 换成 `linux-arm64`。

---

## 3. 在 GitHub 获取注册 token

1. 打开仓库 **Settings → Actions → Runners**。
2. 点 **New self-hosted runner**。
3. 选择 **Linux**，架构选 **x64**。
4. 页面会显示下载和配置命令，其中包含一个 `--token`。这个 token **1 小时后过期**，
   只用于本次注册，不要提交、不要贴进聊天记录。

页面上的 `./config.sh` 命令可以直接用，但需要按下一节改成以 `sysuhub` 身份执行，并加上
`sysu-cloud` 标签。

---

## 4. 配置 runner（以 `sysuhub` 身份）

把 `<RUNNER_TOKEN>` 换成第 3 步页面上的值：

```bash
sudo -u sysuhub -H bash -lc '
  cd /opt/actions-runner
  ./config.sh \
    --url "https://github.com/lisy365/sysu-info-hub" \
    --token "<RUNNER_TOKEN>" \
    --name "sysu-cloud-prod" \
    --labels "sysu-cloud" \
    --work "_work" \
    --unattended
'
```

说明：

- `--labels "sysu-cloud"` 只添加自定义标签；`self-hosted`、`Linux`、`X64` 是 runner 自动带的，
  工作流里的 `runs-on: [self-hosted, Linux, sysu-cloud]` 依赖这三个默认标签加自定义标签。
- `--unattended` 避免交互式提问。
- 如果提示同名 runner 已存在，先在 GitHub 页面删除旧的，或在命令里加 `--replace`。
- 配置完成后会生成 `.runner` 和 `.credentials`，权限应为 `600`：

```bash
sudo ls -l /opt/actions-runner/.runner /opt/actions-runner/.credentials
```

**不要 cat 这两个文件**，里面是 runner 的认证信息。

> 上面的 token 会进入 shell history，也会短暂出现在进程参数里。注册完成后可用
> `history -d <行号>` 删除含 token 的记录；至少不要把它提交到仓库或贴进对话。

---

## 5. 安装为 systemd 服务

```bash
cd /opt/actions-runner
sudo ./svc.sh install sysuhub
sudo ./svc.sh start
sudo ./svc.sh status
```

`svc.sh install sysuhub` 会创建并启用类似下面的 unit：

```text
actions.runner.lisy365-sysu-info-hub.sysu-cloud-prod.service
```

确认它确实以 `sysuhub` 运行、并且开机自启：

```bash
systemctl is-enabled actions.runner.lisy365-sysu-info-hub.sysu-cloud-prod.service
systemctl show -p User --value actions.runner.lisy365-sysu-info-hub.sysu-cloud-prod.service
```

期望输出 `enabled` 和 `sysuhub`。如果 `is-enabled` 不是 `enabled`，补一次
`sudo systemctl enable actions.runner.lisy365-sysu-info-hub.sysu-cloud-prod.service`。
如果 unit 名称因 runner 名不同而变化，用下面的命令查找：

```bash
systemctl list-units 'actions.runner.*' --all --no-pager
```

看日志：

```bash
journalctl -u actions.runner.lisy365-sysu-info-hub.sysu-cloud-prod.service -n 50 --no-pager
```

此时回到 GitHub 的 **Settings → Actions → Runners**，应该能看到 `sysu-cloud-prod`，状态为
**Idle**，标签包含 `self-hosted`、`Linux`、`X64`、`sysu-cloud`。

---

## 6. 配置最小 sudo 权限

工作流需要以 `sysuhub` 身份执行：

```bash
sudo -n systemctl restart sysu-info-hub
sudo -n systemctl status sysu-info-hub --no-pager
```

创建 sudoers drop-in：

```bash
sudo tee /etc/sudoers.d/sysu-info-hub-deploy >/dev/null <<'EOF'
# GitHub Actions runner (sysuhub) may only restart/status this unit.
sysuhub ALL=(root) NOPASSWD: /usr/bin/systemctl restart sysu-info-hub, /usr/bin/systemctl status sysu-info-hub --no-pager
EOF

sudo chmod 440 /etc/sudoers.d/sysu-info-hub-deploy
sudo visudo -cf /etc/sudoers.d/sysu-info-hub-deploy
```

先确认 `systemctl` 的真实路径：

```bash
command -v systemctl
# Ubuntu 22.04 通常是 /usr/bin/systemctl
```

如果输出不是 `/usr/bin/systemctl`，把 sudoers 里的路径改成实际路径。**不要**图省事写成
`sysuhub ALL=(ALL) NOPASSWD: ALL`，也不要放开 `systemctl *`。

验证（会真的重启一次服务）：

```bash
sudo -u sysuhub -H bash -lc 'sudo -n systemctl restart sysu-info-hub'
sudo -u sysuhub -H bash -lc 'sudo -n systemctl status sysu-info-hub --no-pager | tail -n 10'
```

如果报 `sudo: a password is required`，说明 sudoers 文件路径、命令参数或 `systemctl` 路径
和工作流不一致；逐字核对，不要改用更宽的权限绕过。

> 工作流最后一步用 `sudo` 查看状态，是为了能读到 systemd journal 的日志。`sysuhub` 不在
> `systemd-journal` 组里，直接 `systemctl status` 可能只显示 unit 状态、看不到日志。

---

## 7. 触发第一次部署

工作流只监听 **push 到 `main`**。把包含
[`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml) 的改动合并到 `main`（或直接
push 到 `main`）就会触发；在特性分支上改这个文件不会运行。

1. 打开仓库 **Actions** 页，选择 **Deploy production**。
2. 进入最新一次 run，确认每一步：
   - `Check out repository`
   - `Preflight checks`（应打印 `Runner: sysuhub@...`）
   - `Pull origin/main`
   - `Install Python dependencies`
   - `Apply Alembic migrations`
   - `Restart service`
   - `Wait for /health`
   - `Show service status`
3. 在服务器上做同样的验收：

```bash
systemctl status sysu-info-hub --no-pager | tail -n 20
curl -sS http://127.0.0.1:8000/health
```

工作流失败时，先看失败步骤的日志；`Show service status` 即使前面的步骤失败也会执行，会输出
服务状态尾部，方便定位。

> **关于 `actions/checkout@v4`**：GitHub 已于 2026-09-23 从 runner 移除内置 Node 20。工作流按
> 任务要求使用 v4；新 runner 会以 Node 24 兼容模式执行它，通常可用，但日志里可能出现 Node 20
> 弃用警告。若首次运行报 Node 运行时错误，把 `uses` 改成 `actions/checkout@v5`（或 v6）即可。

---

## 8. 日常维护

### 8.1 查看 runner 状态

```bash
systemctl status actions.runner.lisy365-sysu-info-hub.sysu-cloud-prod.service --no-pager
journalctl -u actions.runner.lisy365-sysu-info-hub.sysu-cloud-prod.service -n 100 --no-pager
```

### 8.2 升级 runner

GitHub 会逐步要求较新的 runner 版本。升级时保留 `.runner`、`.credentials` 和 `_work`：

```bash
cd /opt/actions-runner
sudo ./svc.sh stop

# 按第 2 节下载并解压新版本到 /opt/actions-runner
# sudo tar -xzf actions-runner-linux-x64-<NEW_VERSION>.tar.gz -C /opt/actions-runner
sudo chown -R sysuhub:sysuhub /opt/actions-runner

sudo ./svc.sh start
sudo ./svc.sh status
```

不要删除 `.runner` / `.credentials`，否则需要重新注册。

### 8.3 移除 runner

先在 GitHub **Settings → Actions → Runners** 删除对应 runner，或使用页面给出的 remove token：

```bash
cd /opt/actions-runner
sudo ./svc.sh stop
sudo ./svc.sh uninstall
sudo -u sysuhub -H bash -lc 'cd /opt/actions-runner && ./config.sh remove --token "<REMOVE_TOKEN>"'
```

然后删除 sudoers 规则和 runner 目录：

```bash
sudo rm -f /etc/sudoers.d/sysu-info-hub-deploy
# 确认已 remove、且路径确实是 /opt/actions-runner 后再删除
sudo rm -rf /opt/actions-runner
```

### 8.4 磁盘空间

runner 的 `_work` 和 pip 缓存会占用空间。生产机只有 40G，建议定期检查：

```bash
df -h /opt
du -sh /opt/actions-runner/_work /opt/actions-runner/_diag 2>/dev/null
```

不要直接删 `_work` 正在使用的目录；先停 runner，再清理。

---

## 9. 故障排查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 工作流报 `Runner must execute as sysuhub` | runner 以 root 或其他用户运行 | 按本文以 `sysuhub` 重新安装/注册；不要用 root |
| `sudo: a password is required` | sudoers 缺失、路径不对或参数不匹配 | 检查 `/etc/sudoers.d/sysu-info-hub-deploy`，用 `visudo -cf` 校验；确认 `command -v systemctl` |
| `fatal: detected dubious ownership` | `/opt/sysu-info-hub` 不属于当前 runner 用户 | `stat -c '%U:%G' /opt/sysu-info-hub` 应为 `sysuhub:sysuhub`；修 owner，不要给 root 加 `safe.directory` |
| `Permission denied (publickey)` | `sysuhub` 的 Deploy Key / SSH config 不可用 | 以 `sysuhub` 执行 `git fetch --dry-run`；检查 `/home/sysuhub/.ssh/config` 与 key 权限 |
| `alembic: command not found` | 没激活 venv，或不在 `cloud/` 下 | 工作流用 `../.venv/bin/alembic`，工作目录必须是 `/opt/sysu-info-hub/cloud` |
| `curl: (7) Failed to connect` | 服务没起来 | `systemctl status sysu-info-hub`、`journalctl -u sysu-info-hub -n 100` |
| runner 显示 Offline | runner 服务停了，或出站 443 不通 | `svc.sh status`、journal；检查 DNS/代理/安全组出站 |
| `No space left on device` | `_work`、pip 缓存或日志占满磁盘 | `df -h`、`du -sh /opt/actions-runner/*`，停 runner 后清理 |
| `systemctl status` 看不到日志 | `sysuhub` 无 journal 读权限 | 确认工作流用 `sudo -n systemctl status ...`，且 sudoers 包含该命令 |
| `git pull` 卡住不返回 | 认证需要交互 | 工作流已设 `GIT_TERMINAL_PROMPT=0`，应快速失败；检查 Deploy Key |

排查顺序：**runner 服务 → 工作流 preflight → git 认证 → venv/pip → alembic → systemd → `/health`**。

---

## 10. 安全边界（务必遵守）

- **保护 `main`**：要求 PR review、禁止直接 push、限制 bypass 权限。能改 `main` 上的 workflow，
  就能以 `sysuhub` 身份在生产机执行任意命令。
- **不要让 fork PR 的工作流跑在这个 runner 上**。不要新增 `pull_request_target` 且 checkout
  PR 代码的工作流；这类组合会直接把不可信代码放到生产机执行。
- **仓库公开时不要使用生产 self-hosted runner**。GitHub 官方也建议 self-hosted runner 只用于
  私有仓库；如果仓库是公开的，先改私有，或改用隔离的构建机。
- Runner 能读 `/opt/sysu-info-hub/.env`（数据库密码、JWT secret、agent key）和本机数据库。
  把它当作生产主机的一部分来保护。
- Runner 只需要出站 HTTPS（github.com、api.github.com、pypi.org、files.pythonhosted.org 等），
  **不需要**开放任何入站端口。
- 不要让 runner 以 root 运行；sudoers 只保留本文那一条。
- runner 版本要跟进 GitHub 的最低版本要求；长期不升级会无法接收 job。
- 怀疑 runner 凭据泄漏时：GitHub 删除 runner → 删除 `/opt/actions-runner/.credentials` →
  重新注册；必要时轮换 `.env` 中的密钥。

---

## 附：官方文档

- [Adding self-hosted runners](https://docs.github.com/en/actions/hosting-your-own-runners/managing-self-hosted-runners/adding-self-hosted-runners)
- [Configuring the self-hosted runner application as a service](https://docs.github.com/en/actions/hosting-your-own-runners/managing-self-hosted-runners/configuring-the-self-hosted-runner-application-as-a-service)
- [actions/runner releases](https://github.com/actions/runner/releases)
