"""
ADKツール。Analysis/Action Agentが自律的に呼ぶ副作用の境界。

各ツールは薄いラッパで、実体は brain / memory_bank / vector_search / eventlog。
本番ADK移行時は、この関数群を ADK FunctionTool として登録すればよい。
"""
from __future__ import annotations

from typing import Optional

from ..brain import Brain
from ..eventlog import record
from ..memory.memory_bank import memory_bank
from ..models import Decision, Frame, Knowledge, Observation, TeachingStrategy
from ..rag.vector_search import retrieve


def observe_scene(brain: Brain, frame: Frame) -> Observation:
    """frame,orientation → シーン理解。映像は処理後に破棄。"""
    return brain.understand_scene(frame)


def recall_knowledge(child_id: str, concept: str) -> Knowledge:
    """concept → この子にとって既知か/触った記憶/興味。"""
    return memory_bank.recall(child_id, concept)


def retrieve_teaching_strategy(concept: str) -> Optional[TeachingStrategy]:
    """concept → TVIレシピ(足場かけ手順)。"""
    return retrieve(concept)


def request_reframe(child_id: str, direction: str) -> dict:
    """子に向き変更を依頼。イベントも記録。"""
    record("reframe", child_id, {"direction": direction})
    return {"ok": True, "direction": direction}


def explain_concept(
    brain: Brain,
    persona_prompt: str,
    decision: Decision,
    strategy: Optional[TeachingStrategy],
    knowledge: Optional[Knowledge],
    obs: Observation,
) -> str:
    """concept,refs,mode → 個別化した子ども向け発話。"""
    return brain.compose_utterance(persona_prompt, decision, strategy, knowledge, obs)


def log_learning(
    child_id: str,
    concept: str,
    child_response: str | None = None,
    tactile_refs: list[str] | None = None,
    scene: str | None = None,
) -> dict:
    """Memory Bank + Firestore(eventlog)に学びを記録(,)。"""
    memory_bank.log(child_id, concept, child_response, tactile_refs, scene)
    record("learning", child_id, {"concept": concept, "response": child_response})
    return {"ok": True}


def notify_guardian(child_id: str, summary: str) -> dict:
    """保護者・TVIへ要約通知。ダッシュボードに残す。"""
    memory_bank.add_guardian_note(child_id, summary)
    record("guardian_notice", child_id, {"summary": summary})
    return {"ok": True}
