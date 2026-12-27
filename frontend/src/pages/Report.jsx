import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, download, qs } from '../api.js'
import Icon from '../components/icons.jsx'
import { Empty, Loading, Pager, SearchInput, fmtNum, todayISO, useLoad } from '../components/ui.jsx'
import PersonDays, { STATUS_CLASS } from '../components/PersonDays.jsx'

const pad = (n) => String(n).padStart(2, '0')
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']
const MONTHS_LONG = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']
const fmtD = (s) => (s ? s.split('-').reverse().join('/') : '')
const pct = (v) => (v === null || v === undefined ? '–' : `${String(v).replace('.', ',')}%`)
const mins = (m) => (m ? `${Math.floor(m / 60)}j ${pad(m % 60)}m` : '–')

function monthRange(ym) {
  const [y, m] = ym.split('-').map(Number)
  const last = new Date(y, m, 0).getDate()
  const to = `${ym}-${pad(last)}`
  const today = todayISO()
  return { date_from: `${ym}-01`, date_to: to > today && `${ym}-01` <= today ? today : to }
}

function bucketLabel(key, gran) {
  if (gran === 'bulan') { const [y, m] = key.split('-'); return `${MONTHS[Number(m) - 1]} ${y.slice(2)}` }
  const [, m, d] = key.split('-')
  return `${Number(d)} ${MONTHS[Number(m) - 1]}`
}


function niceTop(v) {
  const raw = Math.max(v * 1.1, 4) / 4
  const p = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((k) => k * p).find((s) => s >= raw)
  return step * 4
}

/* ---------- line chart (one series, crosshair + tooltip) ---------- */
function LineChart({ title, data, valueKey, color, gran, detail, max = 100, unit = "%" }) {
  const fmt = (v) => (unit === "%" ? pct(v) : v === null || v === undefined ? "–" : String(v).replace(".", ","))
  return <LineChartInner {...{ title, data, valueKey, color, gran, detail, max, unit, fmt }} />
}

function LineChartInner({ title, data, valueKey, color, gran, detail, max, unit, fmt }) {
  const wrap = useRef(null)
  const [w, setW] = useState(600)
  const [hover, setHover] = useState(null)
  useEffect(() => {
    if (!wrap.current) return undefined
    const ro = new ResizeObserver(([e]) => setW(Math.max(260, e.contentRect.width)))
    ro.observe(wrap.current)
    return () => ro.disconnect()
  }, [])
  const h = 200
  const m = { t: 12, r: 12, b: 26, l: 38 }
  const pts = data.map((d, i) => ({ d, v: d[valueKey] }))
  const vals = pts.map((p) => p.v).filter((v) => v !== null && v !== undefined)
  const top = max ?? niceTop(Math.max(0, ...vals))
  const iw = w - m.l - m.r
  const ih = h - m.t - m.b
  const x = (i) => m.l + (pts.length <= 1 ? iw / 2 : (i * iw) / (pts.length - 1))
  const y = (v) => m.t + ih - (v / top) * ih
  const ticks = [0, top / 4, top / 2, (3 * top) / 4, top]
  let path = ''
  pts.forEach((p, i) => {
    if (p.v === null || p.v === undefined) return
    const prev = i > 0 && pts[i - 1].v !== null && pts[i - 1].v !== undefined
    path += `${prev ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.v).toFixed(1)}`
  })
  const step = Math.max(1, Math.ceil(pts.length / Math.max(2, Math.floor(iw / 56))))
  const avg = vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null

  const onMove = (e) => {
    const r = e.currentTarget.getBoundingClientRect()
    const px = ((e.clientX - r.left) / r.width) * w
    const i = pts.length <= 1 ? 0 : Math.round(((px - m.l) / iw) * (pts.length - 1))
    setHover(Math.min(pts.length - 1, Math.max(0, i)))
  }
  const hp = hover !== null ? pts[hover] : null

  return (
    <div className="chart">
      <div className="chart-head">
        <h3>{title}</h3>
        <span className="muted small">rata-rata {avg === null ? "–" : fmt(Math.round(avg * 10) / 10)}</span>
      </div>
      <div className="chart-plot" ref={wrap}>
        {pts.length === 0 ? <Empty>Tidak ada data.</Empty> : (
          <svg width={w} height={h} role="img" aria-label={title} onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
            {ticks.map((t) => (
              <g key={t}>
                <line x1={m.l} x2={w - m.r} y1={y(t)} y2={y(t)} className="chart-grid" />
                <text x={m.l - 6} y={y(t) + 4} textAnchor="end" className="chart-tick">{Number.isInteger(t) ? t : t.toFixed(1)}{unit}</text>
              </g>
            ))}
            {pts.map((p, i) => ((i % step === 0 && pts.length - 1 - i >= step) || i === pts.length - 1) && (
              <text key={p.d.key} x={x(i)} y={h - 8} textAnchor={i === pts.length - 1 && i > 0 ? 'end' : 'middle'} className="chart-tick">{bucketLabel(p.d.key, gran)}</text>
            ))}
            <path d={path} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
            {pts.length <= 40 && pts.map((p, i) => p.v !== null && p.v !== undefined && (
              <circle key={p.d.key} cx={x(i)} cy={y(p.v)} r="3" fill={color} stroke="var(--surface)" strokeWidth="2" />
            ))}
            {hp && (
              <g pointerEvents="none">
                <line x1={x(hover)} x2={x(hover)} y1={m.t} y2={m.t + ih} className="chart-cross" />
                {hp.v !== null && hp.v !== undefined && <circle cx={x(hover)} cy={y(hp.v)} r="5" fill={color} stroke="var(--surface)" strokeWidth="2" />}
              </g>
            )}
            <rect x={m.l} y={m.t} width={iw} height={ih} fill="transparent" />
          </svg>
        )}
        {hp && (
          <div className="chart-tip" style={{ left: Math.min(Math.max(x(hover), 90), w - 90), top: 4 }}>
            <div className="strong">{gran === 'hari' ? fmtD(hp.d.key) : gran === 'minggu' ? `Minggu ${fmtD(hp.d.key)}` : bucketLabel(hp.d.key, gran)}</div>
            <div>{fmt(hp.v)}</div>
            <div className="muted small">{detail(hp.d)}</div>
          </div>
        )}
      </div>
    </div>
  )
}

