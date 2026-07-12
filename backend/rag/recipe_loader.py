"""起動時に data/recipes/*.json を読み込む(recipe_loader)。"""
from __future__ import annotations

import json
from functools import lru_cache

from .. import config
from ..models import TeachingStrategy


@lru_cache(maxsize=1)
def load_recipes() -> dict[str, dict]:
    recipes: dict[str, dict] = {}
    for path in sorted(config.RECIPES_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        recipes[data["concept"]] = data
    return recipes


def to_strategy(data: dict) -> TeachingStrategy:
    return TeachingStrategy(
        concept=data["concept"],
        label_ja=data.get("label_ja", ""),
        anchor_objects=data.get("anchor_objects", []),
        part_to_whole=data.get("part_to_whole", []),
        prompts=data.get("prompts", []),
        avoid=data.get("avoid", []),
        related_concepts=data.get("related_concepts", []),
        touchable=data.get("touchable", True),
        is_object=data.get("is_object", True),
)
