import { useCallback, useEffect, useRef, useState } from 'react'
import { CHILD_ID, getHealth, sendFrame } from './api.js'
import { BUILD, DEMO_SCRIPT } from './constants.js'
import { useSpeech } from './useSpeech.js'
import { useCamera } from './useCamera.js'
import { useConverse } from './useConverse.js'
import { useWakeWord } from './useWakeWord.js'
import {
  earconFound,
  earconScan,
  earconTouch,
  hapticTouch,
  unlockAudio,
} from './earcon.js'

// 一つ見つけて教えたあと、触って確かめる時間(この間カメラは止まる)
const EXPLORE_MS = 6000

// 見えない子がカメラを向けやすいよう、何も映らない時に順に促す探索ガイド。
const SCAN_HINTS = [
  'まわりを ゆっくり 見回してみようか。',
  'カメラを そっと 右や 左に 動かしてみて。',
  '手元や 机の上も 映してみようか。',
]

// ひとつ教え終わったときの締めの言葉。これを言ってから次を探し始める。
const CLOSING_LINES = [
  'うん、よく さわれたね。これで だいじょうぶ。つぎを さがそうね。',
  'すてきに 見つけられたね。じゃあ、つぎに いこうか。',
  'ありがとう。これは おしまい。また あたらしいもの、さがそう。',
]
const closingLine = (i) => CLOSING_LINES[i % CLOSING_LINES.length]

// ハンズフリー: 声でカメラを開始・停止する合言葉(ボタンを探せない子のため)
const WAKE_WORDS = ['バディ', 'ばでぃ', 'ばで', 'buddy', 'はじめ', 'スタート', 'すたーと']
const STOP_WORDS = [
  'おしまい', 'おわり', 'ストップ', 'すとっぷ', 'とまって', 'とめて', 'やめて',
  'ばいばい', 'バイバイ',
]
const hasWord = (text, words) => {
  const t = (text || '').toLowerCase()
  return words.some((w) => t.includes(w.toLowerCase()))
}
import Header from './components/Header.jsx'
import BuddyStage from './components/BuddyStage.jsx'
import SceneComposer from './components/SceneComposer.jsx'
import CameraView from './components/CameraView.jsx'
import EventTimeline from './components/EventTimeline.jsx'
import GuardianDashboard from './components/GuardianDashboard.jsx'

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

// 通常UIはカメラのみ。シミュレーション(テキストでシーンを送る開発/検証用)は
// URLに ?sim を付けた時だけ裏で出す。本番の子ども向け画面には出さない。
const DEV_SIM =
  typeof window !== 'undefined' &&
  new URLSearchParams(window.location.search).has('sim')

