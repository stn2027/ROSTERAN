import { todayISO } from './ui.jsx'
/* Detail kehadiran satu karyawan: tanggal mendatar (kolom), baris = shift, masuk, pulang, telat, dst. */
const pad = (n) => String(n).padStart(2, '0')
const fmtD = (s) => (s ? s.split('-').reverse().join('/') : '')
const hm = (v) => (v ? v.slice(11, 16) : '')
const WEEKDAYS = ['Min', 'Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab']

/* Warna mengikuti status, bukan kodenya: kode bisa diganti di Pengaturan. */
export const STATUS_CLASS = {
  hadir: 'c-ok', terlambat: 'c-warn', pulang_cepat: 'c-warn', terlambat_pulang_cepat: 'c-warn2', tidak_lengkap: 'c-note',
  alpa: 'c-bad', S: 'c-sia', I: 'c-sia', C: 'c-sia', libur: 'c-off', libur_masuk: 'c-extra', tanpa_jadwal_masuk: 'c-extra',
  berlangsung: 'c-ok',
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
  ['Status', (d, codes) => { const c = codes[d.status]; return c ? <span className={`mx ${STATUS_CLASS[d.status] || ''}`} title={c.label}>{c.code}</span> : '' }],
]
const SCAN_ROW = ['Scan', (d) => (d.scans?.length ? <span className="muted small">{d.scans.map(hm).map((t, i) => <div key={i}>{t}</div>)}</span> : '')]

export default function PersonDays({ days, codes, showScans = false }) {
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
          {days.map((d) => <td key={d.date} className="mx-cell mono" title={d.absence_note || d.status_label}>{render(d, codes)}</td>)}
        </tr>
      ))}</tbody>
    </table></div>
  )
}
