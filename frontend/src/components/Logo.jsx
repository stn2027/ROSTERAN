/* Tanda ROSTERAN: huruf R dari sel jadwal; sel coral = hari ini. */
const CELLS = [[0, 0], [1, 0], [0, 1], [2, 1], [0, 2], [1, 2], [0, 3]]

export function LogoMark({ size = 28 }) {
  return (
    <svg viewBox="0 0 30 40" height={size} width={size * 0.75} aria-hidden="true" className="logo-mark">
      <g fill="var(--logo-cell, #0FA3B1)">
        {CELLS.map(([x, y]) => <rect key={`${x}${y}`} x={x * 10 + 0.75} y={y * 10 + 0.75} width="8.5" height="8.5" rx="2" />)}
      </g>
      <rect x="20.75" y="30.75" width="8.5" height="8.5" rx="2" fill="#FF6B5B" />
    </svg>
  )
}

export default function Logo({ size = 28 }) {
  return (
    <span className="logo" role="img" aria-label="ROSTERAN">
      <LogoMark size={size} />
      <span className="logo-word" aria-hidden="true" style={{ fontSize: size * 0.68 }}>ROSTERAN</span>
    </span>
  )
}
