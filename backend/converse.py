"""
会話応答(Liveを使わない構成)。

子どもの声(WAV)を Gemini にそのまま渡し、「聞き取り + 短い返事」をJSONで得る。
最初の一言と同じ経路(HTTP + /tts)で回すため、端末依存が少なく確実に動く。
"""
from __future__ import annotations

import json
import re

from . import config


def _client():
    from google import genai

    if config.USE_VERTEX:
        return genai.Client(
            vertexai=True, project=config.PROJECT_ID, location=config.LOCATION
        )
    return genai.Client(api_key=config.GEMINI_API_KEY)


def reply_to_child(system: str, history: list[dict], wav_bytes: bytes) -> dict:
    """子どもの声 → {"heard": 聞き取り, "reply": 返事}。無音なら両方空。"""
    from google.genai import types

    parts: list = []
    if history:
        lines = ["これまでのやりとり:"]
        for h in history[-4:]:
            if h.get("child"):
                lines.append(f"  子ども:「{h['child']}」")
            if h.get("buddy"):
                lines.append(f"  あなた:「{h['buddy']}」")
        parts.append("\n".join(lines))
    parts.append(
        "次の音声は子どもの声です。聞き取って、短く(1〜2文)やさしい話し言葉で返事してください。"
        "決まり文句で始めず、おおげさにしない。"
        '出力はJSONのみ: {"heard": "聞き取った言葉", "reply": "返事"}。'
        '声が入っていない・聞き取れない場合は {"heard": "", "reply": ""}。'
    )
    parts.append(types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"))

    # 注意: クライアントは変数に保持する(一時オブジェクトだとGCでhttpxが閉じられ
    # "client has been closed" になる)
    client = _client()
    resp = client.models.generate_content(
        model=config.MODEL_TEACH,
        contents=parts,
        config=types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            temperature=0.9,
        ),
    )
    m = re.search(r"\{.*\}", resp.text or "", re.DOTALL)
    if not m:
        return {"heard": "", "reply": ""}
    d = json.loads(m.group(0))
    return {"heard": str(d.get("heard", "")), "reply": str(d.get("reply", ""))}
