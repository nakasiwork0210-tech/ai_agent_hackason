"""
Gemini Live APIセッション管理(設計要点 /  /  live)。

重要: 連続の「見て判断」ループはここに溜めない。Live APIは
"子どもとの短い音声会話"だけに使う(per-turn課金の暴走防止,)。

MVPでは実接続はスタブ。openで短命セッションを張り、closeで即畳む設計だけ示す。
本番は google-genai の Live(bidi) 接続に差し替える。
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from .. import config


@dataclass
class LiveSession:
    child_id: str
    concept: str
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    started_at: float = field(default_factory=time.time)
    turns: int = 0

    def age_seconds(self) -> float:
        return time.time() - self.started_at


class SessionManager:
    """短命セッションの台帳。長引くセッションは強制クローズ(コスト保護)。"""

    MAX_AGE_S = 60  # 会話は短く
    MAX_TURNS = 6

    def __init__(self) -> None:
        self._sessions: dict[str, LiveSession] = {}

    def open(self, child_id: str, concept: str) -> LiveSession:
        s = LiveSession(child_id=child_id, concept=concept)
        self._sessions[s.session_id] = s
        # TODO(本番): genai.Client(...).aio.live.connect(model=...) を張る
        return s

    def note_turn(self, session_id: str) -> bool:
        """1ターン進める。上限超過ならFalse(=閉じるべき)。"""
        s = self._sessions.get(session_id)
        if not s:
            return False
        s.turns += 1
        return s.turns < self.MAX_TURNS and s.age_seconds() < self.MAX_AGE_S

    def close(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)
        # TODO(本番): Live接続をclose

    def reap_stale(self) -> None:
        for sid, s in list(self._sessions.items()):
            if s.age_seconds() > self.MAX_AGE_S:
                self.close(sid)


session_manager = SessionManager()

# NOTE: TTS音声出力は の選択(Live APIネイティブ / Cloud TTS Chirp3)次第。
# MVPはテキスト発話を返し、フロント側でWeb Speech API等で読み上げる(未確定)。
