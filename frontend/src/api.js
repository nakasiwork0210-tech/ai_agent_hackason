// バックエンド(FastAPI)との通信。dev時はvite proxy、build時は同一オリジン。
export const CHILD_ID = 'demo-child'

export async function getHealth() {
  const r = await fetch('/health')
  if (!r.ok) throw new Error('health failed')
  return r.json()
}

// カメラ画像(image_b64) or シーンテキスト(sceneHint) + 向き(orientation)を送る。
export async function sendFrame({ sceneHint = null, imageB64 = null, orientation = null }) {
  const body = { child_id: CHILD_ID }
  if (sceneHint) body.scene_hint = sceneHint
  if (imageB64) body.image_b64 = imageB64
  if (orientation != null) body.orientation = orientation
  const r = await fetch('/frame', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) throw new Error('frame failed')
  return r.json()
}

export async function getDashboard() {
  const r = await fetch(`/api/dashboard/${CHILD_ID}`)
  if (!r.ok) throw new Error('dashboard failed')
  return r.json()
}

// 発見したものごとの会話スレッド(保護者ダッシュボード用)
export async function getDiscoveries() {
  const r = await fetch(`/api/discoveries/${CHILD_ID}`)
  if (!r.ok) throw new Error('discoveries failed')
  return r.json()
}
