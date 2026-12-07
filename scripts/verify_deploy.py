"""Read-mostly verification of a deployed sysu-info-hub.

Unlike ``e2e_smoke.py`` this script never ingests content, so it is safe to run
against production after a deploy. It checks that the new device-token endpoints
exist and that per-device read state works on an existing article.

Usage:

    python scripts/verify_deploy.py
    HUB_BASE_URL=https://hub.example.com python scripts/verify_deploy.py

Exit code 0 means every check passed. A deployment without any articles is not
a failure: the state checks are skipped and reported as SKIP.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HUB_BASE_URL", "http://8.138.242.92").rstrip("/")
DEVICE_ID = f"verify-{int(time.time())}"

results: list[tuple[str, str, str]] = []


def record(name: str, status: str, detail: str = "") -> None:
    results.append((name, status, detail))
    print(f"{status:<4} {name}{'' if not detail else '  ' + detail}")


def request(
    method: str,
    path: str,
    *,
    body: dict | None = None,
    token: str | None = None,
) -> tuple[int, dict | list | None]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            payload = response.read().decode()
            return response.status, json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode()
        try:
            parsed = json.loads(payload) if payload else None
        except json.JSONDecodeError:
            parsed = None
        return exc.code, parsed


def main() -> int:
    print(f"target: {BASE}\n")

    status, health = request("GET", "/health")
    if status == 200 and isinstance(health, dict) and health.get("status") == "ok":
        record("health", "PASS", f"version={health.get('version')}")
    else:
        record("health", "FAIL", f"status={status} body={health}")

    status, sources = request("GET", "/api/v1/articles/sources")
    if status == 200 and isinstance(sources, dict) and "sources" in sources:
        record(
            "sources endpoint",
            "PASS",
            f"{len(sources['sources'])} sources / {len(sources['categories'])} categories",
        )
    else:
        record(
            "sources endpoint",
            "FAIL",
            f"status={status} (a pre-0003 deployment answers 422 here)",
        )

    status, listing = request("GET", "/api/v1/articles?limit=1")
    total = listing.get("total") if isinstance(listing, dict) else None
    if status == 200:
        record("anonymous article list", "PASS", f"total={total}")
    else:
        record("anonymous article list", "FAIL", f"status={status}")

    status, token_body = request(
        "POST",
        "/api/v1/auth/device",
        body={"device_id": DEVICE_ID, "platform": "verify", "app_version": "script"},
    )
    token = token_body.get("access_token") if isinstance(token_body, dict) else None
    if status == 200 and token:
        record("device registration", "PASS", f"device={DEVICE_ID}")
    else:
        record("device registration", "FAIL", f"status={status} body={token_body}")

    if not token:
        return report()

    status, listing_auth = request("GET", "/api/v1/articles?limit=1", token=token)
    item = None
    if status == 200 and isinstance(listing_auth, dict) and listing_auth.get("items"):
        item = listing_auth["items"][0]
        if item.get("is_read") is None:
            record("authenticated list carries state", "FAIL", "is_read is null")
        else:
            record("authenticated list carries state", "PASS", f"is_read={item['is_read']}")

    if item is None:
        record("per-device state", "SKIP", "no article exists yet")
        return report()

    status, state = request(
        "PATCH",
        f"/api/v1/articles/{item['id']}/state",
        body={"is_read": True},
        token=token,
    )
    if status == 200 and isinstance(state, dict) and state.get("is_read") is True:
        record("mark read", "PASS", f"article={item['id']}")
    else:
        record("mark read", "FAIL", f"status={status} body={state}")

    status, detail = request("GET", f"/api/v1/articles/{item['id']}", token=token)
    if status == 200 and isinstance(detail, dict) and detail.get("is_read") is True:
        record("detail reflects read flag", "PASS")
    else:
        record("detail reflects read flag", "FAIL", f"status={status}")

    status, sync = request("GET", "/api/v1/sync/changes", token=token)
    if status == 200 and isinstance(sync, dict) and sync.get("client_id") == DEVICE_ID:
        record(
            "sync accepts device token",
            "PASS",
            f"articles={len(sync.get('articles', []))} states={len(sync.get('article_states', []))}",
        )
    else:
        record("sync accepts device token", "FAIL", f"status={status}")

    return report()


def report() -> int:
    failed = [name for name, state, _ in results if state == "FAIL"]
    skipped = [name for name, state, _ in results if state == "SKIP"]
    passed = [name for name, state, _ in results if state == "PASS"]
    print()
    print(f"{len(passed)} passed, {len(skipped)} skipped, {len(failed)} failed")
    if failed:
        print("failed:", ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
