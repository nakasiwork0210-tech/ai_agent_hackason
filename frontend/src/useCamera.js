import { useCallback, useEffect, useRef, useState } from 'react'

// スマホのカメラでフレームを取得し、端末側ゲートで"変化した時だけ"送る。
// - 背面カメラ(environment)を優先、低解像度JPEGに縮小(コスト / プライバシー)
// - 動き検知ゲート: 直前フレームとの差分が小さければ送らず黙って破棄
// - IMU(向き)を orientation として付与
export function useCamera({ onFrame, intervalMs = 2500, motionThreshold = 7 }) {
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const prevGrayRef = useRef(null)
  const orientationRef = useRef(null)
  const onFrameRef = useRef(onFrame)
  const busyRef = useRef(false)

  const pausedRef = useRef(false)
  const [active, setActive] = useState(false)
  const [error, setError] = useState(null)
  const [status, setStatus] = useState('idle') // idle | watching | sending | still | paused

  // 一つ見つけたら学びが終わるまで送信を止める(一度にひとつ)。
  const pause = useCallback(() => {
    pausedRef.current = true
    setStatus('paused')
  }, [])
  const resume = useCallback(() => {
    pausedRef.current = false
    prevGrayRef.current = null // 再開後の最初のフレームは必ず評価する
    setStatus('watching')
  }, [])

  useEffect(() => {
    onFrameRef.current = onFrame
  }, [onFrame])

  // IMU(向き)。iOS13+ は要許可(startで取得)。
  useEffect(() => {
    const h = (e) => {
      if (e.alpha != null) orientationRef.current = Math.round(e.alpha)
    }
    window.addEventListener('deviceorientation', h)
    return () => window.removeEventListener('deviceorientation', h)
  }, [])

  const start = useCallback(async () => {
    setError(null)
    try {
      // iOSの向き許可(ユーザー操作起点で)。orientationとして付与するため。
      const DOE = window.DeviceOrientationEvent
      if (DOE && typeof DOE.requestPermission === 'function') {
        try {
          await DOE.requestPermission()
        } catch {
          /* 拒否されても映像は続行 */
        }
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: 'environment' },
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      })
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play()
      }
      prevGrayRef.current = null
      setActive(true)
      setStatus('watching')
    } catch (e) {
      setError(cameraErrorMessage(e))
      setActive(false)
    }
  }, [])

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
    if (videoRef.current) videoRef.current.srcObject = null
    prevGrayRef.current = null
    pausedRef.current = false
    setActive(false)
    setStatus('idle')
  }, [])

  // クリーンアップ
  useEffect(() => () => stop(), [stop])

  // 取得ループ
  useEffect(() => {
    if (!active) return
    const gray = document.createElement('canvas')
    gray.width = 32
    gray.height = 24
    const gctx = gray.getContext('2d', { willReadFrequently: true })
    const full = document.createElement('canvas')

    const tick = async () => {
      const v = videoRef.current
      if (!v || v.videoWidth === 0 || busyRef.current || pausedRef.current) return

      // --- 動き検知ゲート(32x24グレースケール差分) ---
      gctx.drawImage(v, 0, 0, 32, 24)
      const cur = gctx.getImageData(0, 0, 32, 24).data
      const prev = prevGrayRef.current
      let diff = 0
      if (prev) {
        let acc = 0
        for (let i = 0; i < cur.length; i += 4) {
          const g = (cur[i] + cur[i + 1] + cur[i + 2]) / 3
          const pg = (prev[i] + prev[i + 1] + prev[i + 2]) / 3
          acc += Math.abs(g - pg)
        }
        diff = acc / (cur.length / 4)
      }
      const isFirst = !prev
      prevGrayRef.current = cur

      if (!isFirst && diff < motionThreshold) {
        setStatus('still') // 変化なし → 送らない(大半は黙る)
        return
      }

      // --- 低解像度JPEGに縮小して送信 ---
      const w = 512
      const h = Math.round((v.videoHeight / v.videoWidth) * w) || 384
      full.width = w
      full.height = h
      full.getContext('2d').drawImage(v, 0, 0, w, h)
      const b64 = full.toDataURL('image/jpeg', 0.6).split(',')[1]

      busyRef.current = true
      setStatus('sending')
      try {
        await onFrameRef.current({ imageB64: b64, orientation: orientationRef.current })
      } finally {
        busyRef.current = false
        setStatus('watching')
      }
    }

    const id = setInterval(tick, intervalMs)
    return () => clearInterval(id)
  }, [active, intervalMs, motionThreshold])

  return { videoRef, active, error, status, start, stop, pause, resume }
}

function cameraErrorMessage(e) {
  const name = e?.name || ''
  if (name === 'NotAllowedError')
    return 'カメラが許可されませんでした。ブラウザの設定で許可してください。'
  if (name === 'NotFoundError') return 'カメラが見つかりませんでした。'
  if (location.protocol !== 'https:' && location.hostname !== 'localhost')
    return 'カメラはHTTPS接続でのみ使えます（スマホ実機はデプロイ先URL/トンネル経由で開いてください）。'
  return 'カメラを起動できませんでした: ' + (e?.message || name)
}
