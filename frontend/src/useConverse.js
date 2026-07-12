import { useCallback, useRef, useState } from 'react'
import { getAudioContext } from './earcon.js'

// 会話ループ(Liveを使わない構成)。最初の一言と同じ経路で回す:
//   聞く(VADで発話を切り出す) → /converse(Geminiが聞いて返事) → /tts再生 → また聞く
// ターンを考慮した静けさ判定: 聞いている時だけカウントが進み、
// 子どもが話す/考え中/返事の再生中は進まない。15秒しずかで終了。
const IDLE_MS = 15000
const MAX_MS = 120000
const VAD_START = 0.02 // 発話開始とみなすマイク音量
const VAD_END = 0.012 // これ未満が続いたら発話おわり
const END_SILENCE_BLOCKS = 12 // 約1秒(85ms×12)
const MIN_SPEECH_BLOCKS = 3 // これ未満の短い音はノイズとして捨てる
const MAX_UTTER_BLOCKS = 100 // 約8.5秒で強制区切り

export function useConverse() {
  const [state, setState] = useState('idle') // idle|active|ended|error
  const [error, setError] = useState(null)
  const [stats, setStats] = useState({ level: 0, idle: 0, phase: '-' })
  const stateRef = useRef('idle')
  const phaseRef = useRef('listening') // listening|recording|thinking|speaking
  const streamRef = useRef(null)
  const nodesRef = useRef({})
  const timerRef = useRef(null)
  const lastActivityRef = useRef(0)
  const startedAtRef = useRef(0)
  const levelRef = useRef(0)
  const closedRef = useRef(false)
  const onCloseRef = useRef(null)

  const setPhase = (s) => {
    stateRef.current = s
    setState(s)
  }

  const teardown = useCallback(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current)
      timerRef.current = null
    }
    const { source, proc, sink } = nodesRef.current
    try {
      if (proc) proc.onaudioprocess = null
    } catch {
      /* noop */
    }
    ;[source, proc, sink].forEach((n) => {
      try {
        n?.disconnect()
      } catch {
        /* noop */
      }
    })
    nodesRef.current = {}
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
  }, [])

  const finish = useCallback(
    (phase) => {
      if (closedRef.current) return
      closedRef.current = true
      teardown()
      setPhase(phase)
      const cb = onCloseRef.current
      onCloseRef.current = null
      if (cb) cb(phase)
    },
    [teardown]
  )

  const stop = useCallback(() => finish('ended'), [finish])

  const start = useCallback(
    async ({ childId, concept, opening, speak, onTranscript, onClose }) => {
      onCloseRef.current = onClose || null
      closedRef.current = false
      phaseRef.current = 'listening'
      levelRef.current = 0
      lastActivityRef.current = Date.now()
      startedAtRef.current = Date.now()
      // 直前にTTSで言った一言を履歴の先頭に(会話の文脈が繋がる)
      const history = opening ? [{ child: '', buddy: opening }] : []
      setError(null)
      setStats({ level: 0, idle: 0, phase: 'listening' })
      setPhase('active')
      try {
        const ctx = getAudioContext()
        if (ctx.state === 'suspended') await ctx.resume()
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
        })
        streamRef.current = stream
        const inRate = ctx.sampleRate
        const source = ctx.createMediaStreamSource(stream)
        const proc = ctx.createScriptProcessor(4096, 1, 1)
        const sink = ctx.createGain()
        sink.gain.value = 0 // マイクをスピーカーに出さない
        nodesRef.current = { source, proc, sink }

        // 発話の切り出しバッファ
        let preroll = [] // 直近ブロック(言い出しの頭を含めるため)
        let utter = []
        let silentBlocks = 0
        let speechBlocks = 0

        const finalize = async () => {
          phaseRef.current = 'thinking'
          const blocks = utter
          utter = []
          speechBlocks = 0
          silentBlocks = 0
          try {
            const r = await fetch('/converse', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                child_id: childId,
                concept,
                history,
                audio_b64: blocksToWavB64(blocks),
              }),
            })
            const d = r.ok ? await r.json() : null
            if (closedRef.current) return
            if (d && d.reply) {
              history.push({ child: d.heard || '', buddy: d.reply })
              if (history.length > 4) history.shift()
              if (onTranscript) onTranscript(d.reply)
              phaseRef.current = 'speaking'
              lastActivityRef.current = Date.now()
              if (speak) await speak(d.reply) // 柔らかい声で返事(表示=音声)
            }
          } catch {
            /* 応答失敗 → 聞き直しに戻る */
          }
          if (!closedRef.current) {
            phaseRef.current = 'listening'
            lastActivityRef.current = Date.now()
          }
        }

        proc.onaudioprocess = (e) => {
          const input = e.inputBuffer.getChannelData(0)
          let sum = 0
          for (let i = 0; i < input.length; i++) sum += input[i] * input[i]
          const rms = Math.sqrt(sum / input.length)
          levelRef.current = rms
          const ph = phaseRef.current
          // 考え中/返事の再生中は聞かない(スピーカーの自声を拾わない)
          if (ph === 'thinking' || ph === 'speaking') return
          const block = floatToInt16(downsample(input, inRate, 16000))
          if (ph === 'listening') {
            preroll.push(block)
            if (preroll.length > 4) preroll.shift()
            if (rms > VAD_START) {
              // 子どもが話し始めた
              phaseRef.current = 'recording'
              utter = [...preroll]
              preroll = []
              speechBlocks = 1
              silentBlocks = 0
              lastActivityRef.current = Date.now()
            }
          } else if (ph === 'recording') {
            utter.push(block)
            lastActivityRef.current = Date.now()
            if (rms > VAD_END) {
              speechBlocks += 1
              silentBlocks = 0
            } else {
              silentBlocks += 1
            }
            const ended = silentBlocks >= END_SILENCE_BLOCKS
            if ((ended && speechBlocks >= MIN_SPEECH_BLOCKS) || utter.length > MAX_UTTER_BLOCKS) {
              finalize() // 発話おわり → Geminiへ
            } else if (ended) {
              // 短すぎる音はノイズ。捨てて聞き直す
              utter = []
              speechBlocks = 0
              silentBlocks = 0
              phaseRef.current = 'listening'
            }
          }
        }
        source.connect(proc)
        proc.connect(sink)
        sink.connect(ctx.destination)

        // 番人: 聞いている時だけ静けさカウントが進む
        timerRef.current = setInterval(() => {
          if (phaseRef.current !== 'listening') lastActivityRef.current = Date.now()
          const idleMs = Date.now() - lastActivityRef.current
          setStats({
            level: Math.round(levelRef.current * 1000) / 1000,
            idle: Math.round(idleMs / 100) / 10,
            phase: phaseRef.current,
          })
          if (idleMs > IDLE_MS) finish('ended')
          else if (Date.now() - startedAtRef.current > MAX_MS) finish('ended')
        }, 400)
      } catch (e) {
        setError(micError(e))
        finish('error')
      }
    },
    [finish]
  )

  return { state, error, stats, start, stop }
}

