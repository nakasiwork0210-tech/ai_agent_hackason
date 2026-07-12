// 非言語の音キュー(earcon)。見えない子に「今どうなっているか」を音で即伝える。
// 言葉より速く、探検のリズムを邪魔しない短い音。
let ctx = null
function ac() {
  if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)()
  if (ctx.state === 'suspended') ctx.resume()
  return ctx
}

// ユーザー操作の中で呼び、効果音のAudioContextを解錠する(モバイル対策)。
export function unlockAudio() {
  try {
    ac()
  } catch {
    /* noop */
  }
}

// TTS再生などで共有するAudioContextを返す(同じ文脈で解錠済み)。
export function getAudioContext() {
  return ac()
}

function tone(freq, start, dur, gain = 0.12, type = 'sine') {
  const c = ac()
  const o = c.createOscillator()
  const g = c.createGain()
  o.type = type
  o.frequency.value = freq
  o.connect(g)
  g.connect(c.destination)
  const t = c.currentTime + start
  g.gain.setValueAtTime(0, t)
  g.gain.linearRampToValueAtTime(gain, t + 0.015)
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur)
  o.start(t)
  o.stop(t + dur + 0.02)
}

// 何かを見つけた: 上がる2音(明るい発見の合図)
export function earconFound() {
  try {
    tone(660, 0, 0.12)
    tone(880, 0.1, 0.16)
  } catch {
    /* 音が出せない環境は黙って無視 */
  }
}

// 探索中に何も無い時のやわらかいティック(方向転換を促す前の合図)
export function earconScan() {
  try {
    tone(440, 0, 0.09, 0.06, 'triangle')
  } catch {
    /* noop */
  }
}

// 「手を のばして さわってごらん」の合図。柔らかい2つの低い音(発見音とは別)。
export function earconTouch() {
  try {
    tone(520, 0, 0.16, 0.11, 'sine')
    tone(500, 0.2, 0.18, 0.11, 'sine')
  } catch {
    /* noop */
  }
}

// 触覚(振動)で「手をのばして」を体に伝える。二拍のリズム。
// 注: iOS SafariのWebは未対応(Android/Chromeで有効)。ネイティブ化で全端末対応。
export function hapticTouch() {
  try {
    if (navigator.vibrate) navigator.vibrate([45, 70, 45])
  } catch {
    /* noop */
  }
}
