// 画面に出すビルド番号(スマホが古いキャッシュを掴んでいないかの確認用)
export const BUILD = 'b29'

// アクション種別ごとの見た目(4アクション + 沈黙)
export const ACTION_META = {
  TEACH: { label: '教える', icon: '🗣️', color: 'var(--teach)', orb: 'speaking' },
  SILENT: { label: '沈黙', icon: '🤫', color: 'var(--silent)', orb: 'silent' },
  REFRAME: { label: '向き変更', icon: '↩️', color: 'var(--reframe)', orb: 'reframe' },
  ESCALATE: { label: '大人へ', icon: '🙋', color: 'var(--escalate)', orb: 'escalate' },
}

// シーン入力のプリセット(デモ台本に対応)。カメラの代わり。
export const SCENE_PRESETS = [
  { emoji: '🫙', label: '何もない台', hint: '何もない調理台。壁と床だけ。' },
  { emoji: '🍋', label: 'レモン', hint: '台の上にレモンが置いてある。' },
  { emoji: '🍊', label: 'オレンジ', hint: '台の上にオレンジがある。' },
  { emoji: '🥣', label: 'コップ', hint: '棚にコップが置いてある。' },
  { emoji: '📦', label: '暗くて読めない箱', hint: '箱にラベルの字があるが、暗くて見えにくい。' },
  { emoji: '🐈', label: 'ねこ', hint: '足元でねこがニャーと鳴いている。' },
  { emoji: '🌫️', label: '逆光で不確か', hint: '台の隅にオレンジみたいな何かがあるが、逆光でよくわからない。' },
]

// 「デモ全再生」の台本(90秒)
export const DEMO_SCRIPT = [
  '何もない調理台。壁と床だけ。',
  '台の上にレモンが置いてある。',
  'さっきのレモンにまた気づく。',
  '箱にラベルの字があるが、暗くて見えにくい。',
  '足元でねこがニャーと鳴いている。',
  '台の隅にオレンジみたいな何かがあるが、逆光でよくわからない。',
  'また何もない床。',
]
