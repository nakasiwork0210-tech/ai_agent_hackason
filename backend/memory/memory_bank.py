"""
子どもごとの履歴(Memory Bank)。

MVPはローカルJSON。本番は Vertex AI Memory Bank に差し替え(同じI/F)。
recall_knowledge / log_learning がこれを叩く。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .. import config
from ..models import Knowledge


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _default_profile() -> dict[str, Any]:
    return {
        "known_concepts": {},
        "tactile_vocabulary": [],
        "interests": [],
        "comprehension": {},
        "recent_sessions": [],
        "guardian_notes": [],
    }


class MemoryBank:
    def __init__(self, state_dir: Path | None = None) -> None:
        self._dir = state_dir or config.STATE_DIR
        self._dir.mkdir(parents=True, exist_ok=True)

    def _path(self, child_id: str) -> Path:
        return self._dir / f"memory_{child_id}.json"

    def load(self, child_id: str) -> dict[str, Any]:
        p = self._path(child_id)
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
        return _default_profile()

    def save(self, child_id: str, profile: dict[str, Any]) -> None:
        self._path(child_id).write_text(
            json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8"
)

    # --- ツールが使う高レベルAPI ---
    def recall(self, child_id: str, concept: str) -> Knowledge:
        prof = self.load(child_id)
        entry = prof["known_concepts"].get(concept)
        if not entry:
            return Knowledge(known=False)
        return Knowledge(
            known=True,
            tactile_refs=entry.get("tactile_refs", []),
            last_seen=entry.get("last_seen"),
            interest_level=float(entry.get("interest", 0.0)),
            times=int(entry.get("times", 0)),
)

    def log(
        self,
        child_id: str,
        concept: str,
        child_response: str | None = None,
        tactile_refs: list[str] | None = None,
        scene: str | None = None,
) -> None:
        prof = self.load(child_id)
        kc = prof["known_concepts"]
        entry = kc.get(
            concept,
            {"tactile_refs": [], "interest": 0.5, "times": 0, "first_seen": _now()},
)
        entry["times"] = entry.get("times", 0) + 1
        entry["last_seen"] = _now()
        # 触れられた回数で興味を少し上げる(上限1.0)
        entry["interest"] = min(1.0, entry.get("interest", 0.5) + 0.1)
        for r in tactile_refs or []:
            if r not in entry["tactile_refs"]:
                entry["tactile_refs"].append(r)
            if r not in prof["tactile_vocabulary"]:
                prof["tactile_vocabulary"].append(r)
        kc[concept] = entry

        prof["recent_sessions"].append(
            {"date": _now(), "concepts": [concept], "scene": scene or "unknown"}
)
        prof["recent_sessions"] = prof["recent_sessions"][-20:]
        self.save(child_id, prof)

    def add_guardian_note(self, child_id: str, note: str) -> None:
        prof = self.load(child_id)
        prof["guardian_notes"].append({"date": _now(), "note": note})
        self.save(child_id, prof)


def get_memory_bank():
    """config.MEMORY_BACKEND でローカル/GCPを選ぶ(差し替え)。"""
    backend = config.MEMORY_BACKEND
    if backend == "firestore":
        from ..gcp.firestore_store import FirestoreMemoryBank

        return FirestoreMemoryBank()
    if backend == "memorybank":
        from ..gcp.memory_bank import VertexMemoryBank

        return VertexMemoryBank()
    return MemoryBank()


# シングルトン(既定はローカル)
memory_bank = get_memory_bank()
