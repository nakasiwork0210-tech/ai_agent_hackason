"""
Vertex AI Memory Bank(Agent Engine)の作成(記憶 /)。

実行(要 ADC + 課金プロジェクト):
  export GOOGLE_CLOUD_PROJECT=your-proj
  export GOOGLE_CLOUD_LOCATION=asia-northeast1
  python -m infra.setup_memory_bank

出力された Agent Engine の resource name を環境変数に:
  AGENT_ENGINE_ID=projects/.../locations/.../reasoningEngines/....
  MEMORY_BACKEND=memorybank

NOTE: Memory Bank は Agent Engine の一機能。SDKメソッド名は
google-cloud-aiplatform のバージョンで変わりうるため、失敗したら
`pip show google-cloud-aiplatform` のバージョンに合わせて調整すること。
Firestore側(構造化プロファイル)は MEMORY_BACKEND=firestore だけでも動く。
"""
from __future__ import annotations

from backend import config


def main() -> None:
    import vertexai

    client = vertexai.Client(project=config.PROJECT_ID, location=config.LOCATION)
    # Memory Bank を持つ Agent Engine を作成(スコープ=child_id で分離)
    engine = client.agent_engines.create(
        config={
            "display_name": "learning-buddy-memory",
            "context_spec": {
                "memory_bank_config": {
                    # 会話から自動で記憶を生成/統合する
                    "generation_config": {"model": config.MODEL_TEACH},
                    "similarity_search_config": {"embedding_model": config.EMBEDDING_MODEL},
                }
            },
        }
)
    print("Agent Engine 作成:", getattr(engine, "resource_name", engine))
    print("\n環境変数に設定:")
    print(f"  AGENT_ENGINE_ID={getattr(engine, 'resource_name', '<resource_name>')}")
    print("  MEMORY_BACKEND=memorybank")


if __name__ == "__main__":
    main()
