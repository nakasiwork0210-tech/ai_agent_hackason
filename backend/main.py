"""
Cloud Run エントリ(コンピューティング層 /  main.py)。
FastAPI + WebSocket。フロントのカメラ/マイク/スピーカーと繋がる。
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config, eventlog
from .memory.memory_bank import memory_bank
from .models import Frame
from .orchestrator import Orchestrator

app = FastAPI(title="学習バディ / Learning Buddy")
orch = Orchestrator()


@app.middleware("http")
async def no_cache_html(request, call_next):
    """HTML(=index)はキャッシュさせない。スマホが古いUIを掴み続ける事故を防ぐ。
    JS/CSSはハッシュ付きファイル名なのでキャッシュされても問題ない。"""
    response = await call_next(request)
    ctype = response.headers.get("content-type", "")
    if "text/html" in ctype:
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    return response

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@app.get("/health")
def health() -> dict:
    return {
        "ok": True,
        "gemini": "real" if config.USE_REAL_GEMINI else "mock",
        "model_judge": config.MODEL_JUDGE,
        "model_teach": config.MODEL_TEACH,
        "tts": config.USE_REAL_GEMINI,  # 柔らかいGemini音声が使えるか
    }


# --- バディの発話音声(Gemini TTS)。柔らかい声で合成して返す ---
class TTSRequest(BaseModel):
    text: str


@app.post("/tts")
def tts(req: TTSRequest) -> Response:
    if not config.USE_REAL_GEMINI or not req.text.strip():
        return Response(status_code=204)  # フロントはブラウザTTSにフォールバック
    try:
        from .tts import synthesize

        wav = synthesize(req.text)
        return Response(content=wav, media_type="audio/wav")
    except Exception as e:
        print(f"[tts] 合成失敗({e}) → フォールバック")
        return Response(status_code=204)


# --- 単発フレーム(HTTP)。端末ゲートが変化検知時に叩く ---
@app.post("/frame")
def post_frame(frame: Frame) -> JSONResponse:
    resp = orch.process_frame(frame)
    return JSONResponse(resp.model_dump())


# --- 連続フレーム(WebSocket)。実機はこちら ---
@app.websocket("/ws")
async def ws(sock: WebSocket) -> None:
    await sock.accept()
    try:
        while True:
            data = await sock.receive_json()
            if data.get("kind") == "reply":  # 子の音声応答
                orch.child_reply(
                    data.get("child_id", "demo-child"),
                    data.get("concept", "unknown"),
                    data.get("text", ""),
)
                continue
            resp = orch.process_frame(Frame(**data))
            await sock.send_json(resp.model_dump())
    except WebSocketDisconnect:
        return


# --- 子との短い音声会話(Gemini Live API,) ---
@app.websocket("/live")
async def live(sock: WebSocket) -> None:
    await sock.accept()
    if not config.USE_REAL_GEMINI:
        await sock.send_json({"type": "error", "message": "Live会話にはGeminiのキー/Vertexが必要です"})
        await sock.close()
        return

    # 開始メッセージ: {type:"start", child_id, concept}
    try:
        start = await sock.receive_json()
    except WebSocketDisconnect:
        return
    child_id = start.get("child_id", "demo-child")
    concept = start.get("concept") or "身のまわりのもの"
    opening = (start.get("opening") or "").strip()  # UIに表示した最初の一言

    # 会話用のバディ人格を、その概念のTVIレシピ＋子の記憶から組む(Action)
    from .agents.action_agent import PERSONA_PROMPT
    from .live.gemini_live import run_live_bridge

    strategy = tools_retrieve(concept)
    knowledge = memory_bank.recall(child_id, concept)
    system = _build_live_persona(concept, strategy, knowledge, PERSONA_PROMPT, opening)

    try:
        await run_live_bridge(sock, child_id, concept, system)
        # 会話が成立したことを記録
        eventlog.record("live_conversation", child_id, {"concept": concept})
    except WebSocketDisconnect:
        return
    except Exception as e:  # 接続失敗などはクライアントに知らせて閉じる
        try:
            await sock.send_json({"type": "error", "message": str(e)[:200]})
        except Exception:
            pass


def tools_retrieve(concept: str):
    from .rag.vector_search import retrieve

    return retrieve(concept)


def _build_live_persona(concept, strategy, knowledge, persona_prompt, opening="") -> str:
    lines = [persona_prompt, ""]
    # 最初の一言は既にTTSが読み上げ済み。Liveは子どもの返事を聞いて続ける係。
    if opening:
        lines.append(f"あなたはたった今、子どもにこう声をかけました:「{opening}」")
        lines.append(
            "いまは子どもの返事を待っているところです。子どもが話したら、"
            "その内容にやさしく短く応えて、会話を続けてください。"
            "子どもが話すまでは、あなたから話し始めないでください。"
        )
        lines.append("")
    lines.append(f"いま子どもの近くに「{concept}」があります。この会話ではそれについて優しく探検します。")
    if strategy and strategy.part_to_whole:
        lines.append("部分から順に案内する手順(全部を一度に言わない):")
        for step in strategy.part_to_whole:
            lines.append(f"  - {step}")
    if strategy and strategy.prompts:
        lines.append("問いかけの例: " + " / ".join(strategy.prompts))
    if strategy and strategy.avoid:
        lines.append("避けること: " + " / ".join(strategy.avoid))
    if knowledge and knowledge.known and knowledge.tactile_refs:
        lines.append("この子が前に触った手ざわり: " + "・".join(knowledge.tactile_refs))
    lines.append("会話は短く。最初に短く声をかけ、子どもの返事を待って、一度にひとつだけ促してください。")
    return "\n".join(lines)


# --- 会話(Liveを使わない構成): 子どもの声(WAV)を受けて返事のテキストを返す ---
class ConverseRequest(BaseModel):
    child_id: str = "demo-child"
    concept: str | None = None
    audio_b64: str  # 16kHz mono WAV を base64 で
    history: list[dict] = []  # [{"child": "...", "buddy": "..."}]


@app.post("/converse")
def converse(req: ConverseRequest) -> dict:
    if not config.USE_REAL_GEMINI or not req.audio_b64:
        return {"heard": "", "reply": ""}
    import base64 as _b64

    from .agents.action_agent import PERSONA_PROMPT
    from .converse import reply_to_child

    concept = req.concept or "身のまわりのもの"
    strategy = tools_retrieve(concept)
    knowledge = memory_bank.recall(req.child_id, concept)
    system = _build_live_persona(concept, strategy, knowledge, PERSONA_PROMPT)
    try:
        out = reply_to_child(system, req.history, _b64.b64decode(req.audio_b64))
        # 会話のワンラリー(子ども発話 + バディ返事)を発見物(concept)ごとに残す。
        # 保護者ダッシュボードが「発見したものごとの会話」として再構成する。
        if out.get("heard") or out.get("reply"):
            eventlog.record("conversation", req.child_id, {
                "concept": concept,
                "child": out.get("heard", ""),
                "buddy": out.get("reply", ""),
            })
        if out.get("heard"):
            orch.child_reply(req.child_id, concept, out["heard"])  # 学びとして記録
        return out
    except Exception as e:
        print(f"[converse] 失敗({e})")
        return {"heard": "", "reply": ""}


# --- 保護者・TVIダッシュボード用API(データ層 / 受け入れ条件) ---
@app.get("/api/dashboard/{child_id}")
def dashboard(child_id: str) -> dict:
    return {
        "profile": memory_bank.load(child_id),
        "events": eventlog.read_all(child_id, limit=100),
    }


# --- 発見したものごとの会話(保護者ダッシュボード用) ---
@app.get("/api/discoveries/{child_id}")
def discoveries(child_id: str) -> dict:
    """発見した物(concept)ごとに、バディの説明と子ども↔バディの会話を1本の
    スレッドにまとめて返す。保護者が「何を見つけ、どんな会話をしたか」を辿れる。"""
    profile = memory_bank.load(child_id)
    kc = profile.get("known_concepts", {})
    events = eventlog.read_all(child_id, limit=500)  # 古い→新しい順

    items: dict[str, dict] = {}
    def ensure(concept: str) -> dict:
        if concept not in items:
            meta = kc.get(concept, {})
            items[concept] = {
                "concept": concept,
                "thread": [],          # [{role, kind, text, ts}]
                "teach_count": 0,
                "turn_count": 0,
                "review": False,
                "touchable": None,
                "last_ts": None,
                "times": int(meta.get("times", 0)),
                "interest": float(meta.get("interest", 0.0)),
                "tactile_refs": meta.get("tactile_refs", []),
            }
        return items[concept]

    for e in events:
        concept = e.get("concept")
        if not concept:
            continue
        etype = e.get("type")
        ts = e.get("ts")
        if etype == "teach":
            it = ensure(concept)
            it["teach_count"] += 1
            if e.get("utterance"):
                it["thread"].append({
                    "role": "buddy", "kind": "teach",
                    "text": e.get("utterance"), "ts": ts,
                    "review": bool(e.get("review")),
                })
            if e.get("review"):
                it["review"] = True
            if e.get("touchable") is not None:
                it["touchable"] = e.get("touchable")
            it["last_ts"] = ts
        elif etype == "conversation":
            it = ensure(concept)
            it["turn_count"] += 1
            if e.get("child"):
                it["thread"].append({"role": "child", "kind": "say", "text": e["child"], "ts": ts})
            if e.get("buddy"):
                it["thread"].append({"role": "buddy", "kind": "reply", "text": e["buddy"], "ts": ts})
            it["last_ts"] = ts

    for it in items.values():
        it["thread"].sort(key=lambda x: x.get("ts") or "")
    result = sorted(items.values(), key=lambda x: x.get("last_ts") or "", reverse=True)
    return {"items": result, "guardian_notes": profile.get("guardian_notes", [])}


# --- フロント配信 ---
# 本番: Viteでbuildした frontend/dist を配信(cd frontend && npm run build)。
# dev : `npm run dev`(:5173)がこのAPIへプロキシするので、そちらを開く。
DIST_DIR = FRONTEND_DIR / "dist"

if DIST_DIR.exists():
    app.mount("/", StaticFiles(directory=str(DIST_DIR), html=True), name="spa")
else:

    @app.get("/")
    def index_placeholder() -> JSONResponse:
        return JSONResponse(
            {
                "message": "フロント未ビルドです。dev: `cd frontend && npm install && npm run dev` → http://localhost:5173  / 本番: `npm run build`",
                "api": ["/health", "/frame", "/ws", "/api/dashboard/{child_id}"],
            }
)
