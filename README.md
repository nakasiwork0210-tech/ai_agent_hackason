# 学習バディ / Learning Buddy

目の見えない・見えにくい子どもの「学びと探検」に寄り添う音声AIバディ。
世界から「いま学べるひとつ」を選んで語りかけ、**大半の時間は黙り**、学びの種があるときだけ話しかける。

> Agentic AI Hackathon with Google Cloud 向け実装。設計仕様は `learning-buddy-spec.md`。

## これは何か（差別化）

- Seeing AI 等 = **生活のための情報アクセス**（速く・全部読み上げる）。
- 本プロダクト = **教育のための学びの伴走**（意図的に答えを渡さず、足場をかけ、待つ）。
- エージェントの必然性 = 「観測 → 判断 →（黙る / 問い返す / 人間に渡す / 教える）」の自律判断。単なる画像キャプションにしない。

## いま動くもの（MVP）

仕様 のコアループを丸ごと実装。**APIキーが無くてもモックで完走**、あれば本物の Gemini を使う（完走優先）。

```
フレーム → observe(安い判断ゲート) → 大半は SILENT
 ↳ 種あり → recall(記憶) → 確信度チェック
 ├ 低い(文字) → REFRAME（向き変更依頼）
 ├ 推測になる → ESCALATE（大人に聞こう）
 └ OK → retrieve(TVIレシピ) → TEACH（1つだけ）→ log
```

ローカル実装と**本物のGCP実装の両方**を同梱し、環境変数で切り替える（差し替え）。

| 仕様のサービス | ローカル実装 | GCP実装（本物） | 切替 |
|---|---|---|---|
| 判断=Flash-Lite / 教授=Flash | `brain.py` Mock | `brain.py` Gemini(API/Vertex) | `GEMINI_API_KEY` or `GOOGLE_GENAI_USE_VERTEXAI` |
| Memory Bank（子の履歴） | JSON `memory/` | `gcp/firestore_store.py` / `gcp/memory_bank.py` | `MEMORY_BACKEND=firestore\|memorybank` |
| Vector Search（TVIレシピRAG） | `rag/vector_search.py` | `gcp/vertex_rag.py` | `RAG_BACKEND=vertex` |
| Firestore（記録） | JSONL `eventlog.py` | `gcp/firestore_store.py` | `EVENT_BACKEND=firestore` |
| Live API（短い音声会話） | `live/session_manager.py` スタブ | `live/gemini_live.py` | `LIVE_BACKEND=gemini` |
| Analysis / Action Agent | `backend/agents/` | （ADK移行は TODO） | — |
| フロント | `frontend/index.html` | React / Flutter | — |

**設計**: どのバックエンドも同じインターフェース。GCP呼び出しが失敗しても
構造化データ側は生き、ループは止まらない（完走優先）。設定は全部 `.env.example` 参照。

## 動かす

### 1) デモ再生（カメラ不要・90秒台本）

```bash
pip install -r requirements.txt      # モックだけなら pydantic のみでも可
python -m demo.run_demo
```

 の受け入れ条件7つ（黙る / まず触る / 前と結びつける / 部分から / reframe / 大人に聞こう / 記録）が一度に流れる。

### 2) サーバ + React フロント

**開発（ホットリロード）:**

```bash
# ターミナル1: バックエンド
uvicorn backend.main:app --reload            # :8000

# ターミナル2: フロント（Vite。:8000 へプロキシ）
cd frontend && npm install && npm run dev     # → http://localhost:5173
```

**本番/デモ（ビルドしてバックエンドから配信）:**

```bash
cd frontend && npm install && npm run build   # → frontend/dist
uvicorn backend.main:app                      # → http://localhost:8000/ が React を配信
```

フロント（`frontend/` = React + Vite、肌色ベースのモバイルファーストUI）:
- **📷 カメラモード**: スマホの背面カメラでまわりを映す。端末側で低解像度JPEGに縮小し、
  **動き検知ゲート**で変化した時だけ2〜3秒ごとに送信。IMUの向きも付与
- **✍️ シミュレーションモード**: カメラが無い環境用。シーンをテキスト/チップで送信＋「デモ全再生」
- バディの発話 / **沈黙**をアニメーションするオーブで表現、行動理由（なぜ今そうしたか）を表示
- やりとりの記録タイムライン ＋ 保護者ダッシュボード（概念ごとの興味メーター）
- Web Speech API で日本語読み上げ

> **スマホ実機でカメラを使うには HTTPS が必須**（localhost以外）。カメラ画像の理解には
> `GEMINI_API_KEY`（または Vertex）が必要（モックはテキストのシーンのみ判断可）。
> 実機テストは Cloud Run デプロイ先URL か、`ngrok`/`cloudflared` 等のトンネル経由で開く。

