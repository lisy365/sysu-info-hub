"""End-to-end smoke test for sysu-info-hub.

The test walks the exact flow the Android client uses: register a device, read
the article list with per-device flags, mark read/starred, check the sources
menu and pull the sync endpoint.

Usage (server must already be running):

    # terminal 1
    cd cloud
    ..\\.venv\\Scripts\\uvicorn.exe app.main:app --port 8123 --app-dir src

    # terminal 2
    ..\\.venv\\Scripts\\python.exe scripts\\e2e_smoke.py

Environment:
    HUB_BASE_URL   default http://127.0.0.1:8123
    HUB_API_KEY    default dev-agent-key-change-me (must match AGENT_API_KEYS)
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HUB_BASE_URL", "http://127.0.0.1:8123").rstrip("/")
API_KEY = os.environ.get("HUB_API_KEY", "dev-agent-key-change-me")
# Fresh device ids per run: the script asserts on a clean device state, so it
# must not reuse ids that a previous run already marked read.
RUN = str(int(time.time()))
DEVICE_A = f"e2e-{RUN}-aaaa"
DEVICE_B = f"e2e-{RUN}-bbbb"

checks: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    checks.append((name, condition, detail))
    print(f"{'PASS' if condition else 'FAIL'}  {name}{'' if not detail else '  ' + detail}")


def request(
    method: str,
    path: str,
    *,
    body: dict | None = None,
    token: str | None = None,
    api_key: str | None = None,
) -> tuple[int, dict | list | None]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if api_key:
        req.add_header("X-API-Key", api_key)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            payload = response.read().decode()
            return response.status, json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode()
        return exc.code, json.loads(payload) if payload else None


def main() -> int:
    status, health = request("GET", "/health")
    check("health", status == 200 and health["status"] == "ok", str(health))

    status, token_a = request(
        "POST",
        "/api/v1/auth/device",
        body={"device_id": DEVICE_A, "platform": "android", "app_version": "1.0.7"},
    )
    check("device token issued", status == 200 and bool(token_a["access_token"]))
    access_a = token_a["access_token"]

    status, token_b = request(
        "POST",
        "/api/v1/auth/device",
        body={"device_id": DEVICE_B, "platform": "android", "app_version": "1.0.7"},
    )
    check("second device token", status == 200)
    access_b = token_b["access_token"]

    status, ingested = request(
        "POST",
        "/api/v1/ingest/batch",
        body={
            "entries": [
                {
                    "source_id": "jwb",
                    "external_id": f"e2e-{i}",
                    "title": f"E2E 通知 {i}",
                    "url": f"https://jwb.sysu.edu.cn/e2e/{i}",
                    "summary": "端到端冒烟测试条目",
                    "content": "正文内容" * 20,
                    "category": "notice" if i % 2 == 0 else "exam",
                    "published_at": "2026-12-07T08:00:00+08:00",
                }
                for i in range(3)
            ]
        },
        api_key=API_KEY,
    )
    check("ingest batch", status == 200, str(ingested))

    status, listing_anon = request("GET", "/api/v1/articles?limit=100")
    check("anonymous listing", status == 200 and listing_anon["total"] >= 3)
    anon_item = next(
        (
            item
            for item in listing_anon["items"]
            if str(item.get("external_id", "")).startswith("e2e-")
        ),
        listing_anon["items"][0],
    )
    check("anonymous read flag is null", anon_item["is_read"] is None)

    status, listing_a = request(
        "GET", "/api/v1/articles?limit=100", token=access_a
    )
    item_a = next(a for a in listing_a["items"] if a["id"] == anon_item["id"])
    check("device A sees is_read=False", item_a["is_read"] is False)

    status, state = request(
        "PATCH",
        f"/api/v1/articles/{anon_item['id']}/state",
        body={"is_read": True},
        token=access_a,
    )
    check(
        "mark read",
        status == 200 and state["is_read"] is True and state["is_starred"] is False,
        str(state),
    )

    status, star = request(
        "PATCH",
        f"/api/v1/articles/{anon_item['id']}/state",
        body={"is_starred": True},
        token=access_a,
    )
    check(
        "star keeps read flag",
        status == 200 and star["is_starred"] is True and star["is_read"] is True,
    )

    status, listing_a2 = request(
        "GET", "/api/v1/articles?limit=50", token=access_a
    )
    item_a2 = next(a for a in listing_a2["items"] if a["id"] == anon_item["id"])
    check(
        "device A sees read+star",
        item_a2["is_read"] is True and item_a2["is_starred"] is True,
    )

    status, listing_b = request(
        "GET", "/api/v1/articles?limit=50", token=access_b
    )
    item_b = next(a for a in listing_b["items"] if a["id"] == anon_item["id"])
    check(
        "device B is unaffected",
        item_b["is_read"] is False and item_b["is_starred"] is False,
    )

    status, detail = request(
        "GET", f"/api/v1/articles/{anon_item['id']}", token=access_a
    )
    check("detail with flags", status == 200 and detail["is_read"] is True)

    status, sources = request("GET", "/api/v1/articles/sources")
    check(
        "sources menu",
        status == 200
        and "jwb" in {s["source_id"] for s in sources["sources"]}
        and {"notice", "exam"} <= {c["category"] for c in sources["categories"]},
        str(sources),
    )

    status, exams = request("GET", "/api/v1/articles?category=exam&limit=100")
    check(
        "category filter",
        status == 200
        and exams["total"] >= 1
        and all(item["category"] == "exam" for item in exams["items"]),
    )

    status, changes = request("GET", "/api/v1/sync/changes", token=access_a)
    state_ids = {state["article_id"] for state in changes.get("article_states", [])}
    check(
        "sync with token",
        status == 200
        and changes["client_id"] == DEVICE_A
        and anon_item["id"] in state_ids,
        f"states={len(state_ids)}",
    )

    status, unauthorized = request(
        "PATCH",
        f"/api/v1/articles/{anon_item['id']}/state",
        body={"is_read": False},
    )
    check("state requires token", status == 401)

    status, bad = request("POST", "/api/v1/auth/device", body={"device_id": "bad id"})
    check("invalid device id rejected", status == 422)

    failed = [name for name, ok, _ in checks if not ok]
    print()
    print(f"{len(checks) - len(failed)}/{len(checks)} checks passed")
    if failed:
        print("failed:", ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
