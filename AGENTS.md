# AGENTS.md — sysu-info-hub 全局开发纪律

本文件适用于整个仓库，所有自动化代理和人类开发者都必须遵守。

## 必须遵守的纪律

1. **每次修改后必须运行 `pytest` 或 `python -m compileall src/` 确认无语法错误**。
   - 云端改动：在 `cloud/` 下运行 `..\.venv\Scripts\python.exe -m pytest`（优先），或 `python -m compileall src/`。
   - 代理端改动：在 `agent/` 下运行对应的测试；若尚无测试，至少运行 `python -m compileall src/`。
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

## 工程约定

- 云端代码位于 `cloud/src/app/`，按领域组织；领域内使用 `router.py`、`schemas.py`、`models.py`、`service.py` 分层。
- `router.py` 只做 HTTP 协议转换和依赖注入；业务逻辑放在 `service.py`。
- 数据库访问统一使用 SQLAlchemy 2.0 async；禁止在路由中直接写 SQL。
- 时间统一使用 UTC-aware `datetime`；对外时间戳使用 ISO 8601。
- 敏感配置只从环境变量读取，禁止硬编码真实密钥。
- 不要擅自扩大任务范围；需要产品决策或 GitHub 权限时先询问用户。
