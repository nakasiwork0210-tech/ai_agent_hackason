"""ドメインモデル(ツールI/O,  Action)。pydanticで型を固定する。"""
from __future__ import annotations

from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# 入力: 端末から届くフレーム
# ---------------------------------------------------------------------------
class Frame(BaseModel):
    """低解像度フレーム + 端末の向き。映像はインメモリ・即破棄。"""

    child_id: str = "demo-child"
    # 実機ではbase64 JPEG。デモではシーンの説明テキストでも可(mock観測用)。
    image_b64: Optional[str] = None
    scene_hint: Optional[str] = Field(
        default=None, description="mock/デモ用: 何が映っているかのテキスト"
)
    orientation: Optional[float] = Field(
        default=None, description="端末の向き(度)。IMU由来。"
)


# ---------------------------------------------------------------------------
# ツール出力
# ---------------------------------------------------------------------------
class Observation(BaseModel):
    objects: list[str] = []
    text_present: bool = False
    scene_type: str = "unknown"
    salient_change: bool = False
    confidence: float = 0.0


class Knowledge(BaseModel):
    known: bool = False
    tactile_refs: list[str] = []
    last_seen: Optional[str] = None
    interest_level: float = 0.0
    times: int = 0  # これまで教えた/再会した回数(間隔反復のスケジュールに使う)


class TeachingStrategy(BaseModel):
    concept: str
    label_ja: str = ""
    anchor_objects: list[str] = []
    part_to_whole: list[str] = []
    prompts: list[str] = []
    avoid: list[str] = []
    related_concepts: list[str] = []
    touchable: bool = True  # 触れてよいか(生き物や危険物は False)
    # このレシピの概念が"具体物"か。円などの形・属性は False(記録は見つけた物名で行う)。
    is_object: bool = True


# ---------------------------------------------------------------------------
# Analysis Agentの判断結果(出力スキーマ)
# ---------------------------------------------------------------------------
class ActionType(str, Enum):
    SILENT = "SILENT"
    REFRAME = "REFRAME"
    ESCALATE = "ESCALATE"
    TEACH = "TEACH"


TeachMode = Literal["touch_prompt", "part_reveal", "question", "praise"]


class Decision(BaseModel):
    action: ActionType
    concept: Optional[str] = None
    mode: Optional[TeachMode] = None
    direction: Optional[str] = None  # REFRAME用
    reason: Optional[str] = None  # ESCALATE/ログ用
    review: bool = False  # 間隔反復の「復習」か(新規に教えるのではなく思い出す)
    # なぜその判断に至ったか(デバッグ/ダッシュボード用の内省)
    rationale: Optional[str] = None


# ---------------------------------------------------------------------------
# 最終的に子どもへ返るもの
# ---------------------------------------------------------------------------
class BuddyResponse(BaseModel):
    action: ActionType
    utterance: Optional[str] = None  # SILENT時はNone(=黙る)
    concept: Optional[str] = None
    mode: Optional[str] = None
    rationale: Optional[str] = None  # 「なぜ今そうしたか」= 見せ場
    touch_ok: bool = False  # 「まず触る」案内を出してよいか(安全ゲート)
    review: bool = False  # 間隔反復の「復習(ひさしぶりの再会)」か
