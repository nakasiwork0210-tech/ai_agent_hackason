// 画面に出すビルド番号(スマホが古いキャッシュを掴んでいないかの確認用)
export const BUILD = 'b30'

// アクション種別ごとの見た目(4アクション + 沈黙)
export const ACTION_META = {
  TEACH: { label: '教える', icon: '🗣️', color: 'var(--teach)', orb: 'speaking' },
  SILENT: { label: '沈黙', icon: '🤫', color: 'var(--silent)', orb: 'silent' },
  REFRAME: { label: '向き変更', icon: '↩️', color: 'var(--reframe)', orb: 'reframe' },
  ESCALATE: { label: '大人へ', icon: '🙋', color: 'var(--escalate)', orb: 'escalate' },
}
