import { ACTION_META } from '../constants.js'

// バディの現在状態を大きく見せるステージ。沈黙も"見せ場"として表現。
// announce=true のとき、発話を画面読み上げ(VoiceOver等)にも渡す。
// liveState: 自動音声会話の状態(connecting|active|…)。会話中は声で返す案内を出す。
export default function BuddyStage({
  response,
  thinking,
  liveState = 'idle',
  liveStats = null,
  liveError = null,
  announce = false,
}) {
  const action = response?.action
  const meta = ACTION_META[action]
  const conversing = liveState === 'active' || liveState === 'connecting'
  const orbState = thinking || conversing ? 'speaking' : meta?.orb || 'silent'
  const isSilent = action === 'SILENT'
  // 「まず触る」案内はバックエンドの安全ゲート(touch_ok)を正とする(TVI原則①)。
  // 生き物・危険物・称賛では出さない。
  const showTouch = action === 'TEACH' && response?.touch_ok === true

  return (
    <section
      className="card stage"
      role="status"
      aria-live={announce ? 'assertive' : 'off'}
      aria-atomic="true"
      aria-label="バディの発話"
    >
      <div className={'orb ' + orbState} aria-hidden="true" />

      {!response && !thinking && (
        <p className="utterance muted">
          カメラで まわりを 映すと、バディが 見つけて 話しかけます
        </p>
      )}

      {thinking && <p className="utterance muted">…考えています</p>}

      {response && !thinking && (
        <>
          <p className={'utterance' + (isSilent ? ' muted' : '')}>
            {isSilent ? '🤫 （いまは、あえて黙る）' : response.utterance}
          </p>

          {/* 間隔反復の復習(ひさしぶりの再会 → 思い出す問いかけ) */}
          {response.review && !conversing && (
            <span className="action-chip" style={{ background: 'var(--reframe)' }}>
              🔁 ふくしゅう
            </span>
          )}

          {/* 会話中の合図(会話中は「教える」チップより優先) */}
          {conversing ? (
            <div className="talk-badge">
              <span className="talk-dot" aria-hidden="true" />
              {liveState === 'connecting' ? 'つないでいます…' : '声で返してね'}
            </div>
          ) : (
            meta && (
              <span className="action-chip" style={{ background: meta.color }}>
                {meta.icon} {meta.label}
              </span>
            )
          )}

          {/* 会話の診断: 一度でも会話を試みたら状態を出し続ける(原因の切り分け用) */}
          {liveState !== 'idle' && liveStats && (
            <p className="live-debug" aria-hidden="true">
              会話:{liveState} ／{' '}
              {{
                listening: '👂 きいてる',
                recording: '🗣️ 声をきいてる',
                thinking: '🤔 かんがえ中',
                speaking: '🔊 はなし中',
              }[liveStats.phase] || liveStats.phase}{' '}
              ／ 🎤 {liveStats.level} ／ しずか {liveStats.idle}s/15s
              {liveError ? ` ／ ⚠️ ${liveError}` : ''}
            </p>
          )}

          {showTouch && (
            <div className="touch-guide">
              <span className="touch-hand" aria-hidden="true">
                🖐️
              </span>
              手を のばして、そっと さわってみよう
            </div>
          )}
          {response.rationale && !conversing && (
            <p className="rationale">なぜ？ — {response.rationale}</p>
          )}
        </>
      )}
    </section>
  )
}
