import { useCallback, useEffect, useRef, useState } from 'react'
import { getAudioContext } from './earcon.js'

// バディの発話。まず Gemini TTS(柔らかい声)を鳴らし、失敗時はブラウザ内蔵TTSへ。
// モバイルはユーザー操作なしに発話できないため、prime()で解錠する。
export function useSpeech() {
  const [enabled, setEnabled] = useState(true)
  const [speaking, setSpeaking] = useState(false)
  const voiceRef = useRef(null)
  const enabledRef = useRef(true)
  const serverTTSRef = useRef(false) // /tts が使えるか(health由来)
  const curSourceRef = useRef(null)

  useEffect(() => {
    enabledRef.current = enabled
  }, [enabled])

  useEffect(() => {
    if (!('speechSynthesis' in window)) return
    const pick = () => {
      const ja = speechSynthesis.getVoices().find((v) => v.lang?.startsWith('ja'))
      if (ja) voiceRef.current = ja
    }
    pick()
    speechSynthesis.onvoiceschanged = pick
  }, [])

  const setServerTTS = useCallback((v) => {
    serverTTSRef.current = !!v
  }, [])

  // ユーザー操作(カメラ開始のタップ等)の中で呼び、モバイルの発話を解錠する。
  const prime = useCallback(() => {
    try {
      getAudioContext() // TTS再生用の文脈を解錠
    } catch {
      /* noop */
    }
    if (!('speechSynthesis' in window)) return
    try {
      speechSynthesis.resume()
      const u = new SpeechSynthesisUtterance('')
      u.volume = 0
      speechSynthesis.speak(u)
    } catch {
      /* noop */
    }
  }, [])

  // 柔らかいGemini音声で鳴らす。成功すれば true を返す。
  const speakServer = useCallback(async (text) => {
    const r = await fetch('/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    })
    if (!r.ok || r.status === 204) return false
    const type = r.headers.get('content-type') || ''
    if (!type.includes('audio')) return false
    const buf = await r.arrayBuffer()
    const ctx = getAudioContext()
    const audio = await ctx.decodeAudioData(buf)
    return await new Promise((resolve) => {
      const src = ctx.createBufferSource()
      src.buffer = audio
      src.connect(ctx.destination)
      curSourceRef.current = src
      setSpeaking(true)
      src.onended = () => {
        setSpeaking(false)
        resolve(true)
      }
      src.start()
    })
  }, [])

  // ブラウザ内蔵TTS(フォールバック)。終了で解決。
  const speakBrowser = useCallback((text) => {
    return new Promise((resolve) => {
      if (!('speechSynthesis' in window)) {
        setTimeout(resolve, Math.min(9000, Math.max(2500, text.length * 110)))
        return
      }
      speechSynthesis.cancel()
      speechSynthesis.resume()
      const u = new SpeechSynthesisUtterance(text)
      u.lang = 'ja-JP'
      u.rate = 0.94
      u.pitch = 1.15 // 少しやわらかめ
      if (voiceRef.current) u.voice = voiceRef.current
      u.onstart = () => setSpeaking(true)
      u.onend = () => {
        setSpeaking(false)
        resolve()
      }
      u.onerror = () => {
        setSpeaking(false)
        resolve()
      }
      speechSynthesis.speak(u)
      setTimeout(resolve, Math.min(12000, Math.max(3000, text.length * 130)))
    })
  }, [])

  // 再生中の発話を即停止する(カメラ終了で会話をやめる時など)。
  const cancel = useCallback(() => {
    try {
      curSourceRef.current?.stop()
    } catch {
      /* 既に停止済み等は無視 */
    }
    curSourceRef.current = null
    try {
      if ('speechSynthesis' in window) speechSynthesis.cancel()
    } catch {
      /* noop */
    }
    setSpeaking(false)
  }, [])

  // 発話。TTSの終了(or 無効時は読了推定)で解決するPromiseを返す。
  const speak = useCallback(
    async (text) => {
      if (!enabledRef.current || !text) {
        const est = Math.min(9000, Math.max(2500, (text?.length || 0) * 110))
        await new Promise((r) => setTimeout(r, est))
        return
      }
      if (serverTTSRef.current) {
        try {
          if (await speakServer(text)) return
        } catch {
          /* フォールバックへ */
        }
      }
      await speakBrowser(text)
    },
    [speakServer, speakBrowser]
  )

  return { speak, cancel, prime, setServerTTS, speaking, enabled, setEnabled }
}
