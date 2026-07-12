"""
TVIレシピの検索(retrieve_teaching_strategy /  Vertex AI Vector Search)。

MVPはローカル: 概念名の完全一致 → キーワード重なりスコアのフォールバック。
本番は Vertex AI Vector Search に差し替え(retrieve()のI/Fは維持)。
"""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from .. import config
from ..models import TeachingStrategy
from .recipe_loader import load_recipes, to_strategy


@lru_cache(maxsize=1)
def _vertex():
    from ..gcp.vertex_rag import VertexVectorSearch

    return VertexVectorSearch()


def retrieve(concept: str) -> Optional[TeachingStrategy]:
    """概念に対応するレシピを1件返す(: config.RAG_BACKENDで切替)。"""
    if config.RAG_BACKEND == "vertex":
        return _vertex().retrieve(concept)
    return _retrieve_local(concept)


def _retrieve_local(concept: str) -> Optional[TeachingStrategy]:
    """ローカル: 概念名完全一致 → キーワード重なりのフォールバック。"""
    recipes = load_recipes()
    key = (concept or "").strip().lower()

    # 1) 概念名の完全一致(最優先)
    if key in recipes:
        return to_strategy(recipes[key])

    # 2) キーワード/ラベル/別名の重なりでスコアリング
    best: Optional[dict] = None
    best_score = 0
    for data in recipes.values():
        haystack = [data["concept"], data.get("label_ja", "")]
        haystack += data.get("keywords", [])
        score = sum(1 for h in haystack if h and (key in h.lower() or h.lower() in key))
        if score > best_score:
            best_score, best = score, data

    return to_strategy(best) if best else None
