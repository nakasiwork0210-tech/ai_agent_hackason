"""
「脳」= LLM推論の抽象。エージェントはこのインターフェースだけに依存する。

- GeminiBrain: 本物のGemini。二段ルーティング(判断=Flash-Lite / 教授=Flash)。
- MockBrain : APIキー無しでもデモが回る決定的ヒューリスティック。

方針: APIキーが無ければ自動でMockに落ちる。完走優先。
"""
from __future__ import annotations

import base64
import json
import re
from typing import Optional

from . import config
from .models import Decision, Frame, Knowledge, Observation, TeachingStrategy


# ===========================================================================
# インターフェース
# ===========================================================================
class Brain:
    def understand_scene(self, frame: Frame) -> Observation:  # noqa: D401
        raise NotImplementedError

    def judge(
        self,
        system_prompt: str,
        frame: Frame,
        obs: Observation,
        knowledge: Optional[Knowledge],
) -> Decision:
        raise NotImplementedError

    def compose_utterance(
        self,
        persona_prompt: str,
        decision: Decision,
        strategy: Optional[TeachingStrategy],
        knowledge: Optional[Knowledge],
        obs: Observation,
) -> dict:
        """{"utterance": セリフ, "touchable": 触れて安全か} を返す。"""
        raise NotImplementedError


