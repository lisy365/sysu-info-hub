# AGENTS.md — sysu-info-hub 全局开发纪律

本文件适用于整个仓库，所有自动化代理和人类开发者都必须遵守。

## 必须遵守的纪律

1. **每次修改后必须运行 `pytest` 或 `python -m compileall src/` 确认无语法错误**。
   - 云端改动：在 `cloud/` 下运行 `..\.venv\Scripts\python.exe -m pytest`（优先），或 `python -m compileall src/`。
   - 代理端改动：在 `agent/` 下运行对应的测试；若尚无测试，至少运行 `python -m compileall src/`。
   - 安卓端改动：在 `android/` 下跑 `gradlew.bat :app:assembleDebug`（至少编译通过；有纯 JVM 测试时再加 `:app:testDebugUnitTest`）。**构建失败不得声称任务完成。**
   - 测试失败不得声称任务完成。
2. **不要删除或覆盖 `.env` 文件**。
   - 只修改 `.env.example`；本地 `.env` 由开发者按需复制和填写。
   - 需要新增配置项时，先更新 `.env.example`，再在说明中提示开发者手动同步 `.env`。
3. **数据库 schema 变更必须通过 Alembic migration 完成，不要手写 SQL 改表**。
   - 在 `cloud/` 下生成：`alembic revision --autogenerate -m "<change>"`。
   - 检查并手工校正 migration 后再执行：`alembic upgrade head`。
   - 禁止在生产库上直接执行 `ALTER TABLE` / `CREATE TABLE`。
4. **所有新增 API 端点必须有对应的 Pydantic schema 和最小测试**。
   - 请求体和响应体都要有明确的 Pydantic 模型。
   - 最小测试至少覆盖成功路径和一个关键失败路径。
5. **提交前运行 `git diff --stat` 并告诉用户改动了哪些文件**。
   - 同时运行 `git status --short`，确认没有把 `.env`、数据库文件、虚拟环境或密钥提交进仓库。
   - 不得擅自 force-push、history rewrite 或删除远程分支。

## Git 工作流

功能开发和缺陷修复一律走分支 + PR，**禁止直接向 `main` push**。

1. **从最新的 `main` 切分支**：`git switch main && git pull && git switch -c feat/<简短描述>`。
   - 新功能用 `feat/<简短描述>`，缺陷修复用 `fix/<简短描述>`。
   - 描述用小写短横线英文，例如 `feat/ingest-sync-api`、`fix/sync-boundary`。
2. **一个分支只做一件事**：做到可运行的最小变更；不要把未完成的模块或无关改动混进同一个 PR。
3. **提交前必须跑测试**（见纪律第 1 条）。测试失败不得 commit，也不得 push。
4. **commit message 遵循 Conventional Commits**：`feat:`、`fix:`、`chore:`、`docs:` 等，例如
   `feat: add per-client article state sync`、`docs: document branch workflow`。
   - 一个 PR 内可以有多个 commit（例如先 `feat:` 再加 `docs:`），但每个 commit 都要能独立说明意图。
5. **push 后创建 PR，等 GitHub 上 review 合并**：不要直接推 `main`。
   - 同样禁止 force-push、history rewrite 和删除远程分支（见纪律第 5 条）。
6. **接口或行为变更必须同步更新文档**：根目录 `README.md`、`agent/README.md`，以及需要时的 `.env.example`。

## 工程约定

- 云端代码位于 `cloud/src/app/`，按领域组织；领域内使用 `router.py`、`schemas.py`、`models.py`、`service.py` 分层。
- `router.py` 只做 HTTP 协议转换和依赖注入；业务逻辑放在 `service.py`。
- 数据库访问统一使用 SQLAlchemy 2.0 async；禁止在路由中直接写 SQL。
- 时间统一使用 UTC-aware `datetime`；对外时间戳使用 ISO 8601。
- 敏感配置只从环境变量读取，禁止硬编码真实密钥。
- 不要擅自扩大任务范围；需要产品决策或 GitHub 权限时先询问用户。

## 安卓端（android/）

逸仙课表是单仓里的独立 Gradle 工程，**与云端通过 HTTP API 解耦**，两边可以分别构建。

- **构建/验证**：`cd android && .\gradlew.bat :app:assembleDebug`。需要 JDK 17 + Android SDK 35；
  SDK 路径写在 `android/local.properties`（已 gitignore），不要提交。
- **不改动既有功能**：课表、成绩、考试、提醒、小组件等是 App 的既有资产；新增能力优先走「加文件 + 注册表」，
  例如新的小工具入口加在 `app/src/main/java/com/stupidtree/hitax/ui/tools/ToolRegistry.kt`，
  不要顺手重构无关模块。
- **Room 表结构变更**必须升 `AppDatabase` 版本并写 `Migration`（当前 version=2），同时在 `app/schemas/` 留新的 schema JSON。
- **资源文件用编辑工具改，不要用 PowerShell 做文本替换**：本机 PowerShell 会把中文源码写成乱码（HANDOVER 第 13 条）。
- **APK 与签名**：`release/*.apk` 不进 git，走 GitHub Release；`keystore/yixian.jks` 是公开的演示签名，
  不得用于应用商店上架，也不要把新密钥提交进仓库。
- **网络与隐私**：不得把教务 Cookie、NetID、密码上传到云端；云端接口只接受匿名设备令牌。
  新增网络调用一律走 HTTPS（本地开发除外），并复用 `data/source/web/hub/` 里的 `HubRepository` 错误处理。
- **版本号**：发版时同时改 `versionCode` / `versionName`，并在 `android/README.md` 的更新日志里记一笔。

接口或客户端行为变更时，同步更新根 `README.md`、`android/README.md` 与 `.env.example`。

## 生产服务器（阿里云 ECS）

- 主机 `8.138.242.92`，root 登录、仅密钥；完整手册见 [cloud/deploy/SERVER-RUNBOOK.md](cloud/deploy/SERVER-RUNBOOK.md)。
- 统一入口：`scripts\remote.cmd run <本地脚本.sh>` 执行命令，`scripts\remote.cmd put <本地文件> <远端路径>` 上传文件。
  - 本机 PowerShell 为 5.1 且 ExecutionPolicy=Restricted，**不要**用 `.ps1` 远程脚本；本地脚本必须用 LF 换行。
- 私钥与 known_hosts 位于 `.deploy-keys/`（已 gitignore）：**禁止提交、禁止外传、禁止贴进对话**。
- 生产变更纪律：先备份 `.env` 到 `/root/`；只允许 `alembic upgrade head`；改 nginx 前先 `nginx -t`；每次变更后必须验证 `/health` 与相关端点。
- 线上 `/etc` 下的 unit 与站点文件必须与仓库 `cloud/deploy/` 中的源文件保持一致。
- 排查优先只读命令；涉及 sshd、防火墙、安全组的改动必须先询问用户。
