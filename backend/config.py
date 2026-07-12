"""
アプリ全体の設定。環境変数で本物のGCPサービスに切り替えられる。
MVP方針(完走優先): APIキー等が無ければ自動でローカル/モックに落ちる。
"""
from __future__ import annotations

import os
from pathlib import Path

# --- パス ---
ROOT = Path(__file__).resolve().parent.parent

# リポジトリ直下の .env を読み込む(python-dotenv があれば)。無くても環境変数で動く。
try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ModuleNotFoundError:
    pass
DATA_DIR = ROOT / "data"
RECIPES_DIR = DATA_DIR / "recipes"
STATE_DIR = DATA_DIR / "_state"  # ローカルMemory Bank / Firestoreログの保存先
STATE_DIR.mkdir(parents=True, exist_ok=True)

# --- Gemini / Vertex ---
# GEMINI_API_KEY があれば本物のGeminiを使う。無ければ決定的モックで動く。
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
# Vertex AI経由か(APIキーの代わりにADC + project/locationを使う)
USE_VERTEX = os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() in ("1", "true", "yes")
# APIキー or Vertex のどちらかがあれば本物のGeminiを使う。無ければ決定的モック。
USE_REAL_GEMINI = bool(GEMINI_API_KEY) or USE_VERTEX

# 二段ルーティング: 判断は安いFlash-Lite、教授は昇格してFlash。
MODEL_JUDGE = os.getenv("MODEL_JUDGE", "gemini-2.5-flash-lite")
MODEL_TEACH = os.getenv("MODEL_TEACH", "gemini-2.5-flash")

# 東京リージョン(プライバシー)
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "asia-northeast1")
PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT")

# --- バックエンド選択(差し替え) ---
# local(既定) / firestore / vertex。GCP側は認証(ADC)とリソースIDが要る。
MEMORY_BACKEND = os.getenv("MEMORY_BACKEND", "local")     # local | firestore | memorybank
EVENT_BACKEND = os.getenv("EVENT_BACKEND", "local")       # local | firestore
RAG_BACKEND = os.getenv("RAG_BACKEND", "local")           # local | vertex
LIVE_BACKEND = os.getenv("LIVE_BACKEND", "stub")          # stub | gemini

# Firestore
FIRESTORE_DATABASE = os.getenv("FIRESTORE_DATABASE", "(default)")

# Vertex AI 埋め込み / Vector Search(RAG)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-004")
VECTOR_INDEX_ID = os.getenv("VECTOR_INDEX_ID")                 # MatchingEngineIndex
VECTOR_INDEX_ENDPOINT_ID = os.getenv("VECTOR_INDEX_ENDPOINT_ID")
VECTOR_DEPLOYED_INDEX_ID = os.getenv("VECTOR_DEPLOYED_INDEX_ID")

# Vertex AI Memory Bank(Agent Engine)
AGENT_ENGINE_ID = os.getenv("AGENT_ENGINE_ID")

# Gemini Live API(短い音声会話のみ, 設計要点)
MODEL_LIVE = os.getenv("MODEL_LIVE", "gemini-2.5-flash-native-audio-latest")

# バディの発話音声(Gemini TTS)。柔らかい声＋やさしい話し方。
MODEL_TTS = os.getenv("MODEL_TTS", "gemini-2.5-flash-preview-tts")
TTS_VOICE = os.getenv("TTS_VOICE", "Leda")  # 柔らかめの声
TTS_STYLE = os.getenv(
    "TTS_STYLE",
    "小さな子どもに話しかけるように、やさしく、ゆっくり、柔らかい声で、あたたかく",
)

# --- 挙動チューニング ---
# 判断ゲートのしきい値。observe.confidence がこれ未満ならREFRAME/ESCALATE寄りに。
CONFIDENCE_REFRAME_BELOW = float(os.getenv("CONFIDENCE_REFRAME_BELOW", "0.55"))
CONFIDENCE_TEACH_ABOVE = float(os.getenv("CONFIDENCE_TEACH_ABOVE", "0.75"))
# 既知かつ興味がこれ未満なら黙る
INTEREST_SILENT_BELOW = float(os.getenv("INTEREST_SILENT_BELOW", "0.4"))

# バディの活発さ。lively(デモ向け・よく話す) / calm(仕様どおり・大半は黙る)
CHATTINESS = os.getenv("BUDDY_CHATTINESS", "lively")

# --- 間隔反復(復習) ---
# 一度教えた物は普段は繰り返さないが、一定時間あけて再会したら「復習」として
# 思い出す問いかけをする(定着確認)。間隔は復習回数(times)ごとに伸びる。
# デモでは REVIEW_AFTER_SECONDS を小さく(例: 30)して即座に復習を見せられる。
REVIEW_AFTER_SECONDS = float(os.getenv("REVIEW_AFTER_SECONDS", "21600"))  # 既定6時間
REVIEW_GROWTH = float(os.getenv("REVIEW_GROWTH", "2.0"))                  # 回ごとに×2
REVIEW_MAX_SECONDS = float(os.getenv("REVIEW_MAX_SECONDS", str(7 * 24 * 3600)))  # 上限7日

# デモ対象(デフォルト)
CHILD_DEFAULT_AGE = 6
SCENE_DEFAULT = "kitchen"
