import { todayISO } from './ui.jsx'
/* Detail kehadiran satu karyawan: tanggal mendatar (kolom), baris = shift, masuk, pulang, telat, dst. */
const pad = (n) => String(n).padStart(2, '0')
const fmtD = (s) => (s ? s.split('-').reverse().join('/') : '')
const hm = (v) => (v ? v.slice(11, 16) : '')
const WEEKDAYS = ['Min', 'Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab']

export const CODE_OF = {
  hadir: 'H', terlambat: 'T', pulang_cepat: 'P', terlambat_pulang_cepat: 'TP', tidak_lengkap: 'TL', berlangsung: 'B',
  alpa: 'A', S: 'S', I: 'I', C: 'C', libur: '-', libur_masuk: 'LM', tanpa_jadwal: '', tanpa_jadwal_masuk: 'M', belum: '',
}
export const CELL_CLASS = {
  H: 'c-ok', T: 'c-warn', P: 'c-warn', TP: 'c-warn2', TL: 'c-note', A: 'c-bad', S: 'c-sia', I: 'c-sia', C: 'c-sia',
  '-': 'c-off', LM: 'c-extra', M: 'c-extra', B: 'c-ok',
}

function TimeVal({ value, date }) {
  if (!value) return <span className="muted">–</span>
  const other = value.slice(0, 10) !== date
  return <>{hm(value)}{other && <sup className="muted" title={`tanggal ${fmtD(value.slice(0, 10))}`}>+1</sup>}</>
}

const ROWS = [
  ['Rencana', (d) => (d.plan_slot === 'shift' ? <span className="shift-dot" style={{ '--c': d.plan_color || 'var(--teal)' }}>{d.plan_code}</span> : d.plan_code ? <span className="muted">{d.plan_code}</span> : '')],
  ['Aktual', (d) => (d.shift_code ? <span className={`shift-dot ${d.deviation ? 'is-dev' : ''}`} style={{ '--c': d.shift_color || 'var(--teal)' }} title={`${d.actual_source_label}${d.deviation_label ? ' · ' + d.deviation_label : ''}${d.correction_note ? ' · ' + d.correction_note : ''}`}>{d.shift_code}{d.actual_source === 'koreksi' ? '*' : ''}</span> : d.actual_code ? <span className="muted">{d.actual_code}{d.actual_source === 'koreksi' ? '*' : ''}</span> : '')],
  ['Jam shift', (d) => (d.shift_code ? <span className="muted">{d.shift_start}<br />{d.shift_end}</span> : '')],
  ['Masuk', (d) => <TimeVal value={d.time_in} date={d.date} />],
  ['Pulang', (d) => <TimeVal value={d.time_out} date={d.date} />],
  ['Telat', (d) => (d.late_minutes ? <span className="text-warn strong">{d.late_minutes}m</span> : '')],
  ['Pulang cepat', (d) => (d.early_minutes ? <span className="text-warn">{d.early_minutes}m</span> : '')],
  ['Jam kerja', (d) => (d.work_minutes ? `${Math.floor(d.work_minutes / 60)}:${pad(d.work_minutes % 60)}` : '')],
  ['Status', (d) => { const code = CODE_OF[d.status] || ''; return code ? <span className={`mx ${CELL_CLASS[code] || ''}`} title={d.status_label}>{code}</span> : '' }],
]
const SCAN_ROW = ['Scan', (d) => (d.scans?.length ? <span className="muted small">{d.scans.map(hm).map((t, i) => <div key={i}>{t}</div>)}</span> : '')]

export default function PersonDays({ days, showScans = false }) {
  const rows = showScans ? [...ROWS, SCAN_ROW] : ROWS
  return (
    <div className="table-wrap matrix-wrap"><table className="matrix person-days">
      <thead><tr>
        <th className="sticky-col">Tanggal</th>
        {days.map((d) => {
          const wd = new Date(`${d.date}T00:00:00`).getDay()
          return (
            <th key={d.date} className={`mx-day ${wd % 6 === 0 ? 'is-weekend' : ''} ${d.holiday ? 'is-holiday' : ''} ${d.date === todayISO() ? 'is-today' : ''}`} title={d.holiday || fmtD(d.date)}>
              <span>{Number(d.date.slice(8))}</span><small>{WEEKDAYS[wd]}</small>
            </th>
          )
        })}
      </tr></thead>
      <tbody>{rows.map(([label, render]) => (
        <tr key={label}>
          <th className="sticky-col row-label">{label}</th>
          {days.map((d) => <td key={d.date} className="mx-cell mono" title={d.absence_note || d.status_label}>{render(d)}</td>)}
        </tr>
      ))}</tbody>
    </table></div>
  )
}
