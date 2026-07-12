import { useCallback, useEffect, useState } from 'react'
import { getDiscoveries } from '../api.js'

// 保護者ダッシュボード(こども用画面から分離)。
// 「発見したものごと」に、バディの説明と 子ども↔バディ の会話を辿れる。
export default function GuardianDashboard() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState({}) // concept -> 展開中か

  const load = useCallback(() => {
    setLoading(true)
    getDiscoveries()
      .then(setData)
      .catch(() => setData({ items: [], guardian_notes: [] }))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const items = data?.items || []
  const notes = data?.guardian_notes || []
  const toggle = (c) => setOpen((o) => ({ ...o, [c]: !o[c] }))

  return (
    <section className="guardian">
      <div className="guardian-head">
        <div>
          <h2 className="section-title" style={{ margin: 0 }}>
            保護者ダッシュボード
          </h2>
          <p className="guardian-sub">
            見つけたものと、その子とバディの会話を ふりかえれます。
          </p>
        </div>
        <button className="chip" onClick={load} title="最新化">
          ↻ 更新
        </button>
      </div>

      <div className="guardian-stats">
        <div className="gstat">
          <span className="gstat-num">{items.length}</span>
          <span className="gstat-label">見つけたもの</span>
        </div>
        <div className="gstat">
          <span className="gstat-num">
            {items.reduce((a, it) => a + (it.turn_count || 0), 0)}
          </span>
          <span className="gstat-label">会話のラリー</span>
        </div>
        <div className="gstat">
          <span className="gstat-num">
            {items.filter((it) => it.review).length}
          </span>
          <span className="gstat-label">復習した</span>
        </div>
      </div>

      {loading && items.length === 0 ? (
        <p className="empty">よみこみ中…</p>
      ) : items.length === 0 ? (
        <p className="empty">
          まだ発見がありません。カメラで まわりを 映してみましょう。
        </p>
      ) : (
        <div className="discovery-list">
          {items.map((it) => {
            const isOpen = !!open[it.concept]
            const interest = Math.round((it.interest || 0) * 100)
            return (
              <div className={'discovery' + (isOpen ? ' open' : '')} key={it.concept}>
                <button
                  className="discovery-head"
                  onClick={() => toggle(it.concept)}
                  aria-expanded={isOpen}
                >
                  <span className="discovery-title">
                    <span className="discovery-name">{it.concept}</span>
                    {it.review && <span className="tag tag-review">🔁 復習</span>}
                    {it.touchable === false && (
                      <span className="tag tag-care">🚫 触らない</span>
                    )}
                    {it.touchable === true && (
                      <span className="tag tag-touch">🖐️ 触れた</span>
                    )}
                  </span>
                  <span className="discovery-meta">
                    💬 {it.turn_count} ・ {it.times}回
                    <span className="chev" aria-hidden="true">
                      {isOpen ? '▾' : '▸'}
                    </span>
                  </span>
                </button>

                {isOpen && (
                  <div className="thread">
                    {it.thread.length === 0 ? (
                      <p className="empty">まだ会話がありません。</p>
                    ) : (
                      it.thread.map((t, i) => (
                        <div
                          key={i}
                          className={
                            'bubble ' + (t.role === 'child' ? 'from-child' : 'from-buddy')
                          }
                        >
                          <span className="bubble-who">
                            {t.role === 'child'
                              ? '子ども'
                              : t.kind === 'teach'
                              ? t.review
                                ? 'バディ（復習）'
                                : 'バディ（しょうかい）'
                              : 'バディ'}
                          </span>
                          <span className="bubble-text">{t.text}</span>
                        </div>
                      ))
                    )}
                    {interest > 0 && (
                      <div className="thread-foot">
                        きょうみ
                        <span className="meter">
                          <span style={{ width: interest + '%' }} />
                        </span>
                        {interest}%
                        {it.tactile_refs?.length > 0 && (
                          <span className="tactile">
                            ・ 手ざわり: {it.tactile_refs.join('・')}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}

      {notes.length > 0 && (
        <div className="guardian-notes">
          <h3 className="section-title">大人への連絡</h3>
          {notes.map((n, i) => (
            <div className="event" key={i} style={{ marginBottom: '0.5rem' }}>
              <div className="marker" style={{ background: 'var(--escalate)' }}>
                🙋
              </div>
              <div className="body">
                <div className="line" style={{ fontSize: '0.85rem' }}>
                  {n.note}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
