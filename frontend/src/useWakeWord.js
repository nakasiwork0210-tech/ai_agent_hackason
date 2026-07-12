import { useCallback, useEffect, useRef, useState } from 'react'

// ハンズフリー起動のためのウェイクワード聞き取り。
// 視覚障害の子がボタンを探さなくてもいいように、声で開始・停止できるようにする。
//   「バディ」など → 開始    「おしまい」など → 停止
// Web Speech API(SpeechRecognition)を連続モードで回し、無音で切れても自動再開する。
// 会話(マイクを使う)中は pause() で止め、終わったら resume() でまた聞く。
// 注: iOS Safari は未対応。対応環境(Android Chrome 等)でのみ有効。
export function useWakeWord({ onPhrase, lang = 'ja-JP' }) {
  const Rec =
    typeof window !== 'undefined' &&
    (window.SpeechRecognition || window.webkitSpeechRecognition)
  const supported = !!Rec

  const recRef = useRef(null)
  const wantRef = useRef(false) // 動かしていたいか(pause中は false → 自動再開しない)
  const onPhraseRef = useRef(onPhrase)
  const [listening, setListening] = useState(false)

  useEffect(() => {
    onPhraseRef.current = onPhrase
  }, [onPhrase])

  const ensure = useCallback(() => {
    if (!supported) return null
    if (recRef.current) return recRef.current
    const r = new Rec()
    r.lang = lang
    r.continuous = true
    r.interimResults = true // 途中結果でも早く反応する(「バディ」を待たせない)
    r.onresult = (e) => {
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i]
        onPhraseRef.current?.(res[0].transcript || '', res.isFinal)
      }
    }
    r.onend = () => {
      setListening(false)
      // ブラウザは数十秒の無音で勝手に止まる。望むなら静かに再開。
      if (wantRef.current) {
        try {
          r.start()
          setListening(true)
        } catch {
          /* すでに開始済みなどは無視 */
        }
      }
    }
    r.onerror = () => {
      // no-speech / aborted などは onend の自動再開に任せる
    }
    recRef.current = r
    return r
  }, [Rec, lang, supported])

  // 聞き始める(ユーザー操作の中で最初に呼ぶとマイク許可がスムーズ)
  const resume = useCallback(() => {
    const r = ensure()
    if (!r) return
    wantRef.current = true
    try {
      r.start()
      setListening(true)
    } catch {
      /* 既に動いている場合は無視 */
    }
  }, [ensure])

  // いったん止める(会話でマイクを使う間など)。自動再開しない。
  const pause = useCallback(() => {
    wantRef.current = false
    try {
      recRef.current?.stop()
    } catch {
      /* noop */
    }
    setListening(false)
  }, [])

  useEffect(
    () => () => {
      wantRef.current = false
      try {
        recRef.current?.abort()
      } catch {
        /* noop */
      }
    },
    []
  )

  return { supported, listening, resume, pause }
}