/* ---------- filters ---------- */
function useMasters() {
  const crews = useLoad(() => api('/masters/crews'), [])
  const sites = useLoad(() => api('/masters/sites'), [])
  const deps = useLoad(() => api('/masters/departments'), [])
  const emps = useLoad(() => api('/reports/employees'), [])
  return { crews: crews.data || [], sites: sites.data || [], departments: deps.data || [], employees: emps.data || [] }
}

function GroupTable({ title, rows }) {
  if (!rows?.length) return null
  return (
    <div className="card">
      <h3 className="card-title">{title}</h3>
      <div className="table-wrap"><table>
        <thead><tr><th>Nama</th><th className="num">Karyawan</th><th className="num">% Hadir</th><th className="num">Telat (x)</th><th className="num">% Telat</th><th className="num">Alpa</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.name}>
            <td>{r.name}</td><td className="num">{r.karyawan}</td><td className="num">{pct(r.pct_hadir)}</td>
            <td className="num">{r.terlambat || ''}</td><td className="num">{pct(r.pct_telat)}</td>
            <td className={`num ${r.alpa ? 'text-danger strong' : ''}`}>{r.alpa || ''}</td>
          </tr>))}</tbody>
      </table></div>
    </div>
  )
}

function Ranking({ title, rows, unit, onPick, minutes }) {
  return (
    <div className="card">
      <h3 className="card-title">{title}</h3>
      {!rows?.length ? <div className="muted small">Tidak ada</div> : (
        <ol className="ranking">{rows.map((r) => (
          <li key={r.id}>
            <button type="button" className="link-btn" onClick={() => onPick(r.id)}>{r.name}</button>
            <span className="mono muted small"> {r.crew_name || ''}</span>
            <span className="ranking-val">{r.count}{unit}{minutes && r.minutes ? <span className="muted small"> · {mins(r.minutes)}</span> : ''}</span>
          </li>))}</ol>
      )}
    </div>
  )
}