# ===========================================================================
# 本物のGemini
# ===========================================================================
class GeminiBrain(Brain):
    def __init__(self) -> None:
        from google import genai  # 遅延import(未インストールでもMockは動く)

        self._genai = genai
        if config.USE_VERTEX:
            # Vertex AI経由(ADC + project/location, 東京リージョン)
            self._client = genai.Client(
                vertexai=True, project=config.PROJECT_ID, location=config.LOCATION
)
        else:
            self._client = genai.Client(api_key=config.GEMINI_API_KEY)

    # --- 低レベル呼び出し ---
    def _contents(self, frame: Frame, text: str) -> list:
        from google.genai import types

        parts: list = [text]
        if frame.image_b64:
            # data URL接頭辞(data:image/jpeg;base64,...)が付いていても剥がす
            raw = frame.image_b64.split(",", 1)[-1]
            parts.append(
                types.Part.from_bytes(
                    data=base64.b64decode(raw), mime_type="image/jpeg"
)
)
        return parts

    def _json(self, model: str, system: str, contents: list) -> dict:
        from google.genai import types

        resp = self._client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json",
                temperature=0.4,
),
)
        return _loads(resp.text)

    def _text(self, model: str, system: str, contents: list) -> str:
        from google.genai import types

        resp = self._client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system, temperature=1.0  # 言い回しに変化を出す
),
)
        return (resp.text or "").strip()

    # --- 高レベル ---
    def understand_scene(self, frame: Frame) -> Observation:
        sys = (
            "あなたは視覚シーン理解エンジンです。画像(と補助テキスト)から、"
            "子どもの学びに関係しうる物体だけを抽出します。"
            "JSONで {objects:[日本語の物体名], text_present:bool, "
            "scene_type:string, salient_change:bool, confidence:0..1} を返す。"
            "objectsの各要素は必ず日本語(カタカナ・ひらがな・漢字)にする。"
            "英単語やローマ字は使わない(例: tomato→トマト, mouse→マウス, "
            "remote control→リモコン, cup→コップ)。"
            "確信が持てない物は objects に入れず confidence を下げる。"
)
        hint = f"補助テキスト: {frame.scene_hint}\n" if frame.scene_hint else ""
        contents = self._contents(frame, hint + "このフレームを観測してJSONで返して。")
        try:
            d = self._json(config.MODEL_JUDGE, sys, contents)
            return Observation(**_coerce_obs(d))
        except Exception:  # API失敗時はMVP継続のためモックへ
            return MockBrain().understand_scene(frame)

    def judge(self, system_prompt, frame, obs, knowledge) -> Decision:
        ctx = {
            "observation": obs.model_dump(),
            "memory_recall": knowledge.model_dump() if knowledge else None,
            "thresholds": {
                "reframe_below": config.CONFIDENCE_REFRAME_BELOW,
                "interest_silent_below": config.INTEREST_SILENT_BELOW,
            },
        }
        contents = self._contents(
            frame,
            "以下の観測とこの子の記憶から、返すべき action を1つ決めてJSONで返して。\n"
            + json.dumps(ctx, ensure_ascii=False),
)
        try:
            d = self._json(config.MODEL_JUDGE, system_prompt, contents)
            return Decision(**_coerce_decision(d))
        except Exception:
            return MockBrain().judge(system_prompt, frame, obs, knowledge)

    def compose_utterance(
        self, persona_prompt, decision, strategy, knowledge, obs
) -> dict:
        action = decision.action.value

        # REFRAME/ESCALATE は短い定型に近い発話。触る案内は出さない。
        if action in ("REFRAME", "ESCALATE"):
            ctx = {
                "action": action,
                "direction": decision.direction,
                "reason": decision.reason or decision.rationale,
            }
            try:
                text = self._text(
                    config.MODEL_TEACH,
                    persona_prompt,
                    [
                        "次の状況で子どもにかける一言を短く作って。"
                        "REFRAMEなら向きを変えてほしいと優しく頼む。"
                        "ESCALATEなら断定せず『大人に聞いてみよう』と促す。\n"
                        + json.dumps(ctx, ensure_ascii=False)
                    ],
                )
                return {"utterance": text, "touchable": False}
            except Exception:
                return MockBrain().compose_utterance(
                    persona_prompt, decision, strategy, knowledge, obs
                )

        # --- TEACH ---
        # レシピは"参考例(あれば)"に降格。無くても雛形から自分で考える。
        example = None
        if strategy:
            example = {
                "part_to_whole": strategy.part_to_whole,
                "prompts": strategy.prompts,
                "avoid": strategy.avoid,
            }
        ctx = {
            "見えたもの": decision.concept,
            "この子が前に触れた手ざわり": (
                knowledge.tactile_refs if knowledge and knowledge.known else []
            ),
            "参考例(あれば・そのまま使わず参考に)": example,
        }
        if decision.review:
            # 間隔反復の復習: 一度学んだ物との再会。教え直さず「思い出す」問いかけを1つ。
            ctx["これは復習(前に学んだ物との再会)"] = True
            instruction = (
                "この子は前に『見えたもの』を学びました。ひさしぶりに再会したので、"
                "いきなり名前や説明を教えず、やさしく『これ、なんだっけ?』と"
                "思い出す問いかけを1つだけする(前に触れた手ざわりがあればヒントに結びつける)。"
                "短く1〜2文、やさしい話し言葉。決まり文句で始めない。"
                "そして、この物を子どもが自分の手で触っても安全かを自分で判断する"
                "(生き物・熱い物・鋭い物・割れ物・薬品・電気・誤飲の恐れ 等は触らせない)。"
                "安全なら『そっと さわって 思い出してみよう』と触って確かめるよう促す。"
                'JSONのみで出力: {"utterance": "セリフ", "touchable": true/false,'
                ' "why": "安全/危険と判断した理由を短く"}\n'
                + json.dumps(ctx, ensure_ascii=False)
            )
        else:
            instruction = (
                "上の【視覚障害教育の考え方の雛形】【その物ならではの関わり方】【安全の判断】に"
                "自分で当てはめて、『見えたもの』についてこの子にかける一言を作る。"
                "短く1〜2文、やさしい話し言葉。決まり文句で始めない。"
                "色など触って確かめられない説明はしない。前に触れた手ざわりがあれば結びつける。"
                "『見えたもの』が\"何をする物か\"を考え、その物ならではの関わり方"
                "(押す・回す・鳴らす・めくる・嗅ぐ・風を受ける・開け閉め 等)を一つ、"
                "多感覚で具体的に提案する。ただ『触ってみよう』だけで終わらせない。"
                "そして、この物を子どもが自分の手で関わっても安全かを自分で判断する"
                "(生き物・熱い物・鋭い物・割れ物・薬品・電気・誤飲の恐れ 等は触らせない)。"
                "動く物・熱くなる物は危ない部分(羽根・刃・熱い面)には触らせず、"
                "安全な関わり(風を受ける・音を聞く・大人と一緒に 等)へ導く。"
                'JSONのみで出力: {"utterance": "セリフ", "touchable": true/false,'
                ' "why": "安全/危険と判断した理由を短く"}\n'
                + json.dumps(ctx, ensure_ascii=False)
            )
        try:
            d = self._json(config.MODEL_TEACH, persona_prompt, [instruction])
            return {
                "utterance": str(d.get("utterance", "")).strip(),
                "touchable": bool(d.get("touchable", True)),
            }
        except Exception:
            return MockBrain().compose_utterance(
                persona_prompt, decision, strategy, knowledge, obs
            )


