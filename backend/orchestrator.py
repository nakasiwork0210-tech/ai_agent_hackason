"""
インタラクションフローの心臓部。
2経路構成(安い判断 / 高い教授)を1フレームごとに独立実行する(設計要点)。
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import config, tools
from .agents.action_agent import ActionAgent
from .agents.analysis_agent import AnalysisAgent
from .brain import Brain, make_brain
from .eventlog import record
from .models import BuddyResponse, Decision, Frame, Knowledge

# 学びの対象にしない背景・環境物(これらは教えない)。
# 床・壁・家具のほか、床/壁を覆う"敷物・床材"も背景扱い(前景の物を優先させるため)。
# 例: 扇風機の下のカーペットが選ばれて「扇風機の話なのにカーペットで記録」を防ぐ。
_ENVIRONMENT = {
    "壁", "床", "天井", "背景", "台", "調理台", "机", "テーブル", "カウンター",
    "部屋", "地面", "空", "床面", "棚",
    "カーペット", "じゅうたん", "絨毯", "敷物", "マット", "フローリング", "カーテン",
    "wall", "floor", "ceiling", "table", "desk", "counter", "background",
    "carpet", "flooring", "curtain",
}


def _is_environment(obj: str) -> bool:
    o = (obj or "").strip().lower()
    return any(e.lower() in o or o in e.lower() for e in _ENVIRONMENT)


def _review_due(k: Knowledge) -> bool:
    """既知の概念が「復習しどき」か。前回からの経過時間が、復習回数で伸びる
    間隔(base × growth^(times-1))を超えたら True。定着確認の間隔反復。"""
    if not k.known or not k.last_seen:
        return False
    try:
        last = datetime.fromisoformat(k.last_seen)
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    age = (datetime.now(timezone.utc) - last).total_seconds()
    interval = config.REVIEW_AFTER_SECONDS * (config.REVIEW_GROWTH ** max(0, k.times - 1))
    interval = min(interval, config.REVIEW_MAX_SECONDS)
    return age >= interval


class Orchestrator:
    def __init__(self, brain: Brain | None = None) -> None:
        self.brain = brain or make_brain()
        self.analysis = AnalysisAgent(self.brain)
        self.action = ActionAgent(self.brain)

    def process_frame(self, frame: Frame) -> BuddyResponse:
        child = frame.child_id

        # 取得 → 安い判断ゲート(observe)。映像はここで理解し破棄。
        obs = tools.observe_scene(self.brain, frame)

        # 物も文字も無ければ即・沈黙(大多数がここで終了 = 安い・速い)。
        # 端末側の動き検知ゲートが既に変化フレームだけ送るので、salient_changeは条件に使わない。
        if not obs.objects and not obs.text_present:
            return self._silent(child, Decision(action="SILENT", rationale="学びの種なし"))

        # 新規性照合: 観測物をレシピの正規概念に解決し、まだ教えていない物を選ぶ。
        # 名称揺れ(レモン/lemon)は正規概念で吸収。レシピのある物(カリキュラム)を優先。
        # 優先順位: 新規(レシピあり) > 新規(レシピなし) > 復習しどきの既知物。
        # 既知でも一定時間あけて再会したら「復習」として思い出させる(間隔反復)。
        candidate: str | None = None  # 正規概念(レシピid) or 生の物体名
        knowledge: Knowledge | None = None
        strategy = None
        is_review = False
        fallback: tuple[str, Knowledge] | None = None
        review: tuple[str, Knowledge, object] | None = None  # (key, knowledge, strategy)
        for obj in obs.objects:
            if _is_environment(obj):
                continue  # 壁・床・台など背景は学びの対象にしない
            strat = tools.retrieve_teaching_strategy(obj)
            # 記録する概念(=見つけた"もの")を決める:
            # - 具体物レシピ(レモン/コップ等)は日本語ラベルで正規化して記録
            #   (英語id "lemon" ではなく "レモン")。
            # - 形・属性のレシピ(円 など is_object=False)は"もの"ではないので、
            #   実際に見つけた物名(ボール 等)で記録し、レシピは教え方としてだけ使う。
            if strat and strat.is_object:
                key = strat.label_ja or strat.concept
            else:
                key = obj
            k = tools.recall_knowledge(child, key)
            if k.known:
                # 既知: 普段は出さない。ただし復習しどきなら復習候補に(新規が無ければ使う)。
                if review is None and _review_due(k):
                    review = (key, k, strat)
                continue
            if strat is not None:
                candidate, knowledge, strategy = key, k, strat
                break
            if fallback is None:
                fallback = (key, k)
        if candidate is None and fallback is not None:
            candidate, knowledge = fallback
        if candidate is None and review is not None:
            candidate, knowledge, strategy = review
            is_review = True

        # 物はあるが新規も復習対象も無い(全部つい最近教えた) → 沈黙。文字だけは読む余地を残す。
        if candidate is None and not obs.text_present:
            return self._silent(
                child, Decision(action="SILENT", rationale="すべて教え済み・復習もまだ → 繰り返さない")
            )

        # 復習は「新規に教える」判断ではないので、Flash-Liteの判断ゲートを通さず
        # TEACH(思い出す問いかけ)に確定する。新規は従来どおり判断させる。
        if is_review:
            decision = Decision(
                action="TEACH", concept=candidate, mode="question", review=True,
                rationale=f"「{candidate}」を間隔をあけて再会 → 復習で定着を確認",
            )
        else:
            # 確信度チェック + しきい値 → action を1つ決める(判断=Flash-Lite)
            decision = self.analysis.decide(frame, obs, knowledge)

        # 分岐
        if decision.action.value == "SILENT":
            return self._silent(child, decision)

        if decision.action.value == "REFRAME":
            tools.request_reframe(child, decision.direction or "left")
            res = self.action.speak(decision, None, knowledge, obs)
            return BuddyResponse(
                action=decision.action, utterance=res["utterance"],
                rationale=decision.rationale,
)

        if decision.action.value == "ESCALATE":
            # 人間にエスカレーション: 断定せず大人へ。ダッシュボードにも残す。
            tools.notify_guardian(child, f"要確認: {decision.reason or decision.rationale}")
            res = self.action.speak(decision, None, knowledge, obs)
            return BuddyResponse(
                action=decision.action, utterance=res["utterance"],
                rationale=decision.rationale,
)

        # --- TEACH ---
        # 記録/新規性判定と鍵を揃えるため、確定した新規オブジェクト(正規概念)を優先。
        concept = candidate or decision.concept
        # 発話・記録・会話でズレないよう、話す概念を1つに統一する。
        # シーンに複数の物があると、判断側が選ぶ概念(decision.concept)と新規性で選んだ
        # 概念(candidate)が食い違い、「扇風機の話をしたのにカーペットで記録」等が起きる。
        # candidateを唯一の真とし、発話もこれに合わせる。
        decision.concept = concept
        # レシピは"参考例"として渡すだけ(あれば)。無くても雛形から生成する。
        if strategy is None and concept:
            strategy = tools.retrieve_teaching_strategy(concept)
        # Gemが雛形に沿って発話を生成し、触って安全かも自分で判断する。
        res = self.action.speak(decision, strategy, knowledge, obs)
        utter = res["utterance"]

        # 記録: Memory Bank + Firestore
        anchor_refs = strategy.anchor_objects[:1] if strategy else []
        tools.log_learning(
            child, concept or "unknown",
            child_response=None, tactile_refs=anchor_refs,
            scene=obs.scene_type,
)
        record("teach", child, {
            "concept": concept, "mode": decision.mode,
            "utterance": utter, "touchable": res.get("touchable"),
            "callback": bool(knowledge and knowledge.known),
            "review": decision.review,
        })
        # 「まず触る」案内の可否 = Geminiの安全判断(触って安全か)。praiseは出さない。
        touch_ok = bool(res.get("touchable", True)) and decision.mode != "praise"
        return BuddyResponse(
            action=decision.action, utterance=utter, concept=concept,
            mode=decision.mode, rationale=decision.rationale, touch_ok=touch_ok,
            review=decision.review,
)

    def child_reply(self, child_id: str, concept: str, text: str) -> None:
        """子の音声応答を記録(Live API会話の結果を後段に反映)。"""
        tools.log_learning(child_id, concept, child_response=text, scene="reply")

    # --- helpers ---
    def _silent(self, child: str, decision: Decision) -> BuddyResponse:
        # 沈黙も"静かに記録"(ダッシュボードに残す)
        record("silent", child, {"rationale": decision.rationale})
        return BuddyResponse(
            action=decision.action, utterance=None, rationale=decision.rationale
)
