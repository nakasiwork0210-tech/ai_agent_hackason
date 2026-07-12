import { useCallback, useRef, useState } from 'react'
import { getAudioContext } from './earcon.js'

// Gemini Live API との双方向音声会話。
// マイク音声を 16kHz Int16 PCM に変換して /live へ送り、返ってくる 24kHz PCM を再生する。
// 解錠済みの共有AudioContextを使う(モバイルで再生できない問題への対策)。
//
// 終了判定はターンを考慮した「静けさ」で行う:
//   子どもが話している(マイク音量) / バディの音声を受信・再生中 は活動とみなし、
//   誰も話していない静けさが IDLE_MS 続いたときだけ閉じる。
const IDLE_MS = 15000 // 「誰も話していない静けさ」がこれだけ続いたら終了
const MAX_MS = 120000 // 保険: 会話の最長時間(コスト保護)
const VAD_LEVEL = 0.02 // これ以上のマイク音量を「子どもが話している」とみなす

export function useLive() {
  const [state, setState] = useState('idle') // idle|connecting|active|ended|error
  const [error, setError] = useState(null)
  const wsRef = useRef(null)
  const streamRef = useRef(null)
  const nodesRef = useRef({ source: null, proc: null, sink: null })
  const nextTimeRef = useRef(0)
  const stateRef = useRef('idle')
  const onCloseRef = useRef(null)
  const closedRef = useRef(false)
  // ターン考慮の静けさ判定: 最後に「誰かが話していた」時刻
  const lastActivityRef = useRef(0)
  const startedAtRef = useRef(0)
  // 診断: マイク送信数 / 受信数 / マイク音量 / 静けさ秒数
  const sentRef = useRef(0)
  const recvRef = useRef(0)
  const levelRef = useRef(0)
  const statsTimerRef = useRef(null)
  const [stats, setStats] = useState({ sent: 0, recv: 0, level: 0, idle: 0 })

  const setPhase = (s) => {
    stateRef.current = s
    setState(s)
  }

  const teardown = useCallback(() => {
    if (statsTimerRef.current) {
      clearInterval(statsTimerRef.current)
      statsTimerRef.current = null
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
    nodesRef.current = { source: null, proc: null, sink: null }
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
    if (wsRef.current) {
      try {
        if (wsRef.current.readyState === 1)
          wsRef.current.send(JSON.stringify({ type: 'stop' }))
      } catch {
        /* noop */
      }
      try {
        wsRef.current.close()
      } catch {
        /* noop */
      }
      wsRef.current = null
    }
  }, [])

  // 会話終了(手動/無音/予算/エラー)を1回だけ処理し、onCloseに理由を渡す。
  const finish = useCallback(
    (phase) => {
      if (closedRef.current) return
      closedRef.current = true
      teardown()
      setPhase(phase === 'error' ? 'error' : phase === 'ended' ? 'ended' : 'idle')
      const cb = onCloseRef.current
      onCloseRef.current = null
      if (cb) cb(phase)
    },
    [teardown]
  )

  const stop = useCallback(() => finish('idle'), [finish])

  const start = useCallback(
    async ({ childId, concept, opening, onTranscript, onClose }) => {
      onCloseRef.current = onClose || null
      closedRef.current = false
      let transcript = ''
      let resetNext = false
      sentRef.current = 0
      recvRef.current = 0
      levelRef.current = 0
      lastActivityRef.current = Date.now()
      startedAtRef.current = Date.now()
      setStats({ sent: 0, recv: 0, level: 0, idle: 0 })
      setError(null)
      setPhase('connecting')
      try {
        const ctx = getAudioContext()
        if (ctx.state === 'suspended') await ctx.resume()
        // 番人: ターンを考慮した静けさ判定 + 診断値の画面反映
        statsTimerRef.current = setInterval(() => {
          // バディの音声が再生中(=バディのターン)は静けさカウントを進めない
          if (nextTimeRef.current > ctx.currentTime + 0.05) {
            lastActivityRef.current = Date.now()
          }
          const idleMs = Date.now() - lastActivityRef.current
          setStats({
            sent: sentRef.current,
            recv: recvRef.current,
            level: Math.round(levelRef.current * 1000) / 1000,
            idle: Math.round(idleMs / 100) / 10,
          })
          if (idleMs > IDLE_MS) finish('ended') // 誰も話さない静けさが続いた
          else if (Date.now() - startedAtRef.current > MAX_MS) finish('ended')
        }, 400)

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
        nextTimeRef.current = 0

        const proto = location.protocol === 'https:' ? 'wss' : 'ws'
        const ws = new WebSocket(`${proto}://${location.host}/live`)
        ws.binaryType = 'arraybuffer'
        wsRef.current = ws

        ws.onopen = () =>
          ws.send(
            JSON.stringify({ type: 'start', child_id: childId, concept, opening })
          )
        ws.onmessage = (ev) => {
          if (typeof ev.data === 'string') {
            const m = JSON.parse(ev.data)
            if (m.type === 'ready') {
              setPhase('active')
              lastActivityRef.current = Date.now()
            } else if (m.type === 'transcript') {
              // 実際に話した文字。UIをこれに合わせる(表示=音声)
              if (resetNext) {
                transcript = ''
                resetNext = false
              }
              transcript += m.text
              if (onTranscript) onTranscript(transcript)
            } else if (m.type === 'turn_end') {
              resetNext = true // 次の発話で表示をリセット
            } else if (m.type === 'end') finish('ended')
            else if (m.type === 'error') {
              setError(m.message || 'エラー')
              finish('error')
            }
            return
          }
          recvRef.current += 1
          playChunk(ev.data, ctx, nextTimeRef)
          lastActivityRef.current = Date.now() // バディのターン = 活動中
        }
        ws.onerror = () => setError('接続エラー')
        ws.onclose = () => finish(stateRef.current === 'error' ? 'error' : 'ended')

        proc.onaudioprocess = (e) => {
          if (!wsRef.current || wsRef.current.readyState !== 1) return
          const input = e.inputBuffer.getChannelData(0)
          // マイク音量(RMS)を診断用に記録: 0のままなら"拾えていない"
          let sum = 0
          for (let i = 0; i < input.length; i++) sum += input[i] * input[i]
          levelRef.current = Math.sqrt(sum / input.length)
          // 子どもが話している間は静けさカウントを止める(子どものターン)
          if (levelRef.current > VAD_LEVEL) lastActivityRef.current = Date.now()
          // Gemini Live は自前でエコー/割り込みを扱うので、常に送る(半二重はしない)
          const down = downsample(input, inRate, 16000)
          wsRef.current.send(floatToInt16(down).buffer)
          sentRef.current += 1
        }
        source.connect(proc)
        proc.connect(sink)
        sink.connect(ctx.destination)
      } catch (e) {
        setError(micError(e))
        finish('error')
      }
    },
    [finish]
  )

  return { state, error, stats, start, stop }
}

// 受信した 24kHz Int16 PCM を Web Audio で順番に再生
const PLAY_LEAD = 0.15 // 先頭の余白(秒)。頭切れ防止＋スケジュール安定
function playChunk(arrayBuffer, ctx, nextTimeRef) {
  const int16 = new Int16Array(arrayBuffer)
  if (int16.length === 0) return
  if (ctx.state === 'suspended') ctx.resume() // 念のため解錠
  const f32 = new Float32Array(int16.length)
  for (let i = 0; i < int16.length; i++) f32[i] = int16[i] / 32768
  const buf = ctx.createBuffer(1, f32.length, 24000)
  buf.getChannelData(0).set(f32)
  const src = ctx.createBufferSource()
  src.buffer = buf
  src.connect(ctx.destination)
  // 遅れている(初回や無音明けを含む)ときは少し先に置いて頭切れを防ぐ
  if (nextTimeRef.current < ctx.currentTime + 0.02) {
    nextTimeRef.current = ctx.currentTime + PLAY_LEAD
  }
  const startAt = nextTimeRef.current
  src.start(startAt)
  nextTimeRef.current = startAt + buf.duration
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
    return 'マイクはHTTPS接続でのみ使えます（スマホ実機はデプロイ先URLで開いてください）。'
  return 'マイクを起動できませんでした: ' + (e?.message || name)
}