# ===========================================================================
# モック(決定的・デモ可能)
# ===========================================================================
# scene_hint / 物体名 → 概念 のゆるいマッピング(RAGのkeywordsと重複可)
_CONCEPT_HINTS = {
    "lemon": ["レモン", "檸檬", "lemon"],
    "orange": ["オレンジ", "みかん", "orange"],
    "apple": ["りんご", "林檎", "apple"],
    "cat": ["ねこ", "猫", "cat", "にゃー", "ニャー"],
    "cup": ["コップ", "カップ", "マグ", "湯のみ", "cup"],
    "spoon": ["スプーン", "さじ", "spoon"],
    "circle": ["丸", "まる", "円", "ボール", "リング"],
}
# 「学びの種が無い」= 沈黙すべき語(大半はNO)
_BORING = ["壁", "床", "天井", "何もない", "空っぽ", "背景", "nothing", "empty"]


class MockBrain(Brain):
    def understand_scene(self, frame: Frame) -> Observation:
        text = (frame.scene_hint or "").lower()
        raw = (frame.scene_hint or "")
        objects: list[str] = []
        confidence = 0.9
        for concept, words in _CONCEPT_HINTS.items():
            if any(w.lower() in text for w in words):
                objects.append(concept)
        # 強い不確かさ(推測になる) → ESCALATE誘発。物候補はあるが確信できない。
        if any(k in raw for k in ["逆光", "何か", "みたい", "かも", "わからない"]):
            confidence = 0.3
        # 軽い見えにくさ(角度/暗さ) → REFRAME誘発
        elif any(k in raw for k in ["ぼやけ", "暗い", "隠れ", "見えにく", "遠い"]):
            confidence = 0.45
        if any(k in raw for k in _BORING) and not objects:
            confidence = 0.2
        text_present = any(k in raw for k in ["字", "文字", "看板", "ラベル", "本", "text"])
        return Observation(
            objects=objects,
            text_present=text_present,
            scene_type="kitchen" if objects else "empty",
            salient_change=bool(objects) or text_present,
            confidence=confidence if (objects or text_present) else 0.2,
)

    def judge(self, system_prompt, frame, obs, knowledge) -> Decision:
        # 判断しきい値をコードで表現(本物のLLM判断と同じ規範)
        if not obs.salient_change or (not obs.objects and not obs.text_present):
            return Decision(action="SILENT", rationale="学びの種が無い → 黙る")

        if obs.confidence < config.CONFIDENCE_REFRAME_BELOW:
            if obs.text_present and not obs.objects:
                # 字が読めない → 向き変更を頼む
                return Decision(
                    action="REFRAME",
                    direction="left",
                    rationale="文字が見えにくい → 向きの変更を依頼",
)
            if obs.confidence < 0.35:
                return Decision(
                    action="ESCALATE",
                    reason="推測になるほど確信が低い",
                    rationale="断定を避け、大人にエスカレーション",
)
            return Decision(
                action="REFRAME",
                direction="right",
                rationale="角度が悪い → 向きの変更を依頼",
)

        concept = obs.objects[0] if obs.objects else None
        if concept is None:
            return Decision(action="SILENT", rationale="教えられる概念が無い")

        # 既知かつ興味が低ければ黙る(calmモードのみ。livelyはよく話す)
        if (
            config.CHATTINESS == "calm"
            and knowledge
            and knowledge.known
            and knowledge.interest_level < config.INTEREST_SILENT_BELOW
        ):
            return Decision(
                action="SILENT",
                concept=concept,
                rationale=f"{concept}は既知で興味も低い → 黙る",
)

        # 生き物は触らせない → touch_promptを避けてquestion(safety)
        mode: str = "touch_prompt"
        if concept == "cat":
            mode = "question"
        elif knowledge and knowledge.known:
            # 既知なら部分開示で深掘り
            mode = "part_reveal"
        return Decision(
            action="TEACH",
            concept=concept,
            mode=mode,  # type: ignore[arg-type]
            rationale="学びの種あり・新規性あり → 1つだけ教える",
)

    def compose_utterance(
        self, persona_prompt, decision, strategy, knowledge, obs
) -> dict:
        if decision.action.value == "REFRAME":
            side = "左" if decision.direction == "left" else "右"
            return {
                "utterance": f"うーん、ちょっと 見えにくいな。すこし {side}に まわしてくれる?",
                "touchable": False,
            }
        if decision.action.value == "ESCALATE":
            return {
                "utterance": "うーん、これは よく わからないな。ちかくの 大人に きいてみよう。",
                "touchable": False,
            }
        if decision.action.value == "SILENT":
            return {"utterance": "", "touchable": False}

        # --- TEACH ---
        s = strategy
        mode = decision.mode
        concept = (decision.concept or "").lower()
        # 触って安全かの簡易判断(モックのフォールバック): 生き物・危険物は不可
        unsafe = any(
            w in concept
            for w in ["cat", "ねこ", "猫", "dog", "いぬ", "犬", "knife", "包丁",
                      "はさみ", "scissors", "火", "fire", "stove", "コンロ"]
        )
        touchable = not unsafe

        # ② 既知に結ぶ(Memory Bank callback)
        callback = ""
        if knowledge and knowledge.known and knowledge.tactile_refs:
            refs = "・".join(knowledge.tactile_refs[:2])
            callback = f"まえに さわった「{refs}」やつ、おぼえてる? "

        # 間隔反復の復習: 教え直さず「思い出す」問いかけ。
        if decision.review:
            hint = ""
            if knowledge and knowledge.tactile_refs:
                hint = f"まえに さわった「{knowledge.tactile_refs[0]}」かんじ、ヒントだよ。"
            body = "そっと さわって 思い出してみよう。" if touchable else "音を きいて 思い出してみよう。"
            return {
                "utterance": f"あ、これ ひさしぶりだね。なんだっけ? {hint}{body}",
                "touchable": touchable,
            }

        if mode == "praise":
            return {"utterance": "すごい、よく さわって みつけたね!", "touchable": touchable}
        if mode == "question" or unsafe:
            q = s.prompts[0] if s and s.prompts else "音だけで なにか あててみよう"
            return {"utterance": f"{callback}{q}", "touchable": False}
        if mode == "part_reveal":
            # ③ 部分から全体: partを1つだけ
            part = s.part_to_whole[0] if s and s.part_to_whole else "ふちを なぞってみよう"
            return {"utterance": f"{callback}{part}", "touchable": touchable}
        # touch_prompt(①具体物から・命名は後)
        anchor = s.anchor_objects[0] if s and s.anchor_objects else "それ"
        return {
            "utterance": f"{callback}ちかくに まるくて さわれる ものが あるよ。{anchor}みたいに、そっと さわってみる?",
            "touchable": touchable,
        }