function PersonCard({ emp, codes }) {
  return (
    <section className="card">
      <div className="card-head-row">
        <h3 className="card-title">{emp.name} <span className="mono muted small">{emp.pin}{emp.crew_name ? ` · ${emp.crew_name}` : ''}{emp.department_name ? ` · ${emp.department_name}` : ''}</span></h3>
        <span className="muted small">Masuk {emp.masuk} hari · Telat {emp.terlambat || 0}x{emp.late_minutes ? ` (${mins(emp.late_minutes)})` : ''} · Alpa {emp.alpa || 0} · Sakit/Izin/Cuti {emp.sakit}/{emp.izin}/{emp.cuti} · Jam kerja {mins(emp.work_minutes)}</span>
      </div>
      <PersonDays days={emp.days} codes={codes} />
    </section>
  )
}

export default function Report() {
  const now = new Date()
  const [mode, setMode] = useState('bulan')
  const [month, setMonth] = useState(`${now.getFullYear()}-${pad(now.getMonth() + 1)}`)
  const [range, setRange] = useState({ date_from: `${now.getFullYear()}-${pad(now.getMonth() + 1)}-01`, date_to: todayISO() })
  const [gran, setGran] = useState('hari')
  const [f, setF] = useState({ employee_id: '', crew_id: '', site_id: '', department_id: '', q: '' })
  const [qInput, setQInput] = useState('')
  const [page, setPage] = useState(1)
  const masters = useMasters()

  useEffect(() => { const t = setTimeout(() => setF((x) => ({ ...x, q: qInput })), 300); return () => clearTimeout(t) }, [qInput])
  const period = mode === 'bulan' ? monthRange(month) : range
  const params = { ...period, granularity: gran, ...f }
  const key = JSON.stringify(params)
  useEffect(() => setPage(1), [key])
  const res = useLoad(() => api(`/reports/attendance${qs({ ...params, page, page_size: 50 })}`), [key, page])
  const data = res.data
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }))
  const pick = (id) => { setF((x) => ({ ...x, employee_id: String(id) })); window.scrollTo({ top: 0, behavior: 'smooth' }) }
  const emp = useMemo(() => masters.employees.find((e) => String(e.id) === f.employee_id), [masters.employees, f.employee_id])

  const periodLabel = mode === 'bulan'
    ? `${MONTHS_LONG[Number(month.split('-')[1]) - 1]} ${month.split('-')[0]}`
    : `${fmtD(range.date_from)} – ${fmtD(range.date_to)}`
  const t = data?.total

  return (
    <div className="page page-full">
      <div className="page-head">
        <div>
          <h1>Laporan Absensi</h1>
          <p className="muted">{periodLabel}{emp ? ` · ${emp.name}` : ''}</p>
        </div>
        <button type="button" className="btn btn-primary" disabled={!data} onClick={() => download(`/reports/attendance.xlsx${qs(params)}`)}><Icon name="download" size={16} />Export Excel</button>
      </div>

      <section className="card">
        <div className="filters">
          <div className="seg" role="group" aria-label="Jenis periode">
            <button type="button" className={mode === 'bulan' ? 'active' : ''} onClick={() => setMode('bulan')}>Bulan</button>
            <button type="button" className={mode === 'rentang' ? 'active' : ''} onClick={() => setMode('rentang')}>Rentang</button>
          </div>
          {mode === 'bulan' ? (
            <label className="inline-field">Bulan <input type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} /></label>
          ) : (
            <>
              <label className="inline-field">Dari <input type="date" value={range.date_from} max={range.date_to} onChange={(e) => e.target.value && setRange({ ...range, date_from: e.target.value })} /></label>
              <label className="inline-field">Sampai <input type="date" value={range.date_to} min={range.date_from} onChange={(e) => e.target.value && setRange({ ...range, date_to: e.target.value })} /></label>
            </>
          )}
          <label className="inline-field">Tren
            <select value={gran} onChange={(e) => setGran(e.target.value)}>
              <option value="hari">Harian</option><option value="minggu">Mingguan</option><option value="bulan">Bulanan</option>
            </select>
          </label>
        </div>
        <div className="filters">
          <select value={f.employee_id} onChange={set('employee_id')} aria-label="Karyawan" className="select-wide">
            <option value="">Semua karyawan</option>
            {masters.employees.map((e) => <option key={e.id} value={e.id}>{e.name} · {e.pin}</option>)}
          </select>
          <select value={f.crew_id} onChange={set('crew_id')} aria-label="Kelompok"><option value="">Semua kelompok</option>{masters.crews.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
          <select value={f.site_id} onChange={set('site_id')} aria-label="Site"><option value="">Semua site</option>{masters.sites.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
          <select value={f.department_id} onChange={set('department_id')} aria-label="Departemen"><option value="">Semua departemen</option>{masters.departments.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
          <SearchInput placeholder="Cari nama / PIN / NIK" value={qInput} onChange={(e) => setQInput(e.target.value)} />
          {(f.employee_id || f.crew_id || f.site_id || f.department_id || f.q) && (
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setF({ employee_id: '', crew_id: '', site_id: '', department_id: '', q: '' }); setQInput('') }}>Reset filter</button>
          )}
        </div>
      </section>

      {res.error && <div className="alert alert-danger">{res.error.message}</div>}
      {!data ? <Loading label="Menghitung…" /> : (
        <>
          {t.terjadwal === 0 && (
            <div className="alert alert-info">
              Belum ada jadwal di periode ini, jadi hanya data scan yang tampil. <Link to="/jadwal?tab=penugasan">Isi jadwal kerja</Link>
            </div>
          )}
          <div className="stats">
            <div className="stat"><span className="stat-label">Karyawan</span><span className="stat-value">{fmtNum(data.employees)}</span></div>
            <div className="stat"><span className="stat-label">Masuk / hari</span><span className="stat-value">{data.trend.length ? fmtNum(Math.round((t.masuk / data.trend.reduce((a, x) => a + x.hari, 0)) * 10) / 10) : '–'}</span><span className="muted small">rata-rata</span></div>
            {t.terjadwal > 0 ? (
              <>
                <div className="stat"><span className="stat-label">Kehadiran</span><span className="stat-value">{pct(t.pct_hadir)}</span><span className="muted small">{fmtNum(t.hadir)} dari {fmtNum(t.terjadwal - t.sia)} hari</span></div>
                <div className="stat"><span className="stat-label">Terlambat</span><span className="stat-value">{fmtNum(t.terlambat)}<span className="stat-unit">x</span></span><span className="muted small">{pct(t.pct_telat)} dari hadir · {mins(t.late_minutes)}</span></div>
                <div className="stat"><span className="stat-label">Alpa</span><span className={`stat-value ${t.alpa ? 'text-danger' : ''}`}>{fmtNum(t.alpa)}</span><span className="muted small">{pct(t.pct_alpa)}</span></div>
                <div className="stat"><span className="stat-label">Tidak lengkap</span><span className="stat-value">{fmtNum(t.tidak_lengkap)}</span><span className="muted small">hanya 1 scan</span></div>
              </>
            ) : (
              <div className="stat"><span className="stat-label">Hari-orang masuk</span><span className="stat-value">{fmtNum(t.masuk)}</span><span className="muted small">total hari ada scan</span></div>
            )}
            <div className="stat"><span className="stat-label">Sakit · Izin · Cuti</span><span className="stat-value">{fmtNum(t.sia)}</span></div>
          </div>

          <div className="card">
            <LineChart title={gran === 'hari' ? 'Karyawan masuk per hari (ada scan)' : 'Rata-rata karyawan masuk per hari (ada scan)'} data={data.trend}
              valueKey="avg_masuk" color="var(--teal)" gran={gran} max={null} unit=""
              detail={(d) => `${d.masuk} hari-orang dalam ${d.hari} hari`} />
          </div>

          {t.terjadwal > 0 && <div className="grid-2">
            <div className="card">
              <LineChart title="Tingkat kehadiran" data={data.trend} valueKey="pct_hadir" color="var(--teal)" gran={gran}
                detail={(d) => `${d.hadir} hadir · ${d.alpa} alpa · ${d.sia} Sakit/Izin/Cuti`} />
            </div>
            <div className="card">
              <LineChart title="Keterlambatan (% dari yang hadir)" data={data.trend} valueKey="pct_telat" color="var(--amber)" gran={gran} max={null}
                detail={(d) => `${d.terlambat}x terlambat · ${mins(d.late_minutes)}`} />
            </div>
          </div>}

          {!f.employee_id && t.terjadwal > 0 && (
            <div className="grid-2">
              <Ranking title="Paling sering terlambat" rows={data.top_late} unit="x" minutes onPick={pick} />
              <Ranking title="Paling banyak alpa" rows={data.top_alpa} unit=" hari" onPick={pick} />
            </div>
          )}
          {!f.employee_id && t.terjadwal > 0 && (
            <div className="grid-2">
              <GroupTable title="Per departemen" rows={data.by_department} />
              <GroupTable title="Per kelompok" rows={data.by_crew} />
            </div>
          )}

          {f.employee_id && data.items[0]?.days && <PersonCard emp={data.items[0]} codes={data.status_codes} />}
          {f.employee_id && !data.matrix && <p className="muted small">Detail per tanggal ditampilkan untuk rentang sampai 62 hari.</p>}

          <section className="card">
            <div className="card-head-row">
              <h3 className="card-title">{data.matrix ? 'Rekap harian per karyawan' : 'Rekap per karyawan'}</h3>
              {data.matrix && (
                <div className="legend">{Object.entries(data.status_codes).map(([status, { code, label }]) => (
                  <span key={status} className="legend-item"><span className={`mx ${STATUS_CLASS[status] || ''}`}>{code}</span>{label}</span>
                ))}</div>
              )}
            </div>
            {!data.matrix && <p className="muted small">Lebih dari 62 hari: rincian harian ada di Excel, sheet Detail harian.</p>}
            {data.items.length === 0 ? <Empty>Tidak ada karyawan.</Empty> : (
              <>
                <div className="table-wrap matrix-wrap"><table className="matrix">
                  <thead><tr>
                    <th className="sticky-col">Karyawan</th>
                    {data.matrix && data.days.map((d) => (
                      <th key={d.date} className={`mx-day ${['Sab', 'Min'].includes(d.weekday) ? 'is-weekend' : ''} ${d.holiday ? 'is-holiday' : ''} ${d.date === todayISO() ? 'is-today' : ''}`} title={d.holiday || ''}>
                        <span>{Number(d.date.slice(8))}</span><small>{d.weekday}</small>
                      </th>
                    ))}
                    <th className="num">Masuk</th>{t.terjadwal > 0 && <><th className="num">Hadir</th><th className="num">% Hadir</th><th className="num">Telat</th><th className="num">Alpa</th></>}<th className="num">Sakit/Izin/Cuti</th><th className="num">Jam kerja</th>
                  </tr></thead>
                  <tbody>{data.items.map((r) => (
                    <tr key={r.id}>
                      <td className="sticky-col"><button type="button" className="link-btn strong" onClick={() => pick(r.id)}>{r.name}</button><div className="mono muted small">{r.pin}{r.crew_name ? ` · ${r.crew_name}` : ''}</div></td>
                      {data.matrix && r.cells.map(([code, status], i) => (
                        <td key={i} className="mx-cell"><span className={`mx ${STATUS_CLASS[status] || ''}`} title={`${fmtD(data.days[i].date)} · ${data.labels[status] || ''}`}>{code}</span></td>
                      ))}
                      <td className="num">{r.masuk}</td>
                      {t.terjadwal > 0 && <>
                      <td className="num">{r.hadir}</td>
                      <td className="num">{pct(r.pct_hadir)}</td>
                      <td className="num">{r.terlambat || ''}{r.late_minutes ? <span className="muted small"> ({r.late_minutes}m)</span> : ''}</td>
                      <td className={`num ${r.alpa ? 'text-danger strong' : ''}`}>{r.alpa || ''}</td>
                      </>}
                      <td className="num">{r.sakit + r.izin + r.cuti || ''}</td>
                      <td className="num nowrap">{mins(r.work_minutes)}</td>
                    </tr>))}</tbody>
                </table></div>
                <Pager page={page} pageSize={50} total={data.count} onPage={setPage} />
              </>
            )}
          </section>
        </>
      )}
    </div>
  )
}
