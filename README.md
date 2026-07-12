# みつける

**目の見えない子どもと、世界を「さわって・聞いて・みつける」音声AIエージェント。**

スマホのカメラを"目"のように使い、身のまわりの物をAIが理解して、視覚障害教育の考え方に沿って
「いま何を、どう伝えるか（あるいは、あえて黙るか）」を自分で判断。危険な物は触らせず、
その物ならではの関わり方（扇風機なら風を受ける／鈴なら鳴らして聞く 等）を提案し、
子どもと音声で会話します。保護者は「発見したものごとの会話」をふりかえれます。

> Agentic AI Hackathon with Google Cloud 向け作品。
> 🔗 本番: https://learning-buddy-62186105981.asia-northeast1.run.app

![システムアーキテクチャ](docs/architecture.png)

## 特徴

- **喋りすぎない自律エージェント** — 学びの種がある時だけ話す。壁・床や、すでに教えた物は
  黙ってスキップ。「観測 → 判断 → 発話 or 沈黙」を自分で回す。
- **視覚障害教育の考え方を"雛形"に、教え方も安全判断も毎回 Gemini が推論** — レシピに無い
  どんな物にも応用できる（生き物・熱い物・鋭い物などは触らせない）。
- **その物ならではの多感覚の関わり** — ただ「触ってみよう」で終わらせず、押す・回す・鳴らす・
  めくる・嗅ぐ・風を受ける、など物ごとに安全な関わりを提案。
- **非視覚ファースト** — 柔らかい音声・効果音・振動（触覚）で伝え、画面に頼らない。
  ボタンを探せなくても **「バディ」** と呼べば始まり、**「おしまい」** で止まる（ハンズフリー）。
- **音声で会話** — 見つけた物について、子どもとバディがやりとり（HTTP + TTS のシンプル構成）。
- **間隔反復の復習** — 一度学んだ物は時間をあけて「これ、なんだっけ？」と再会し、定着を確認。
- **保護者ダッシュボード** — 発見したものごとに、子どもとバディの会話を辿れる。

## アーキテクチャ

Google Cloud 上で動く4層構成（全リソース東京リージョン）。

| 層 | 技術 | 役割 |
|---|---|---|
| ① 端末 | React 18 + Vite（PWA） | カメラ（動き検知ゲート）・マイク（VAD）・音声/効果音/触覚 |
| ② コンピュート | Cloud Run（FastAPI / Python 3.12） | Orchestrator ＋ Analysis Agent（脳）／ Action Agent（声）の自律ループ |
| ③ AI | Google Gemini（google-genai SDK） | Flash-Lite=観測・判断 ／ Flash=教え方・会話・安全判断 ／ Flash TTS=音声(Leda) |
| ④ データ・基盤 | Firestore ／ 指導レシピ(ローカルRAG) ／ Secret Manager ／ Cloud Build | 学習履歴・会話・鍵・デプロイ |

- **二段ルーティング**: 高頻度の観測は安価な `gemini-2.5-flash-lite`、必要な時だけ `gemini-2.5-flash` に昇格。
- **指導レシピ（軽量RAG）**: `data/recipes/*.json` を概念名・キーワードで引き、Action Agent に
  「参考例」として渡す（教え方の主軸はプロンプトの雛形＋Geminiの推論）。
- 映像は端末で低解像度に縮小し、サーバは処理後すぐ破棄（プライバシー配慮）。

## 実行の流れ

```
カメラ1枚 → /frame → 観測(Flash-Lite) → 学びの種は？
  ├ 無い / 環境物 / 既知(復習でない)  → 沈黙
  └ ある → 発話生成(Flash: 教え方＋安全判断) → /tts で発話
             → 会話ループ: マイク(VAD) → /converse(Flash) → /tts …（15秒無音 or 終了で次へ）
             → Firestore に記録 → 次の新しい物へ
```

## 動かす

### ローカル開発（ホットリロード）

```bash
pip install -r requirements.txt

# ターミナル1: バックエンド（:8000）
uvicorn backend.main:app --reload

# ターミナル2: フロント（Vite。:8000 へプロキシ → http://localhost:5173）
cd frontend && npm install && npm run dev
```

### 本番同等（ビルドしてバックエンドから配信）

```bash
cd frontend && npm install && npm run build   # → frontend/dist
uvicorn backend.main:app                       # → http://localhost:8000/ が React を配信
```

