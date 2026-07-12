"""
指導レシピ(視覚障害教育の考え方)の検索 = 軽量RAG。

ローカルの recipe JSON を、概念名の完全一致 → キーワード/ラベル重なりスコアで引く。
retrieve() が Action Agent に「参考例(あれば)」を渡す。
"""
from __future__ import annotations

from typing import Optional

from ..models import TeachingStrategy
from .recipe_loader import load_recipes, to_strategy


def retrieve(concept: str) -> Optional[TeachingStrategy]:
    """概念に対応するレシピを1件返す(ローカルRAG)。"""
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
