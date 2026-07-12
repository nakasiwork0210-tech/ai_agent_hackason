import { useState } from 'react'
import { SCENE_PRESETS } from '../constants.js'

// カメラの代わりにシーンをテキストで送る(端末ゲート→フレーム送信 の代替)。
export default function SceneComposer({ onSend, onPlayDemo, busy }) {
  const [text, setText] = useState('台の上にレモンが置いてある。')

  const submit = () => {
    const t = text.trim()
    if (t) onSend(t)
  }

  return (
    <section className="card">
      <h2 className="section-title">シーンを送る（カメラの代わり）</h2>
      <div className="composer-row">
        <input
          className="scene"
          value={text}
          placeholder="例: 台の上にレモンが置いてある"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && submit()}
        />
        <button className="btn" onClick={submit} disabled={busy}>
 送信
        </button>
      </div>

      <div className="chips">
        {SCENE_PRESETS.map((p) => (
          <button
            key={p.label}
            className="chip"
            onClick={() => {
              setText(p.hint)
              onSend(p.hint)
            }}
            disabled={busy}
          >
            <span className="emoji">{p.emoji}</span>
            {p.label}
          </button>
))}
      </div>

      <div style={{ marginTop: '1rem' }}>
        <button className="btn ghost" onClick={onPlayDemo} disabled={busy}>
 ▶ デモ全再生（90秒台本）
        </button>
      </div>
    </section>
)
}