### 環境変数（`.env` に記載。`.env.example` 参照）

```bash
GEMINI_API_KEY=...              # 本物の Gemini を使う（無いと決定的モックにフォールバック）
GOOGLE_CLOUD_PROJECT=...        # Firestore を使う場合
GOOGLE_CLOUD_LOCATION=asia-northeast1
MEMORY_BACKEND=firestore        # local | firestore
EVENT_BACKEND=firestore         # local | firestore
```

> **カメラ・マイク・音声認識は HTTPS が必須**（localhost以外）。スマホ実機は Cloud Run の
> デプロイ先URL、または `cloudflared` / `ngrok` などのトンネル経由で開く。
> ウェイクワード（「バディ」）は Web Speech API 対応ブラウザ（Android Chrome 等）で有効。iOS Safari は非対応（ボタン操作）。

## デプロイ（Cloud Run）

```bash
gcloud run deploy learning-buddy \
  --source . \
  --project <PROJECT_ID> \
  --region asia-northeast1 \
  --allow-unauthenticated \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=<PROJECT_ID>,GOOGLE_CLOUD_LOCATION=asia-northeast1,MEMORY_BACKEND=firestore,EVENT_BACKEND=firestore" \
  --set-secrets "GEMINI_API_KEY=gemini-api-key:latest"
```

ルートの多段 `Dockerfile`（Vite で frontend をビルド → Python ランタイム）でビルド。
APIキーは Secret Manager、認証は ADC（Cloud Run はサービスアカウントで自動）。

## API

| メソッド | パス | 用途 |
|---|---|---|
| POST | `/frame` | カメラ1枚を送り、観測→判断→発話 or 沈黙を返す |
| POST | `/converse` | 子どもの声(WAV)を受け、聞き取り＋返事を返す（会話ループ） |
| POST | `/tts` | テキストを柔らかい音声(WAV)に合成 |
| GET  | `/api/discoveries/{child_id}` | 発見物ごとの会話スレッド（保護者ダッシュボード） |
| GET  | `/api/dashboard/{child_id}` | プロファイル＋イベントの生データ |
| GET  | `/health` | 推論モード（real/mock）・モデル名 |

## ディレクトリ

```
backend/
  main.py            FastAPI（Cloud Run エントリ）・エンドポイント・SPA配信
  orchestrator.py    観測→判断→発話/沈黙の心臓部（間隔反復・重複除外・環境フィルタ）
  brain.py           Gemini（本物）/ Mock（決定的フォールバック）を同一I/Fで
  agents/            analysis_agent(脳) / action_agent(声=人格・TVIの雛形・安全枠組み)
  converse.py        会話の返事生成（HTTP: 音声→聞き取り＋返事）
  tts.py             Gemini TTS（Leda / 柔らかい話し方）
  tools/             observe / recall / retrieve / reframe / explain / log / notify
  rag/               recipe_loader ＋ 指導レシピのローカル検索（軽量RAG）
  memory/            子ごとの履歴（ローカルJSON）
  eventlog.py        イベント記録（local JSONL / Firestore を切替）
  gcp/firestore_store.py  Firestore（履歴＋イベント）
  models.py          ドメインモデル（pydantic）
data/recipes/        指導レシピJSON（視覚障害教育の"教え方"の例）
frontend/
  src/App.jsx        画面全体の状態管理（探検 / 保護者ビュー）
  src/components/     Header / BuddyStage / CameraView / EventTimeline / GuardianDashboard
  src/useCamera.js   背面カメラ＋動き検知ゲート＋IMU
  src/useConverse.js 会話ループ（VAD→/converse→/tts）
  src/useSpeech.js   発話（/tts → Web Speech フォールバック）
  src/useWakeWord.js ウェイクワード（「バディ」で開始・「おしまい」で停止）
  src/earcon.js      効果音・振動（触覚）
  public/            アプリアイコン（logo）・manifest
docs/architecture.png  システムアーキテクチャ図
```

## 安全境界

- **歩行ナビ・経路指示はしない**（空間は説明・教育まで、移動判断には関与しない）。
- **診断はしない**。
- 確信が持てなければ断定せず、大人へ促す（ハルシネーションで誤概念を教えない）。
- 動く物・熱い物は危ない部分（羽根・刃・熱い面）に触らせず、安全な感覚へ誘導する。
- 映像は低解像度・処理後すぐ破棄。全リソース東京リージョン。
