# agent/ — 校园信息采集代理

运行在中山大学校园网 Windows 主机上的采集代理：按固定间隔抓取信息源，把标准化后的条目通过 `POST` 上报到 cloud。

当前阶段所有 collector 都读取 `fixtures/` 下的**静态快照**，不访问真实网络。这样解析逻辑可以在离线环境下开发和验证，后续替换成真实抓取时只需改动各 collector 的 `collect()`，`parse()` 保持不变。

## 目录结构

```text
agent/
├── run.py                  # 入口：读配置、调度采集、上报、--once
├── config.yaml             # 运行配置（云端地址、API Key、间隔、采集源）
├── sync_client.py          # 上报客户端：X-API-Key、分批、错误处理
├── requirements.txt
├── collectors/
│   ├── __init__.py         # 采集器注册表
│   ├── common.py           # 时区、分类推断、日期解析、字段组装
│   ├── campus_notice.py    # 学院通知列表页（HTML）
│   └── wechat_rss.py       # 公众号 RSS（XML）
└── fixtures/
    ├── campus_notice.html  # mock 通知列表页
    └── wechat_rss.xml      # mock RSS feed
```

## Windows 快速开始

在 `agent/` 目录下执行：

```powershell
cd C:\dshproject\sysu-info\agent

# 1. 创建虚拟环境（Python 3.10+，推荐 3.12）
python -m venv .venv

# 2. 激活虚拟环境
.\.venv\Scripts\Activate.ps1
#    若 PowerShell 报 “禁止运行脚本”，先执行一次：
#    Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
#    或在 cmd 里改用：.venv\Scripts\activate.bat

# 3. 安装依赖
python -m pip install --upgrade pip
pip install -r requirements.txt

# 4. 只跑一轮，验证采集和上报
python run.py --once
```

想确认真的发到了云端，先把服务跑起来（另开一个终端，在仓库根目录）：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir cloud/src
# 或者用 docker compose up
```

云端默认接受 `dev-agent-key-change-me`（见 `.env.example` 的 `AGENT_API_KEYS`），
与 `config.yaml` 里的 `api_key` 一致，因此本地开箱即通。

### 常驻运行

```powershell
python run.py
```

按 `interval_minutes` 无限循环，`Ctrl+C` 退出。每轮结束会打印
`cycle done; sleeping ...`，可以用 `Get-Date` 对照确认节奏。

注册成 Windows 计划任务（可选）：

```powershell
schtasks /create /tn "sysu-info-agent" /tr "C:\dshproject\sysu-info\agent\.venv\Scripts\python.exe C:\dshproject\sysu-info\agent\run.py" /sc minute /mo 30
```

> 注意：计划任务与 `run.py` 自身的循环只需二选一。用计划任务时建议改成
> `run.py --once`，避免多个常驻进程并存。

### 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 本轮完成（包括“没有新条目”的情况） |
| `1` | `--once` 模式下上报失败（采集成功但云端不可达/被拒绝） |
| `2` | `config.yaml` 缺失或校验不通过 |

## 配置说明（`config.yaml`）

| 键 | 必填 | 说明 |
| --- | --- | --- |
| `cloud_base_url` | 是 | 云端根地址，必须以 `http://` 或 `https://` 开头 |
| `api_key` | 是 | 云端 `AGENT_API_KEYS` 中的某一项，作为 `X-API-Key` 发送 |
| `interval_minutes` | 是 | 轮询间隔（分钟），支持小数；`0.5` 即 30 秒 |
| `ingest_path` | 否 | 默认 `/api/v1/ingest/batch`，云端路由改名时改这里 |
| `sources` | 是 | 采集源列表，至少要有一个 `enabled: true` |

每个 `sources` 条目：

| 键 | 必填 | 说明 |
| --- | --- | --- |
| `id` | 是 | 成为条目的 `source_id`；须匹配 `^[A-Za-z0-9][A-Za-z0-9._:-]*$`，≤64 字符 |
| `name` | 否 | 仅用于日志，默认等于 `id` |
| `collector` | 是 | `campus_notice` 或 `wechat_rss` |
| `enabled` | 否 | 默认 `true`；设为 `false` 即可临时停用某个源 |
| `options` | 否 | 传给 collector 的参数字典 |

`id` 一旦上线就**不要改**：云端用 `(source_id, external_id)` 做幂等去重，改了会导致历史条目无法匹配、重复入库。

相对路径（如 `fixtures/campus_notice.html`）一律相对 `config.yaml` 所在目录解析，所以从任意工作目录启动都能跑。

## 与云端的数据契约

上报体严格对应 `cloud/src/app/ingest/schemas.py` 的 `IngestBatchRequest`：

```json
{
  "entries": [
    {
      "source_id": "campus-notice",
      "external_id": "info/1042/11234.htm",
      "title": "关于2026-2027学年第二学期选课工作的通知",
      "url": "https://cse.sysu.edu.cn/info/1042/11234.htm",
      "published_at": "2026-11-27T16:00:00+00:00",
      "summary": null,
      "category": "课表"
    }
  ]
}
```

几个必须遵守的约束（代理侧已在 `collectors/common.py` 统一处理）：

- **`published_at` 必须是带时区的 ISO 8601**。云端用 `AwareDatetime` 校验，裸日期会被 422 拒绝。采集器把日期按中国标准时间（固定 `+08:00`）解释后转成 UTC 输出。
- **`title` 最长 512、`external_id` 最长 255、`category` 最长 64**，超出会被截断。
- **每批最多 500 条**，`sync_client.post_batch` 会自动分批。
- **`entries` 不能为空**，本轮没有条目时代理会跳过上报而不是发空包。
- 云端 schema 是 `extra="forbid"`，多一个字段就 422。字段拼装集中在 `collectors/common.build_entry()`。

`category` 取值限定为五类：`竞赛` / `考试` / `志愿` / `课表` / `通用`。源页面若自带分类（HTML 的 `data-category`、RSS 的 `<category>`）优先使用，否则按关键词推断，推断不出就是 `通用`。

## 故障处理

- **单个采集器失败不影响本轮其他采集器**：异常被捕获并记日志，计入 `sources failed this cycle`。
- **上报失败不退出**：常驻模式下打印 `upload failed, will retry next cycle`，下个周期继续；`--once` 模式则返回退出码 `1`，方便脚本判断。
- 云端 `ON CONFLICT DO NOTHING` 保证重试安全，重复上报只会增加 `skipped` 计数。

## 新增一个采集源

1. 在 `collectors/` 下新建模块，暴露两个函数：

   ```python
   def parse(text: str, *, source_id: str, base_url: str = "") -> list[dict]:
       ...  # 纯函数：文本进，条目出

   def collect(options: dict, *, source_id: str, base_dir: Path) -> list[dict]:
       ...  # 读文件 / 发请求，然后调用 parse
   ```

2. 用 `collectors.common.build_entry()` 组装条目，交给它处理截断和字段集合。
3. 在 `collectors/__init__.py` 的 `COLLECTORS` 里注册名字。
4. 在 `config.yaml` 的 `sources` 里加一项。

## 当前限制

- 所有数据来自 `fixtures/` 静态快照，**尚未访问真实站点**，也没有登录态、限速和反爬处理。
- 没有本地持久化队列：进程重启后不会补发上一次失败的数据，依赖下一轮重新采集 + 云端幂等去重兜底。
- 依赖固定 `+08:00` 时区偏移（中国自 1991 年起无夏令时），若将来接入其他时区的源需改成 `zoneinfo` + `tzdata`。
- `config.yaml` 含明文 `api_key`，仅适用于单机校园网部署；不要把真实密钥提交进仓库。
