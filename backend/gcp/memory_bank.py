"""
Vertex AI Memory Bank(Agent Engine)による子どもの記憶(recall/log_learning /)。

設計:
- 構造化プロファイル(known_concepts/comprehension 等) … Firestore(確実・クエリしやすい)
- 自然言語の記憶("レモンをさわって『すっぱそう』と言った"等) … 管理型 Memory Bank
 → Gemが会話生成時に想起でき、TVIの"既知に結ぶ"が自然文で効く。

`VertexMemoryBank` は FirestoreMemoryBank を継承し、log/recall に
managed Memory Bank の読み書きを重ねる。Memory Bank呼び出しが失敗しても
構造化側は動く(完走優先)。

NOTE: 管理型 Memory Bank の SDK メソッド名は google-cloud-aiplatform の
バージョンで変わりうる。呼び出しは _mb_write / _mb_search の2箇所に集約し、
インストール版に合わせてここだけ直せばよい。AGENT_ENGINE_ID 未設定なら
セマンティック層はスキップ(Firestoreのみ)。
"""
from __future__ import annotations

from functools import lru_cache

from .. import config
from ..models import Knowledge
from .firestore_store import FirestoreMemoryBank


@lru_cache(maxsize=1)
def _vertex_client():
    import vertexai

    return vertexai.Client(project=config.PROJECT_ID, location=config.LOCATION)


class VertexMemoryBank(FirestoreMemoryBank):
    def __init__(self) -> None:
        super().__init__()
        self._engine = config.AGENT_ENGINE_ID  # projects/.../reasoningEngines/....

    # --- managed Memory Bank 呼び出し(集約点) ---
    def _mb_write(self, child_id: str, fact: str) -> None:
        if not self._engine:
            return
        try:
            client = _vertex_client()
            client.agent_engines.create_memory(
                name=self._engine,
                fact=fact,
                scope={"child_id": child_id},
)
        except Exception as e:  # SDK差異/一時失敗でも構造化側は生かす
            print(f"[memory_bank] managed write skip ({e})")

    def _mb_search(self, child_id: str, query: str, top_k: int = 3) -> list[str]:
        if not self._engine:
            return []
        try:
            client = _vertex_client()
            res = client.agent_engines.retrieve_memories(
                name=self._engine,
                scope={"child_id": child_id},
                similarity_search_params={"search_query": query, "top_k": top_k},
)
            return [m.fact for m in getattr(res, "memories", [])]
        except Exception as e:
            print(f"[memory_bank] managed search skip ({e})")
            return []

    # --- 高レベルI/F(オーバーライド) ---
    def recall(self, child_id: str, concept: str) -> Knowledge:
        k = super().recall(child_id, concept)  # 構造化(known/interest/refs)
        semantic = self._mb_search(child_id, concept)
        if semantic:
            # 自然文の記憶を tactile_refs 相当のヒントとして添える
            k.tactile_refs = list(dict.fromkeys(k.tactile_refs + semantic))
            k.known = True
        return k

    def log(
        self,
        child_id: str,
        concept: str,
        child_response: str | None = None,
        tactile_refs: list[str] | None = None,
        scene: str | None = None,
) -> None:
        super().log(child_id, concept, child_response, tactile_refs, scene)
        refs = "・".join(tactile_refs or [])
        fact = f"{concept} に出会った"
        if refs:
            fact += f"（手ざわり: {refs}）"
        if child_response:
            fact += f"。子どもの反応:「{child_response}」"
        self._mb_write(child_id, fact)
