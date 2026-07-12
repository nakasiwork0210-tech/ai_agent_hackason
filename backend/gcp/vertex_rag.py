"""
Vertex AI Vector Search による TVIレシピRAG(retrieve_teaching_strategy /)。

- 埋め込み: text-embedding-004(Vertex)。
- 索引: Matching Engine(MatchingEngineIndex + IndexEndpoint)。
- クエリ: observe が出した概念名/物体名を埋め込み、近傍のレシピを引く。

datapoint_id にはレシピの `concept` を使う。近傍検索でconceptを得て、
ローカルの recipe_loader から本文(part_to_whole 等)を読む(本文はStorage/ローカルどちらでも可)。
本番: 本文も payload/Cloud Storage に置ける。

セットアップ(索引作成・upsert)は infra/setup_vertex.py 参照。
"""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from .. import config
from ..models import TeachingStrategy
from ..rag.recipe_loader import load_recipes, to_strategy


@lru_cache(maxsize=1)
def _embedder():
    from vertexai.language_models import TextEmbeddingModel

    import vertexai

    vertexai.init(project=config.PROJECT_ID, location=config.LOCATION)
    return TextEmbeddingModel.from_pretrained(config.EMBEDDING_MODEL)


def embed(text: str) -> list[float]:
    """1テキスト → 埋め込みベクトル。レシピupsertとクエリで共用。"""
    from vertexai.language_models import TextEmbeddingInput

    emb = _embedder().get_embeddings(
        [TextEmbeddingInput(text=text, task_type="RETRIEVAL_QUERY")]
)
    return emb[0].values


def embed_document(text: str) -> list[float]:
    from vertexai.language_models import TextEmbeddingInput

    emb = _embedder().get_embeddings(
        [TextEmbeddingInput(text=text, task_type="RETRIEVAL_DOCUMENT")]
)
    return emb[0].values


@lru_cache(maxsize=1)
def _endpoint():
    from google.cloud import aiplatform

    aiplatform.init(project=config.PROJECT_ID, location=config.LOCATION)
    return aiplatform.MatchingEngineIndexEndpoint(config.VECTOR_INDEX_ENDPOINT_ID)


class VertexVectorSearch:
    """retrieve(concept) を Vector Search で解決する。I/Fはローカル版と同じ。"""

    def retrieve(self, concept: str) -> Optional[TeachingStrategy]:
        recipes = load_recipes()
        key = (concept or "").strip().lower()

        # 概念名の完全一致は即返す(検索コスト節約,)
        if key in recipes:
            return to_strategy(recipes[key])

        try:
            vec = embed(concept)
            neighbors = _endpoint().find_neighbors(
                deployed_index_id=config.VECTOR_DEPLOYED_INDEX_ID,
                queries=[vec],
                num_neighbors=1,
)
            if neighbors and neighbors[0]:
                top_id = neighbors[0][0].id  # datapoint_id = concept
                data = recipes.get(top_id)
                if data:
                    return to_strategy(data)
        except Exception as e:
            print(f"[vertex_rag] find_neighbors失敗({e}) → ローカル検索へフォールバック")

        # フォールバック(ローカルのキーワード検索)
        from ..rag.vector_search import _retrieve_local

        return _retrieve_local(concept)
