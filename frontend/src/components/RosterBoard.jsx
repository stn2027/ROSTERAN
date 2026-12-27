/* Papan roster 3D di halaman masuk: 7 kelompok x 7 hari, rotasi 2 siang, 2 malam, 2 libur; jalur coral = hari ini.
   Digambar sebagai SVG dengan proyeksi sejajar, jadi tajam di semua ukuran layar dan tanpa pustaka 3D. */
const CYCLE = ['D', 'D', 'N', 'N', 'off', 'off']
const N = 7
const TODAY = 3
const U = 60 // jarak antarbalok
const S = 48 // sisi balok
const HEAD = 66 // baris tanggal, cukup dalam supaya tidak tertutup balok
const PAD = 16
const SLAB = 20
const HEIGHT = { D: 26, N: 16, off: 4 }

const TURN = (-20 * Math.PI) / 180
const cos = Math.cos(TURN)
const sin = Math.sin(TURN)
const TILT = 0.8
const RISE = 0.6

const project = ([x, y], z = 0) => [x * cos - y * sin, (x * sin + y * cos) * TILT - z * RISE]
const flat = `${cos} ${sin * TILT} ${-sin} ${cos * TILT}`
const path = (pts) => `M${pts.map(([x, y]) => `${x.toFixed(2)} ${y.toFixed(2)}`).join('L')}Z`

function roundRect(x, y, w, h, r) {
  const corners = [[x + w - r, y + r, -90], [x + w - r, y + h - r, 0], [x + r, y + h - r, 90], [x + r, y + r, 180]]
  return corners.flatMap(([cx, cy, from]) => Array.from({ length: 9 }, (_, i) => {
    const a = ((from + i * 11.25) * Math.PI) / 180
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)]
  }))
}

function hull(points) {
  const p = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1])
  const half = (list) => {
    const out = []
    for (const q of list) {
      while (out.length > 1) {
        const [a, b] = out.slice(-2)
        if ((b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0]) > 0) break
        out.pop()
      }
      out.push(q)
    }
    return out.slice(0, -1)
  }
  return [...half(p), ...half(p.reverse())]
}

/* Balok = selubung alas + atap, lalu permukaan atas. Sudut depan memisahkan sisi gelap (kiri) dan sisi depan. */
function solid(shape, z0, z1, corner) {
  const top = shape.map((p) => project(p, z1))
  const body = hull([...shape.map((p) => project(p, z0)), ...top])
  const xs = body.map(([x]) => x)
  const min = Math.min(...xs)
  const max = Math.max(...xs)
  return { top: path(top), body: path(body), min, max, edge: (project(corner)[0] - min) / (max - min) }
}

const tileShape = roundRect(0, 0, S, S, 9)
const TILES = Object.fromEntries(Object.entries(HEIGHT).map(([k, h]) => [k, {
  ...solid(tileShape, 0, h, [4, S - 4]),
  shadow: path(hull([...tileShape, ...tileShape.map(([x, y]) => [x - h * 0.5, y + h * 0.32])].map((p) => project(p)))),
}]))

const W = N * U + PAD * 2 - (U - S)
const H = W + HEAD - PAD
const slab = solid(roundRect(0, 0, W, H, 22), -SLAB, 0, [8, H - 8])
const lane = path(roundRect(PAD + TODAY * U - 6, 9, S + 12, H - 18, 13).map((p) => project(p)))

const cells = Array.from({ length: N * N }, (_, i) => {
  const c = i % N
  const r = Math.floor(i / N)
  const at = [PAD + c * U, HEAD + r * U]
  return { c, r, code: CYCLE[(c + r * 2 + Math.floor(r / 3)) % 6], at: project(at), depth: at[0] * sin + at[1] * cos }
}).sort((a, b) => a.depth - b.depth)

const outline = [[0, 0], [W, 0], [W, H], [0, H]].map((p) => project(p))
const left = Math.min(...outline.map(([x]) => x)) - 24
const right = Math.max(...outline.map(([x]) => x)) + 24
const topY = Math.min(...outline.map(([, y]) => y)) - 24
const bottom = Math.max(...outline.map(([, y]) => y)) + SLAB * RISE + 44

function Shade({ id, box, kind }) {
  return (
    <linearGradient id={id} gradientUnits="userSpaceOnUse" x1={box.min} x2={box.max} y1="0" y2="0">
      <stop offset={Math.max(0, box.edge - 0.07)} className={`board-side is-${kind}`} />
      <stop offset={box.edge + 0.07} className={`board-front is-${kind}`} />
    </linearGradient>
  )
}

export default function RosterBoard() {
  const now = new Date()
  const day = (c) => new Date(now.getFullYear(), now.getMonth(), now.getDate() + c - TODAY).getDate()
  return (
    <svg className="board" viewBox={`${left} ${topY} ${right - left} ${bottom - topY}`} aria-hidden="true">
      <defs>
        <filter id="board-blur" x="-20%" y="-20%" width="140%" height="150%"><feGaussianBlur stdDeviation="16" /></filter>
        <Shade id="board-slab" box={slab} kind="slab" />
        {Object.entries(TILES).map(([k, t]) => <Shade key={k} id={`board-${k}`} box={t} kind={k} />)}
      </defs>
      <path d={slab.body} transform="translate(-6 26)" className="board-ground" filter="url(#board-blur)" />
      <path d={slab.body} fill="url(#board-slab)" />
      <path d={slab.top} className="board-top is-slab" />
      <path d={lane} className="board-lane" />
      {Array.from({ length: N }, (_, c) => {
        const [x, y] = project([PAD + c * U + S / 2, 34])
        return <text key={c} transform={`matrix(${flat} ${x} ${y})`} className={c === TODAY ? 'board-day is-now' : 'board-day'}>{day(c)}</text>
      })}
      {cells.map(({ c, r, code, at }) => <path key={`${c}-${r}`} d={TILES[code].shadow} transform={`translate(${at})`} className="board-shadow" />)}
      {cells.map(({ c, r, code, at }) => {
        const [x, y] = project([S / 2, S / 2 + 6], HEIGHT[code])
        return (
          <g key={`${c}-${r}`} transform={`translate(${at})`}>
            <path d={TILES[code].body} fill={`url(#board-${code})`} />
            <path d={TILES[code].top} className={`board-top is-${code}`} />
            {code !== 'off' && <text transform={`matrix(${flat} ${x} ${y})`} className={`board-code is-${code}`}>{code}</text>}
          </g>
        )
      })}
    </svg>
  )
}
