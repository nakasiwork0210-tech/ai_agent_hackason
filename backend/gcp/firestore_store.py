"""
Firestore バックエンド(データ層 /  DB=Firestore / ダッシュボード)。

- FirestoreMemoryBank: 子ごとの履歴プロファイルを Firestore に永続化。
 ローカル版 `memory.memory_bank.MemoryBank` と同じI/F(load/save/recall/log/…)。
- FirestoreEventLog: イベントを子のサブコレクションに追記。

構成:
  children/{child_id} … プロファイル(known_concepts 等)
  children/{child_id}/events/{auto_id} … reframe/learning/teach/silent/guardian

認証は ADC(Application Default Credentials)。ローカルは `gcloud auth application-default login`、
Cloud Run はサービスアカウントで自動。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .. import config
from ..models import Knowledge


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _default_profile() -> dict:
    # 循環importを避けるため遅延import(初期プロファイル形を共用)
    from ..memory.memory_bank import _default_profile as _fn

    return _fn()


def _client():
    from google.cloud import firestore  # 遅延import

    return firestore.Client(
        project=config.PROJECT_ID, database=config.FIRESTORE_DATABASE
)


class FirestoreMemoryBank:
    """ のプロファイルを Firestore ドキュメントとして持つ。"""

    def __init__(self) -> None:
        self._db = _client()
        self._col = self._db.collection("children")

    def _doc(self, child_id: str):
        return self._col.document(child_id)

    def load(self, child_id: str) -> dict[str, Any]:
        snap = self._doc(child_id).get()
        if snap.exists:
            return snap.to_dict() or _default_profile()
        return _default_profile()

    def save(self, child_id: str, profile: dict[str, Any]) -> None:
        self._doc(child_id).set(profile)

    def recall(self, child_id: str, concept: str) -> Knowledge:
        prof = self.load(child_id)
        entry = prof.get("known_concepts", {}).get(concept)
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
        # 競合を避けるためトランザクションで read-modify-write
        from google.cloud import firestore

        ref = self._doc(child_id)

        @firestore.transactional
        def _tx(tx):
            snap = ref.get(transaction=tx)
            prof = snap.to_dict() if snap.exists else _default_profile()
            kc = prof.setdefault("known_concepts", {})
            entry = kc.get(
                concept,
                {"tactile_refs": [], "interest": 0.5, "times": 0, "first_seen": _now()},
)
            entry["times"] = entry.get("times", 0) + 1
            entry["last_seen"] = _now()
            entry["interest"] = min(1.0, entry.get("interest", 0.5) + 0.1)
            vocab = prof.setdefault("tactile_vocabulary", [])
            for r in tactile_refs or []:
                if r not in entry["tactile_refs"]:
                    entry["tactile_refs"].append(r)
                if r not in vocab:
                    vocab.append(r)
            kc[concept] = entry
            sessions = prof.setdefault("recent_sessions", [])
            sessions.append(
                {"date": _now(), "concepts": [concept], "scene": scene or "unknown"}
)
            prof["recent_sessions"] = sessions[-20:]
            tx.set(ref, prof)

        _tx(self._db.transaction())

    def add_guardian_note(self, child_id: str, note: str) -> None:
        from google.cloud import firestore

        self._doc(child_id).update(
            {"guardian_notes": firestore.ArrayUnion([{"date": _now(), "note": note}])}
)


class FirestoreEventLog:
    """イベントを children/{id}/events に追記。ダッシュボードが読む。"""

    def __init__(self) -> None:
        self._db = _client()

    def record(self, event_type: str, child_id: str, payload: dict) -> None:
        row = {"ts": _now(), "type": event_type, "child_id": child_id, **payload}
        self._db.collection("children").document(child_id).collection("events").add(row)

    def read_all(self, child_id: str | None = None, limit: int = 200) -> list[dict]:
        from google.cloud import firestore

        if child_id:
            q = (
                self._db.collection("children")
                .document(child_id)
                .collection("events")
                .order_by("ts", direction=firestore.Query.DESCENDING)
                .limit(limit)
)
            rows = [d.to_dict() for d in q.stream()]
            return list(reversed(rows))
        # 全子ども横断(collection group)
        q = (
            self._db.collection_group("events")
            .order_by("ts", direction=firestore.Query.DESCENDING)
            .limit(limit)
)
        return list(reversed([d.to_dict() for d in q.stream()]))
