# agent/ — 校园网采集代理（预留）

本目录预留给运行在中山大学校园网 Windows 主机上的采集代理。当前阶段只建立边界，尚未实现采集逻辑。

## 职责边界

- 只负责在校园网内访问信息源（教务、通知、图书馆等），做登录态维护、反爬限速和原始数据抽取。
- 通过 `POST /api/v1/ingest/articles` 将标准化后的条目上报到 cloud，并携带 `X-API-Key`。
- 通过 `GET /api/v1/sync/changes` 做补偿校验（可选），避免本地队列丢失。
- 不直接访问云端数据库；不持有云端 JWT 密钥。

## 计划结构（待实现）

```text
agent/
├── src/agent/
│   ├── collectors/       # 各信息源采集器
│   ├── models.py         # 上报数据的本地模型
│   ├── uploader.py       # 带重试和幂等键的上报客户端
│   └── main.py           # Windows 计划任务 / 常驻循环入口
├── tests/
└── requirements.txt
```

在上报端重试时，必须复用同一个 `(source_id, external_id)`，云端会据此幂等去重。