// Int16ブロック列 → 16kHz mono WAV → base64
function blocksToWavB64(blocks) {
  let n = 0
  for (const b of blocks) n += b.length
  const pcm = new Int16Array(n)
  let off = 0
  for (const b of blocks) {
    pcm.set(b, off)
    off += b.length
  }
  const bytes = new Uint8Array(44 + pcm.length * 2)
  const dv = new DataView(bytes.buffer)
  const w = (i, s) => {
    for (let j = 0; j < s.length; j++) bytes[i + j] = s.charCodeAt(j)
  }
  w(0, 'RIFF')
  dv.setUint32(4, 36 + pcm.length * 2, true)
  w(8, 'WAVE')
  w(12, 'fmt ')
  dv.setUint32(16, 16, true)
  dv.setUint16(20, 1, true)
  dv.setUint16(22, 1, true)
  dv.setUint32(24, 16000, true)
  dv.setUint32(28, 32000, true)
  dv.setUint16(32, 2, true)
  dv.setUint16(34, 16, true)
  w(36, 'data')
  dv.setUint32(40, pcm.length * 2, true)
  new Uint8Array(bytes.buffer, 44).set(new Uint8Array(pcm.buffer))
  // base64(チャンクしてスタック溢れ回避)
  let bin = ''
  for (let i = 0; i < bytes.length; i += 8192) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192))
  }
  return btoa(bin)
}

function downsample(input, inRate, outRate) {
  if (outRate >= inRate) return input
  const ratio = inRate / outRate
  const len = Math.round(input.length / ratio)
  const out = new Float32Array(len)
  for (let i = 0; i < len; i++) {
    const start = Math.floor(i * ratio)
    const end = Math.floor((i + 1) * ratio)
    let sum = 0
    let cnt = 0
    for (let j = start; j < end && j < input.length; j++) {
      sum += input[j]
      cnt++
    }
    out[i] = cnt ? sum / cnt : input[start] || 0
  }
  return out
}

function floatToInt16(f32) {
  const out = new Int16Array(f32.length)
  for (let i = 0; i < f32.length; i++) {
    const s = Math.max(-1, Math.min(1, f32[i]))
    out[i] = s < 0 ? s * 0x8000 : s * 0x7fff
  }
  return out
}

function micError(e) {
  const name = e?.name || ''
  if (name === 'NotAllowedError') return 'マイクが許可されませんでした。'
  if (location.protocol !== 'https:' && location.hostname !== 'localhost')
    return 'マイクはHTTPS接続でのみ使えます。'
  return 'マイクを起動できませんでした: ' + (e?.message || name)
}