# ===========================================================================
# ファクトリ & パースヘルパ
# ===========================================================================
def make_brain() -> Brain:
    if config.USE_REAL_GEMINI:
        try:
            return GeminiBrain()
        except Exception as e:  # google-genai未インストール等
            print(f"[brain] GeminiBrain初期化失敗({e}) → MockBrainで継続")
    return MockBrain()


def _loads(text: str) -> dict:
    """LLM出力からJSONを頑健に取り出す。"""
    if not text:
        return {}
    m = re.search(r"\{.*\}", text, re.DOTALL)
    return json.loads(m.group(0)) if m else {}


def _coerce_obs(d: dict) -> dict:
    return {
        "objects": [str(x) for x in d.get("objects", [])],
        "text_present": bool(d.get("text_present", False)),
        "scene_type": str(d.get("scene_type", "unknown")),
        "salient_change": bool(d.get("salient_change", False)),
        "confidence": float(d.get("confidence", 0.0) or 0.0),
    }


def _coerce_decision(d: dict) -> dict:
    action = str(d.get("action", "SILENT")).upper()
    if action not in {"SILENT", "REFRAME", "ESCALATE", "TEACH"}:
        action = "SILENT"
    return {
        "action": action,
        "concept": d.get("concept"),
        "mode": d.get("mode"),
        "direction": d.get("direction"),
        "reason": d.get("reason"),
        "rationale": d.get("rationale") or d.get("reason"),
    }
