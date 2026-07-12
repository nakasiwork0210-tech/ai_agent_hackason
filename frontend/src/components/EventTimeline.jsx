import { ACTION_META } from '../constants.js'

// 送ったシーンとバディの反応の履歴(新しいものが上)。
export default function EventTimeline({ items }) {
  return (
    <section className="card">
      <h2 className="section-title">やりとりの記録</h2>
      {items.length === 0 ? (
        <p className="empty">まだ記録がありません。シーンを送ってみましょう。</p>
      ) : (
        <div className="timeline">
          {items.map((it) => {
            const meta = ACTION_META[it.action] || ACTION_META.SILENT
            return (
              <div className="event" key={it.id}>
                <div className="marker" style={{ background: meta.color }}>
                  {meta.icon}
                </div>
                <div className="body">
                  <div className="line">
                    {it.action === 'SILENT'
                      ? '（沈黙）'
                      : it.utterance || meta.label}
                  </div>
                  <div className="sub">
                    🎬 {it.scene}
                    {it.rationale ? ` ・ ${it.rationale}` : ''}
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}
