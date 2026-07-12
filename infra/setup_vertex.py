"""
Vertex AI Vector Search セットアップ(RAG /)。

やること:
  1) data/recipes/*.json を text-embedding-004 で埋め込む(datapoint_id = concept)
  2) Streaming更新の Matching Engine Index を作成 → デプロイ
  3) レシピを upsert

実行(要 ADC + 課金プロジェクト):
  export GOOGLE_CLOUD_PROJECT=your-proj
  export GOOGLE_CLOUD_LOCATION=asia-northeast1
  python -m infra.setup_vertex --create        # 索引作成+デプロイ(数十分かかる)
  python -m infra.setup_vertex --upsert         # レシピをupsert

作成後、表示される ID を環境変数に設定:
  VECTOR_INDEX_ID / VECTOR_INDEX_ENDPOINT_ID / VECTOR_DEPLOYED_INDEX_ID
  RAG_BACKEND=vertex
"""
from __future__ import annotations

import argparse

from backend import config
from backend.gcp.vertex_rag import embed_document
from backend.rag.recipe_loader import load_recipes


def _recipe_text(data: dict) -> str:
    """埋め込み対象テキスト。概念名+別名+足場かけ手順(検索の当たりを良くする)。"""
    parts = [data.get("label_ja", ""), data["concept"]]
    parts += data.get("keywords", [])
    parts += data.get("anchor_objects", [])
    parts += data.get("part_to_whole", [])
    return " / ".join(p for p in parts if p)


def create_index() -> None:
    from google.cloud import aiplatform

    aiplatform.init(project=config.PROJECT_ID, location=config.LOCATION)

    # 次元は text-embedding-004 = 768
    index = aiplatform.MatchingEngineIndex.create_tree_ah_index(
        display_name="tvi-recipes",
        dimensions=768,
        approximate_neighbors_count=5,
        distance_measure_type="DOT_PRODUCT_DISTANCE",
        index_update_method="STREAM_UPDATE",  # 少数レシピはStreamingが手軽
)
    print("Index:", index.resource_name)

    endpoint = aiplatform.MatchingEngineIndexEndpoint.create(
        display_name="tvi-recipes-endpoint",
        public_endpoint_enabled=True,
)
    endpoint.deploy_index(index=index, deployed_index_id="tvi_recipes_v1")
    print("Endpoint:", endpoint.resource_name)
    print("\n次を環境変数に設定してください:")
    print(f"  VECTOR_INDEX_ID={index.name}")
    print(f"  VECTOR_INDEX_ENDPOINT_ID={endpoint.name}")
    print("  VECTOR_DEPLOYED_INDEX_ID=tvi_recipes_v1")
    print("  RAG_BACKEND=vertex")


def upsert() -> None:
    from google.cloud import aiplatform

    aiplatform.init(project=config.PROJECT_ID, location=config.LOCATION)
    index = aiplatform.MatchingEngineIndex(config.VECTOR_INDEX_ID)

    datapoints = []
    for concept, data in load_recipes().items():
        vec = embed_document(_recipe_text(data))
        datapoints.append({"datapoint_id": concept, "feature_vector": vec})
        print(f"  embedded: {concept} ({len(vec)}d)")

    index.upsert_datapoints(datapoints=datapoints)
    print(f"upsert 完了: {len(datapoints)} レシピ")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true", help="索引作成+デプロイ")
    ap.add_argument("--upsert", action="store_true", help="レシピをupsert")
    args = ap.parse_args()
    if args.create:
        create_index()
    if args.upsert:
        upsert()
    if not (args.create or args.upsert):
        ap.print_help()
