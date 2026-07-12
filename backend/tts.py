"""
バディの発話音声を Gemini TTS で合成する。
ブラウザ内蔵TTSより柔らかく自然。話し方(style)も指定できる。
失敗時はフロント側でブラウザTTSにフォールバックする。
"""
from __future__ import annotations

import struct

from . import config

# Gemini TTS の出力: 24kHz / 16bit / モノラル PCM
_SAMPLE_RATE = 24000


def _live_or_key_client():
    from google import genai

    if config.USE_VERTEX:
        return genai.Client(
            vertexai=True, project=config.PROJECT_ID, location=config.LOCATION
        )
    return genai.Client(api_key=config.GEMINI_API_KEY)


def _pcm_to_wav(pcm: bytes, rate: int = _SAMPLE_RATE) -> bytes:
    """生PCMをWAV(ブラウザで再生しやすい)に包む。"""
    n = len(pcm)
    header = b"RIFF" + struct.pack("<I", 36 + n) + b"WAVE"
    header += b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    header += b"data" + struct.pack("<I", n)
    return header + pcm


def synthesize(text: str) -> bytes:
    """text → WAVバイト列。柔らかい声＋やさしい話し方で。"""
    from google.genai import types

    client = _live_or_key_client()
    resp = client.models.generate_content(
        model=config.MODEL_TTS,
        contents=f"{config.TTS_STYLE}言って: {text}",
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=config.TTS_VOICE
                    )
                )
            ),
        ),
    )
    pcm = resp.candidates[0].content.parts[0].inline_data.data
    return _pcm_to_wav(pcm)