### 3) 本物の Gemini を使う

```bash
export GEMINI_API_KEY="xxxx"          # これだけで real に切替（brain.py）
python -m demo.run_demo
```

### 4) 本番（GCP）構成に切り替える

```bash
cp .env.example .env        # 使うものだけコメントアウト解除
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT=your-proj GOOGLE_CLOUD_LOCATION=asia-northeast1

# Firestore（記録＋子の履歴）: DB作成後
export MEMORY_BACKEND=firestore EVENT_BACKEND=firestore

# Vertex AI Vector Search（TVIレシピRAG）: 索引作成→レシピ投入
python -m infra.setup_vertex --create      # 索引作成＋デプロイ（数十分）
# → 出力された ID を環境変数へ、その後:
python -m infra.setup_vertex --upsert
export RAG_BACKEND=vertex

# Vertex AI Memory Bank（会話から自然文の記憶を生成/想起）
python -m infra.setup_memory_bank
export AGENT_ENGINE_ID=... MEMORY_BACKEND=memorybank

# Gemini Live API（子との短い音声会話）
export LIVE_BACKEND=gemini GOOGLE_GENAI_USE_VERTEXAI=true
```

各サービスの認証は ADC（ローカルは上記 login、Cloud Run はサービスアカウントで自動）。

## API

| メソッド | パス | 用途 |
|---|---|---|
| POST | `/frame` | 単発フレーム（端末ゲートが変化検知時に叩く） |
| WS | `/ws` | 連続フレーム（実機） / 子の音声応答 |
| GET | `/api/dashboard/{child_id}` | 保護者・TVI向け 記録・履歴 |
| GET | `/health` | 推論モード（real/mock） |

## ディレクトリ

```
backend/
  main.py              FastAPI + WebSocket（Cloud Run エントリ）
  orchestrator.py の心臓部（観測→判断→発話/沈黙→記録）
  brain.py             Gemini（本物）/ Mock（決定的）を同一I/Fで
  agents/              analysis_agent(脳) / action_agent(声) + システムプロンプト
  tools/ の各ツール（observe/recall/retrieve/reframe/explain/log/notify）
  rag/ レシピ読込 + ローカルVector Search
  memory/              Memory Bank（子ごとの履歴・ローカル）
  live/                Live APIセッション管理（短命）+ gemini_live.py（実接続）
  eventlog.py 記録（local JSONL / Firestore を切替）
  gcp/ 本物のGCP実装:
    firestore_store.py   Firestore（履歴＋イベント）
    vertex_rag.py        Vertex AI 埋め込み + Vector Search
    memory_bank.py       Vertex AI Memory Bank（Agent Engine）
data/recipes/          TVIレシピJSON（7概念）← "説明文でなく教え方"を格納
frontend/              React + Vite（肌色ベースのモダンUI）
  src/App.jsx 画面全体の状態管理
  src/components/        Header/BuddyStage/SceneComposer/EventTimeline/Dashboard
  src/styles.css デザインシステム（肌色パレット）
demo/run_demo.py デモ再生
infra/                 Dockerfile / cloudrun.yaml
  setup_vertex.py        Vector Search 索引作成＋レシピupsert
  setup_memory_bank.py   Memory Bank(Agent Engine)作成
```

## 安全境界

- **歩行ナビ・経路指示をしない**。空間は説明・教育まで、移動判断には関与しない。
- **診断をしない**。
- 確信が持てなければ断定せず ESCALATE（大人へ）。ハルシネーションで誤概念を教えない。
- 映像はインメモリ処理・即破棄。東京リージョン。

## 実装状況（実装順序）

- [x] コアループ（観測→判断→発話/沈黙）＋ Gemini(API/Vertex)/Mock 切替
- [x] **Firestore**（履歴＋イベント記録）… `gcp/firestore_store.py`
- [x] **Vertex AI Vector Search**（TVIレシピRAG）… `gcp/vertex_rag.py` + `infra/setup_vertex.py`
- [x] **Vertex AI Memory Bank**（自然文の記憶）… `gcp/memory_bank.py` + `infra/setup_memory_bank.py`
- [x] **Gemini Live API**（短い音声会話の bidi 接続）… `live/gemini_live.py`
- [ ] `brain.GeminiBrain` を **ADK** エージェント＋FunctionTool に載せ替え
- [ ] `frontend` を React/Flutter + Firebase Hosting に（・特別賞）
- [ ] `/ws` を `live/gemini_live.LiveConversation` に接続し音声を往復させる

> GCP実装はインターフェース一致・遅延import・失敗時フォールバック付き。
> `google-cloud-*` 未インストールでもローカルモードは動く。
