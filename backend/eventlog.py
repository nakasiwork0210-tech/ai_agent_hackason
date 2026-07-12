"""
イベント記録(データ層 Firestore /)。

config.EVENT_BACKEND で local(JSONL) / firestore を選ぶ(差し替え)。
公開I/F(record/read_all)は変えず、内部でバックエンドに委譲する。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from . import config

_LOG = config.STATE_DIR / "events.jsonl"


class LocalEventLog:
    """ローカルJSONL(追記)。ダッシュボードがこれを読む。"""

    def record(self, event_type: str, child_id: str, payload: dict) -> None:
        row = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "type": event_type,
            "child_id": child_id,
            **payload,
        }
        with _LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def read_all(self, child_id: str | None = None, limit: int = 200) -> list[dict]:
        if not _LOG.exists():
            return []
        rows = [
            json.loads(line)
            for line in _LOG.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if child_id:
            rows = [r for r in rows if r.get("child_id") == child_id]
        return rows[-limit:]


def _make_backend():
    if config.EVENT_BACKEND == "firestore":
        from .gcp.firestore_store import FirestoreEventLog

        return FirestoreEventLog()
    return LocalEventLog()


_backend = _make_backend()


def record(event_type: str, child_id: str, payload: dict) -> None:
    _backend.record(event_type, child_id, payload)


def read_all(child_id: str | None = None, limit: int = 200) -> list[dict]:
    return _backend.read_all(child_id, limit)
