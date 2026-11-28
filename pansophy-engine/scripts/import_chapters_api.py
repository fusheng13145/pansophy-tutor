"""按章上传教材 TXT 到本项目后端，使用 indexOnly 只建文本索引。

用于整本教材分批导入：单文件超过后端同步抽图时限时，先完成可检索语料；
图谱重抽由独立任务按章执行，不在此脚本内伪装完成。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx

DEFAULT_DIR = Path(__file__).resolve().parents[1] / "corpus" / "chapters"


def login(client: httpx.Client, base_url: str, username: str, password: str) -> str:
    response = client.post(f"{base_url}/api/v1/auth/login", json={"username": username, "password": password})
    response.raise_for_status()
    payload = response.json()
    token = (payload.get("data") or {}).get("token")
    if not token:
        raise RuntimeError(f"登录失败：{payload}")
    return token


def existing_titles(client: httpx.Client, base_url: str, token: str, course_id: int) -> set[str]:
    response = client.get(
        f"{base_url}/api/v1/documents",
        params={"courseId": course_id, "page": 1, "size": 200},
        headers={"Authorization": f"Bearer {token}"},
    )
    response.raise_for_status()
    records = ((response.json().get("data") or {}).get("records") or [])
    return {str(item.get("title") or "") for item in records}


def upload(client: httpx.Client, base_url: str, token: str, course_id: int, path: Path) -> dict:
    with path.open("rb") as handle:
        response = client.post(
            f"{base_url}/api/v1/documents",
            params={"courseId": course_id, "indexOnly": "true"},
            headers={"Authorization": f"Bearer {token}"},
            files={"file": (path.name, handle, "text/plain")},
        )
    response.raise_for_status()
    return response.json()


def main() -> int:
    parser = argparse.ArgumentParser(description="按章上传教材并仅建索引")
    parser.add_argument("--base-url", default="http://127.0.0.1:8081")
    parser.add_argument("--course-id", type=int, default=1)
    parser.add_argument("--username", default="admin")
    parser.add_argument("--password", default="123456")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--timeout", type=float, default=1800.0)
    args = parser.parse_args()

    files = sorted(args.dir.glob("计算机网络_*.txt"))
    if not files:
        print(f"未找到章节 TXT：{args.dir}", file=sys.stderr)
        return 2
    with httpx.Client(timeout=args.timeout) as client:
        token = login(client, args.base_url, args.username, args.password)
        titles = existing_titles(client, args.base_url, token, args.course_id)
        for path in files:
            title = path.stem
            if title in titles:
                print(f"SKIP\t{path.name}\t已存在", flush=True)
                continue
            print(f"START\t{path.name}", flush=True)
            result = upload(client, args.base_url, token, args.course_id, path)
            data = result.get("data") or {}
            print(
                f"DONE\t{path.name}\tid={data.get('id')}\tstatus={data.get('status')}"
                f"\tchunks={data.get('chunkCount')}",
                flush=True,
            )
            if data.get("status") != "READY":
                print(json.dumps(result, ensure_ascii=False), flush=True)
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
