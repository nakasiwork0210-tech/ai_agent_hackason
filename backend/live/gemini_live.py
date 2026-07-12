"""
Gemini Live API のブリッジ(/ リアルタイム音声)。

ブラウザの WebSocket と Gemini Live を双方向に中継する:
 ブラウザのマイク音声(PCM16k) ──▶ Gemini Live ──▶ 応答音声(PCM24k) ──▶ ブラウザで再生

重要(設計要点・): 連続の"見て判断"ループはここに溜めない。Live は
「子どもとの短い音声会話」だけ。SessionManager が寿命/ターン数を縛りコスト暴走を防ぐ。
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

from .. import config
from .session_manager import session_manager

# Live入出力の音声フォーマット(Gemini仕様)
INPUT_SAMPLE_RATE = 16000   # ブラウザ→Gemini
OUTPUT_SAMPLE_RATE = 24000  # Gemini→ブラウザ


def _live_client():
    from google import genai

    if config.USE_VERTEX:
        return genai.Client(
            vertexai=True, project=config.PROJECT_ID, location=config.LOCATION
)
    return genai.Client(api_key=config.GEMINI_API_KEY)


async def run_live_bridge(
    ws: Any, child_id: str, concept: str, system_instruction: str
) -> None:
    """Starlette WebSocket <-> Gemini Live を中継。呼び出し側で accept 済みのこと。"""
    from google.genai import types

    client = _live_client()
    cfg = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=system_instruction or None,
        # 実際に話した内容の文字起こし(UI表示・検証に使える)
        output_audio_transcription=types.AudioTranscriptionConfig(),
)
    ledger = session_manager.open(child_id, concept)

    try:
        async with client.aio.live.connect(model=config.MODEL_LIVE, config=cfg) as session:
            await ws.send_json({"type": "ready", "outputSampleRate": OUTPUT_SAMPLE_RATE})

            # 注意: ここで send_client_content(turn_complete=True) の"種"を送ると
            # モデルが1回きりの生成としてセッションを閉じてしまう(実測)。
            # 最初の一言はフロントのTTSが担当し、Liveは「聞いて返す」専任で開き続ける。

            async def browser_to_gemini() -> None:
                while True:
                    msg = await ws.receive()
                    if msg.get("type") == "websocket.disconnect":
                        return
                    if msg.get("bytes") is not None:
                        # マイク音声(PCM16k mono)をそのまま流し込む
                        await session.send_realtime_input(
                            audio=types.Blob(
                                data=msg["bytes"],
                                mime_type=f"audio/pcm;rate={INPUT_SAMPLE_RATE}",
)
)
                    elif msg.get("text") is not None:
                        data = json.loads(msg["text"])
                        if data.get("type") == "stop":
                            return

            async def gemini_to_browser() -> None:
                async for r in session.receive():
                    audio = getattr(r, "data", None)
                    if audio:
                        await ws.send_bytes(audio)
                    sc = r.server_content
                    # 実際に話した文字起こしをUIへ(表示と音声を一致させる)
                    if sc and sc.output_transcription and sc.output_transcription.text:
                        await ws.send_json(
                            {"type": "transcript", "text": sc.output_transcription.text}
                        )
                    if r.server_content and r.server_content.turn_complete:
                        await ws.send_json({"type": "turn_end"})
                        # 1往復ごとに予算チェック(コスト保護)
                        if not session_manager.note_turn(ledger.session_id):
                            await ws.send_json({"type": "end", "reason": "session budget"})
                            return

            # どちらかが終わったら両方畳む
            tasks = [
                asyncio.create_task(browser_to_gemini()),
                asyncio.create_task(gemini_to_browser()),
            ]
            done, pending = await asyncio.wait(
                tasks, return_when=asyncio.FIRST_COMPLETED
)
            for t in pending:
                t.cancel()
            for t in done:
                exc = t.exception()
                if exc and not isinstance(exc, asyncio.CancelledError):
                    raise exc
    finally:
        session_manager.close(ledger.session_id)
