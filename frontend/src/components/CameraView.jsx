const STATUS_LABEL = {
  idle: 'カメラ停止中',
  watching: '👀 見守り中…',
  still: '🤫 変化なし（送信せず）',
  sending: '📤 判断中…',
  paused: '🎙️ おはなし中…（しずかが続くと次へ）',
}

// スマホの背面カメラでまわりを見続ける画面。
export default function CameraView({
  camera,
  onStart,
  handsFree = false,
  onToggleHandsFree,
  wakeSupported = false,
}) {
  const { videoRef, active, error, status, start, stop } = camera

  // 開始タップの中で音声を解錠してからカメラ起動(モバイルのTTS対策)
  const handleStart = () => {
    onStart?.()
    start()
  }

  return (
    <section className="card camera">
      <h2 className="section-title">カメラで探検</h2>

      <div className="camera-frame">
        <video
          ref={videoRef}
          playsInline
          muted
          autoPlay
          className={active ? 'on' : 'off'}
        />
        {!active && (
          <div className="camera-placeholder">
            <div className="cam-icon">📷</div>
            <p>背面カメラでまわりを映すと、バディが学びの種を探します</p>
          </div>
)}
        {active && (
          <div className={'cam-status ' + status}>{STATUS_LABEL[status]}</div>
)}
      </div>

      <div className="camera-controls">
        {!active ? (
          <button className="btn" onClick={handleStart}>
 ● カメラを開始
          </button>
) : (
          <button className="btn ghost" onClick={stop}>
 ■ 停止
          </button>
)}
      </div>

      {wakeSupported && (
        <div className="handsfree-row">
          <button
            className={'toggle-pill' + (handsFree ? ' on' : '')}
            onClick={onToggleHandsFree}
            role="switch"
            aria-checked={handsFree}
          >
            <span className="tp-icon" aria-hidden="true">
              🎙️
            </span>
            <span className="tp-label">声で操作</span>
            <span className="tp-state">{handsFree ? 'ON' : 'OFF'}</span>
          </button>
        </div>
)}

      {error && <p className="cam-error">⚠️ {error}</p>}
    </section>
)
}