export default function App() {
  const [health, setHealth] = useState(null)
  const [view, setView] = useState('explore') // explore(こども) | guardian(保護者)
  const [mode, setMode] = useState('camera') // camera | sim
  const [response, setResponse] = useState(null)
  const [thinking, setThinking] = useState(false)
  const [events, setEvents] = useState([])
  const [busy, setBusy] = useState(false)
  const { speak, cancel: cancelSpeech, prime, setServerTTS, enabled: speechOn, setEnabled } =
    useSpeech()
  const live = useConverse() // 自動の音声会話(Liveを使わないHTTP構成)
  const [audioReady, setAudioReady] = useState(false) // 一度でも音声解錠したか
  const [handsFree, setHandsFree] = useState(true) // 声で開始・停止(ウェイクワード)
  const wakeCooldownRef = useRef(0)

  // 探索ガイド用: 連続で何も映らなかった回数と、前回ヒントの時刻・番号
  const silentStreak = useRef(0)
  const lastHintAt = useRef(0)
  const hintIndex = useRef(0)
  const closeIndex = useRef(0)
  // onCameraFrame から camera.pause/resume を呼ぶための参照(循環回避)
  const cameraRef = useRef(null)

  useEffect(() => {
    getHealth()
      .then((h) => {
        setHealth(h)
        setServerTTS(!!h.tts) // 柔らかいGemini音声が使えるなら有効化
      })
      .catch(() => setHealth({ gemini: 'mock' }))
  }, [setServerTTS])

  // 1フレーム(カメラ画像 or シーン文)を送って結果を反映する共通処理。
  const runFrame = useCallback(
    async ({ label, sceneHint = null, imageB64 = null, orientation = null }) => {
      setThinking(true)
      try {
        const resp = await sendFrame({ sceneHint, imageB64, orientation })
        setResponse(resp)
        // 見えない子への非視覚フィードバック(音+触覚)。画面表示は保護者向け補助。
        if (resp.action === 'TEACH' && resp.touch_ok) {
          earconTouch() // 「さわってごらん」の音
          hapticTouch() // 端末を振動させ、手をのばす合図を体に伝える
        } else if (resp.action !== 'SILENT') {
          earconFound() // 触れない対象/向き変更など: まず「何かある」を音で
        }
        // 発話は呼び出し側(モード別)で行う。カメラは発話終了まで待って一時停止する。
        // 沈黙はタイムラインに積むとうるさいので、発話/行動があった時だけ記録
        if (resp.action !== 'SILENT') {
          setEvents((prev) => [
            { id: Date.now() + Math.random(), scene: label, ...resp },
            ...prev,
          ])
        }
        return resp
      } catch (e) {
        setResponse({
          action: 'ESCALATE',
          utterance: 'サーバに繋がりません。バックエンドを起動してね。',
          rationale: String(e),
        })
        return null
      } finally {
        setThinking(false)
      }
    },
    []
)

  // カメラからの自動フレーム。一つ見つけたら止めて、話し終わり＋触る時間のあと再開。
  const onCameraFrame = useCallback(
    async ({ imageB64, orientation }) => {
      const resp = await runFrame({ label: '📷 カメラ', imageB64, orientation })
      if (!resp) return

      if (resp.action === 'TEACH') {
        // 一度にひとつ: 見つけたら止める → TTSで一言(UIと同じ文) → Liveで聞く。
        // ※Liveに最初の一言を言わせると1ターンでセッションが閉じる(実測)ため、
        //   一言はTTS、Liveは「子どもの声を聞いて返す」専任にする。
        silentStreak.current = 0
        cameraRef.current?.pause()
        await speak(resp.utterance) // 柔らかい声で教える(表示と一致)
        // あいさつ中にカメラを止めたら、会話には入らずここで終わる。
        if (!cameraRef.current?.active) return resp
        // 会話モード: 子どもが話せば返事、15秒しずかなら閉じて次へ
        const reason = await new Promise((resolve) =>
          live.start({
            childId: CHILD_ID,
            concept: resp.concept,
            opening: resp.utterance, // 会話の文脈として渡す(もう言った)
            speak, // 返事も同じ柔らかい声で(表示=音声)
            onTranscript: (text) =>
              setResponse((prev) => (prev ? { ...prev, utterance: text } : prev)),
            onClose: resolve,
          })
        )
        // 会話中にカメラを止めた場合は、締めの言葉も言わず・再開もしない。
        if (cameraRef.current?.active) {
          if (reason === 'error') {
            // 会話が始められない時(マイク不可など)は触って確かめる時間だけ取る
            await sleep(EXPLORE_MS)
          }
          await speak(closingLine(closeIndex.current++)) // 「これで大丈夫。次を探そうね」
          earconScan()
          cameraRef.current.resume()
        }
      } else if (resp.action !== 'SILENT') {
        // 向き変更/大人へ: 話すだけで探索は続ける
        silentStreak.current = 0
        await speak(resp.utterance)
      } else {
        // 何も映っていない → しばらく続いたら向け直しを促す(カメラ照準の補助)
        silentStreak.current += 1
        const now = Date.now()
        if (silentStreak.current >= 3 && now - lastHintAt.current > 12000) {
          earconScan()
          speak(SCAN_HINTS[hintIndex.current % SCAN_HINTS.length])
          hintIndex.current += 1
          lastHintAt.current = now
          silentStreak.current = 0
        }
      }
      return resp
    },
    [runFrame, speak, live]
)
  const camera = useCamera({ onFrame: onCameraFrame })
  cameraRef.current = camera

  // カメラ開始タップで音声(TTS/効果音)を解錠し、マイク許可も先に取る(モバイル対策)。
  // これで後の自動音声会話・ウェイクワード聞き取りがタップ無しでも始められる。
  const primeAudio = useCallback(() => {
    unlockAudio()
    prime()
    setAudioReady(true) // 以後はハンズフリー(声で開始・停止)を有効化できる
    // マイク許可を先に取得(すぐ止める)。後の自動会話をスムーズにする。
    navigator.mediaDevices
      ?.getUserMedia({ audio: true })
      .then((s) => s.getTracks().forEach((t) => t.stop()))
      .catch(() => {})
  }, [prime])

  // ウェイクワードの聞き取り。「バディ」で開始・「おしまい」で停止(ハンズフリー)。
  const handleWakePhrase = useCallback(
    (text) => {
      const now = Date.now()
      if (now - wakeCooldownRef.current < 2500) return // 連続ヒットの多重発火を防ぐ
      const cam = cameraRef.current
      if (!cam) return
      if (!cam.active && hasWord(text, WAKE_WORDS)) {
        wakeCooldownRef.current = now
        primeAudio()
        cam.start()
      } else if (cam.active && hasWord(text, STOP_WORDS)) {
        wakeCooldownRef.current = now
        cam.stop()
      }
    },
    [primeAudio]
)
  const wake = useWakeWord({ onPhrase: handleWakePhrase })

  // 会話中(マイク使用)はウェイクワード聞き取りを止め、終わったら再開。
  // ハンズフリーONで音声解錠済みなら、探索/停止中はずっと「バディ」を待つ。
  const conversing = live.state === 'active' || live.state === 'connecting'
  useEffect(() => {
    if (handsFree && wake.supported && audioReady && !conversing) wake.resume()
    else wake.pause()
  }, [handsFree, wake.supported, audioReady, conversing, wake.resume, wake.pause])

  // カメラを終了したら、進行中の会話も止めてバディを黙らせる(停止=完全終了)。
  useEffect(() => {
    if (!camera.active && conversing) live.stop()
    if (!camera.active) cancelSpeech()
  }, [camera.active, conversing, live.stop, cancelSpeech])

  // シミュレーション(テキスト/チップ)からの手動フレーム
  const handleSend = useCallback(
    async (scene) => {
      setBusy(true)
      const resp = await runFrame({ label: scene, sceneHint: scene })
      if (resp?.utterance) speak(resp.utterance)
      setBusy(false)
    },
    [runFrame, speak]
)

  const playDemo = useCallback(async () => {
    setBusy(true)
    prime() // ボタン操作で解錠
    for (const scene of DEMO_SCRIPT) {
      const resp = await runFrame({ label: scene, sceneHint: scene })
      await speak(resp?.utterance || '')
      await sleep(800)
    }
    setBusy(false)
  }, [runFrame, speak, prime])

  const switchMode = (m) => {
    if (m === mode) return
    if (m === 'sim') camera.stop()
    setMode(m)
  }

  return (
    <div className="app">
      <Header
        speechOn={speechOn}
        onToggleSpeech={() => setEnabled((v) => !v)}
      />

      {/* こども用(探検)と保護者用(ダッシュボード)を分離する最上位の切替 */}
      <div className="view-switch" role="tablist">
        <button
          role="tab"
          aria-selected={view === 'explore'}
          className={'view-tab' + (view === 'explore' ? ' active' : '')}
          onClick={() => setView('explore')}
        >
 🧭 たんけん
        </button>
        <button
          role="tab"
          aria-selected={view === 'guardian'}
          className={'view-tab' + (view === 'guardian' ? ' active' : '')}
          onClick={() => setView('guardian')}
        >
 👪 保護者
        </button>
      </div>

      {view === 'explore' ? (
        <>
          {/* モード切替は隠し(?sim時のみ)。通常はカメラ固定。 */}
          {DEV_SIM && (
            <div className="mode-tabs">
              <button
                className={'mode-tab' + (mode === 'camera' ? ' active' : '')}
                onClick={() => switchMode('camera')}
              >
 📷 カメラ
              </button>
              <button
                className={'mode-tab' + (mode === 'sim' ? ' active' : '')}
                onClick={() => switchMode('sim')}
              >
 ✍️ シミュレーション
              </button>
            </div>
)}

          {/* 読み上げOFF時のみ画面読み上げ(VoiceOver等)に委ねる=二重読み防止 */}
          <BuddyStage
            response={response}
            thinking={thinking}
            liveState={live.state}
            liveStats={live.stats}
            liveError={live.error}
            announce={!speechOn}
          />

          <div style={{ height: '1.1rem' }} />

          {DEV_SIM && mode === 'sim' ? (
            <SceneComposer onSend={handleSend} onPlayDemo={playDemo} busy={busy} />
) : (
            <CameraView
              camera={camera}
              onStart={primeAudio}
              handsFree={handsFree}
              onToggleHandsFree={() => setHandsFree((v) => !v)}
              wakeSupported={wake.supported}
            />
)}

          <div style={{ height: '1.1rem' }} />

          <EventTimeline items={events} />
        </>
) : (
        <GuardianDashboard />
)}

      <p className="footnote">{BUILD}</p>
    </div>
)
}
