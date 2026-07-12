// 保護者・TVI向けダッシュボード(受け入れ条件: 記録されること)。
export default function Dashboard({ data, onRefresh }) {
  const profile = data?.profile
  const concepts = profile ? Object.entries(profile.known_concepts || {}) : []
  const notes = profile?.guardian_notes || []

  return (
    <section className="card">
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
        }}
      >
        <h2 className="section-title" style={{ margin: 0 }}>
 保護者ダッシュボード
        </h2>
        <button
          className="chip"
          onClick={onRefresh}
          style={{ marginTop: 0 }}
          title="最新化"
        >
 ↻ 更新
        </button>
      </div>

      <div style={{ marginTop: '0.9rem' }}>
        {concepts.length === 0 ? (
          <p className="empty">まだ出会った概念がありません。</p>
) : (
          concepts.map(([name, e]) => {
            const interest = Math.round((e.interest || 0) * 100)
            return (
              <div className="concept-row" key={name}>
                <span className="concept-name">{name}</span>
                <div className="meter">
                  <span style={{ width: interest + '%' }} />
                </div>
                <span className="concept-meta">
                  {e.times}回 / {interest}%
                </span>
              </div>
)
          })
)}
      </div>

      {notes.length > 0 && (
        <div style={{ marginTop: '1rem' }}>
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
