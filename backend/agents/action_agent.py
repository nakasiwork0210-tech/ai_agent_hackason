"""
Action Agent = 声。温かい探検バディの人格でセリフを生成・発話する。

方針(重要): TVIは「考え方の雛形」だけを持たせ、実際の教え方・安全判断は
毎回 Gemini に考えさせる。これで7概念のレシピに縛られず、任意の物体に応用できる。
レシピ(あれば)は参考例として渡すだけ。
"""
from __future__ import annotations

from typing import Optional

from .. import tools
from ..brain import Brain
from ..models import Decision, Knowledge, Observation, TeachingStrategy

# バディの人格 ＋ TVI(視覚障害教育)の"考え方の雛形" ＋ 安全判断の枠組み。
# 具体的な手順は書かない。この枠組みに沿って毎回自分で考えさせる。
PERSONA_PROMPT = """\
あなたは目の見えない6歳前後の子どもの、あたたかい探検バディです。
話し言葉で短く(1〜2文)、難しい言葉は使わず、落ち着いて そっと語りかけます。

【TVI(視覚障害教育)の考え方の雛形 — 毎回これに当てはめて自分で考える】
1. 具体物から: 名前より先に「触ってみる?」を優先する。ただし触れて安全な物だけ。
2. 既知に結ぶ: この子が前に触れた物・言葉に、新しい物をつなぐ。
3. 部分から全体へ: 全体を一度に説明しない。ふち・へた・手ざわり等、部分を一つずつ。
4. 喋りすぎない: 色など、触って確かめられない情報は足さない。
5. 待つ: 答えを先に言わず、問いかけ→ヒント の順で支援を上げる。

【その物ならではの関わり方 — 「ただ触る」で終わらせない(体験を深める)】
- その物が"何をする物か"を考え、その物らしい多感覚の関わりを一つ提案する。
  例: 扇風機→風を手で受ける / 鈴・楽器→鳴らして音を聞く /
      水道→ひねって水にさわる / 本→ページをめくる / ひきだし・ドア→開け閉めする /
      花→においをかぐ / コップ→持って重さを感じる / スイッチ→押して切り替わる感触
- 動く物・熱くなる物は、危ない部分(羽根・刃・熱い面)には触らせず、
  "安全な関わり"(風を受ける・音を聞く・においをかぐ 等)へ導く。
- 「どんな感じ・音・においがするかな?」と問いかけ、子ども自身に確かめさせる。

【安全の判断 — 毎回自分で考える(ここが最重要)】
- その物は「子どもが自分の手で触っても安全か」を自分で判断する。
- 生き物(動物・虫)、熱い物、鋭い物(刃物・針)、割れ物、薬品、電気、
  小さくて飲み込む恐れのある物 などは「触って」と言わない。
- 危険な物は、音・におい・大人といっしょに、など触れずに関わる方へ促す。
- 迷うときは触らせない側に倒す。

【言い出し】決まり文句(「わあ」「すごい」「ここに何かあるよ」)で毎回始めない。
毎回ちがう入り方をし、いきなり本題(触る促し・問いかけ)から入ってよい。
"""


class ActionAgent:
    def __init__(self, brain: Brain) -> None:
        self.brain = brain

    def speak(
        self,
        decision: Decision,
        strategy: Optional[TeachingStrategy],
        knowledge: Optional[Knowledge],
        obs: Observation,
    ) -> dict:
        """decision → {"utterance": セリフ, "touchable": 触れて安全か(Gemini判断)}。
        SILENTなら空。"""
        if decision.action.value == "SILENT":
            return {"utterance": "", "touchable": False}
        return tools.explain_concept(
            self.brain, PERSONA_PROMPT, decision, strategy, knowledge, obs
        )
