export default function Header({ speechOn, onToggleSpeech }) {
  return (
    <header className="header">
      <div className="brand">
        <div className="logo">
          <img className="logo-img" src="/logo-mark.png" alt="みつける" />
        </div>
        <div className="brand-text">
          <h1>みつける</h1>
          <p>見えない子の「学びと探検」に寄り添う音声AI</p>
        </div>
      </div>

      <div className="header-badges">
        <button
          className="badge badge-btn"
          onClick={onToggleSpeech}
          title="読み上げ切替"
          aria-pressed={speechOn}
        >
          <span aria-hidden="true">{speechOn ? '🔊' : '🔈'}</span>
          <span className="badge-label">{speechOn ? '読み上げON' : '読み上げOFF'}</span>
        </button>
      </div>
    </header>
)
}
