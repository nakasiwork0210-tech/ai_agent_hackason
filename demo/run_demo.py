"""
デモ再生(90秒台本)。カメラ無しで、scene_hintのフレーム列を流し込む。
実行: python -m demo.run_demo

見せ場: "賢く黙る / 触るよう促す / 前と結びつける / reframe / 大人に渡す"。
"""
from __future__ import annotations

import time

from backend.memory.memory_bank import memory_bank
from backend.models import BuddyResponse, Frame
from backend.orchestrator import Orchestrator

CHILD = "demo-child"

# デモ台本に対応するフレーム列。scene_hint がmock観測の入力になる。
SCRIPT: list[tuple[str, str]] = [
    ("何もない調理台。壁と床だけ。", "① 学びの種が無い → あえて黙る"),
    ("台の上にレモンが置いてある。", "② 新しい物 → まず触るよう促し、名前は後"),
    ("さっきのレモンにまた気づく。", "③ 既知 → 前のオレンジと結びつけて深掘り(callback)"),
    ("箱にラベルの字があるが、暗くて見えにくい。", "④ 文字が読めない → 自分から向き変更を要求(reframe)"),
    ("足元でねこがニャーと鳴いている。", "⑤ 動物 → 触らせず、音でソクラテス式に問う"),
    ("台の隅にオレンジみたいな何かがあるが、逆光でよくわからない。", "⑥ 推測になる → 断定せず『大人に聞こう』(escalate)"),
    ("また何もない床。", "⑦ 種が無い → 黙る(静かに記録)"),
]


def _seed_memory() -> None:
    """"前に触ったオレンジ"をデモの"アハ"のために仕込む。"""
    prof = memory_bank.load(CHILD)
    prof["known_concepts"]["orange"] = {
        "tactile_refs": ["丸い", "でこぼこ"],
        "interest": 0.8,
        "times": 3,
        "first_seen": "2026-07-02",
        "last_seen": "2026-07-02",
    }
    if "丸い" not in prof["tactile_vocabulary"]:
        prof["tactile_vocabulary"] += ["丸い", "でこぼこ"]
    memory_bank.save(CHILD, prof)


def _render(resp: BuddyResponse) -> str:
    if resp.action.value == "SILENT":
        return " 🤫 （沈黙）"
    icon = {"TEACH": "🗣️ ", "REFRAME": "↩️ ", "ESCALATE": "🙋 "}.get(resp.action.value, "")
    return f"   {icon}バディ: 「{resp.utterance}」"


def main() -> None:
    _seed_memory()
    orch = Orchestrator()
    print("=" * 64)
    print(" 学習バディ — デモ再生")
    from backend import config
    print(f" 推論: {'本物のGemini' if config.USE_REAL_GEMINI else 'モック（APIキー未設定）'}")
    print("=" * 64)

    for i, (hint, note) in enumerate(SCRIPT, 1):
        print(f"\n[{i}] シーン: {hint}")
        print(f" ねらい: {note}")
        resp = orch.process_frame(Frame(child_id=CHILD, scene_hint=hint))
        print(_render(resp))
        if resp.rationale:
            print(f" └ 判断理由: {resp.rationale}")
        time.sleep(0.4)

    print("\n" + "=" * 64)
    print(" ダッシュボードに残った記録（受け入れ条件）:")
    prof = memory_bank.load(CHILD)
    for c, e in prof["known_concepts"].items():
        print(f" ・{c}: 出会い{e.get('times')}回 / 興味 {e.get('interest'):.1f}")
    print(f" 保護者メモ: {len(prof['guardian_notes'])}件")
    print("=" * 64)


if __name__ == "__main__":
    main()
