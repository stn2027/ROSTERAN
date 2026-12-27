import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, download, qs } from '../api.js'
import Icon from '../components/icons.jsx'
import { Empty, Field, Loading, Modal, Pager, SearchInput, Tabs, todayISO, useLoad, useSort, useSortState, useToast } from '../components/ui.jsx'
import { useAuth } from '../App.jsx'
import { ShiftChip } from './Schedule.jsx'
import PersonDays from '../components/PersonDays.jsx'

const STATUS_KIND = {
  hadir: 'ok', terlambat: 'warn', pulang_cepat: 'warn', terlambat_pulang_cepat: 'warn', tidak_lengkap: 'warn',
  alpa: 'danger', S: 'info', I: 'info', C: 'info', libur: 'neutral', libur_masuk: 'info',
  tanpa_jadwal: 'neutral', tanpa_jadwal_masuk: 'info', berlangsung: 'live', belum: 'neutral',
}
const ORDER = ['hadir', 'terlambat', 'pulang_cepat', 'terlambat_pulang_cepat', 'tidak_lengkap', 'berlangsung', 'alpa', 'S', 'I', 'C', 'libur', 'libur_masuk', 'tanpa_jadwal', 'tanpa_jadwal_masuk', 'belum']

const hm = (v) => (v ? v.slice(11, 16) : '')
const dayOf = (v) => (v ? v.slice(8, 10) + '/' + v.slice(5, 7) : '')
const mins = (m) => (m ? `${Math.floor(m / 60)}j ${String(m % 60).padStart(2, '0')}m` : '–')
const fmtD = (s) => (s ? s.split('-').reverse().join('/') : '')

export function StatusBadge({ status, label }) {
  return <span className={`badge badge-${STATUS_KIND[status] || 'neutral'}`}>{label}</span>
}

function TimeCell({ value, shiftDate }) {
  if (!value) return <span className="muted">–</span>
  const other = value.slice(0, 10) !== shiftDate
  return <span className="mono">{hm(value)}{other && <span className="muted small"> ({dayOf(value)})</span>}</span>
}

function useMasters() {
  const crews = useLoad(() => api('/masters/crews'), [])
  const sites = useLoad(() => api('/masters/sites'), [])
  const deps = useLoad(() => api('/masters/departments'), [])
  return { crews: crews.data || [], sites: sites.data || [], departments: deps.data || [] }
}

function Filters({ filters, setFilters, masters, children }) {
  const [qInput, setQInput] = useState(filters.q || '')
  useEffect(() => { const t = setTimeout(() => setFilters((f) => ({ ...f, q: qInput })), 300); return () => clearTimeout(t) }, [qInput, setFilters])
  const set = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value }))
  return (
    <div className="filters">
      {children}
      <SearchInput placeholder="Cari nama / PIN / NIK" value={qInput} onChange={(e) => setQInput(e.target.value)} />
      <select value={filters.crew_id} onChange={set('crew_id')}><option value="">Semua kelompok</option>{masters.crews.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
      <select value={filters.site_id} onChange={set('site_id')}><option value="">Semua site</option>{masters.sites.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
      <select value={filters.department_id} onChange={set('department_id')}><option value="">Semua departemen</option>{masters.departments.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
    </div>
  )
}

function EmployeeDetail({ emp, dateFrom, dateTo, onClose }) {
  const { data } = useLoad(() => api(`/attendance/employee/${emp.id}${qs({ date_from: dateFrom, date_to: dateTo })}`), [emp.id, dateFrom, dateTo])
  return (
    <Modal title={`${emp.name} · ${fmtD(dateFrom)}–${fmtD(dateTo)}`} onClose={onClose} wide>
      {!data ? <Loading /> : (
        <>
          <div className="stats stats-compact">
            <div className="stat"><span className="stat-label">Hari kerja</span><span className="stat-value">{data.recap.hari_kerja}</span></div>
            <div className="stat"><span className="stat-label">Hadir</span><span className="stat-value">{data.recap.hadir}</span></div>
            <div className="stat"><span className="stat-label">Terlambat</span><span className="stat-value">{data.recap.terlambat}</span></div>
            <div className="stat"><span className="stat-label">Alpa</span><span className={`stat-value ${data.recap.alpa ? 'text-danger' : ''}`}>{data.recap.alpa}</span></div>
            <div className="stat"><span className="stat-label">Sakit / Izin / Cuti</span><span className="stat-value">{data.recap.sakit}/{data.recap.izin}/{data.recap.cuti}</span></div>
            <div className="stat"><span className="stat-label">Jam kerja</span><span className="stat-value">{mins(data.recap.work_minutes)}</span></div>
          </div>
          <PersonDays days={data.days} codes={data.status_codes} showScans />
        </>
      )}
    </Modal>
  )
}

const BEDA = ['tukar', 'masuk_off', 'tidak_masuk', 'lain']

function ActualCell({ r, isAdmin, onEdit }) {
  const tag = r.actual_source === 'otomatis' ? <span className="src-tag" title="Terdeteksi dari jam scan">dari scan</span>
    : r.actual_source === 'koreksi' ? <span className="src-tag is-fix" title={r.correction_note || 'Koreksi admin'}>koreksi</span> : null
  const chip = <><ShiftChip code={r.actual_code || ''} color={r.shift_color} />{r.shift_code && <span className="mono muted small"> {r.shift_start}–{r.shift_end}</span>} {tag}</>
  if (!isAdmin) return chip
  return <button type="button" className="link-btn actual-btn" onClick={() => onEdit(r)} title="Ubah jadwal aktual">{chip}<Icon name="pencil" size={14} className="actual-edit" /></button>
}

function ActualModal({ row, shifts, onClose, onSaved }) {
  const toast = useToast()
  const [code, setCode] = useState(row.actual_source === 'koreksi' ? (row.actual_code || '') : '')
  const [notes, setNotes] = useState(row.correction_note || '')
  const [busy, setBusy] = useState(false)
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await api('/attendance/actual', { method: 'PUT', body: { employee_id: row.id, date: row.date, code, notes } })
      toast(code ? 'Jadwal aktual disimpan' : 'Kembali ke deteksi otomatis')
      onSaved()
    } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }
  return (
    <Modal title={`Jadwal aktual · ${row.name} · ${fmtD(row.date)}`} onClose={onClose}
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button><button type="submit" form="actual-form" className="btn btn-primary" disabled={busy}>{busy ? 'Menyimpan…' : 'Simpan'}</button></>}>
      <form id="actual-form" className="form-stack" onSubmit={save}>
        <dl className="facts">
          <div><dt>Rencana</dt><dd>{row.plan_code || 'Tanpa rencana'}</dd></div>
          <div><dt>Aktual sekarang</dt><dd>{row.actual_code || '–'}</dd></div>
          <div><dt>Sumber</dt><dd>{row.actual_source_label}</dd></div>
        </dl>
        <Field label="Aktual">
          <select value={code} onChange={(e) => setCode(e.target.value)}>
            <option value="">Ikuti otomatis (rencana / deteksi dari scan)</option>
            <optgroup label="Masuk shift">{shifts.filter((x) => x.is_active).map((x) => <option key={x.id} value={x.code}>{x.code} · {x.start_time}–{x.end_time}</option>)}</optgroup>
            <optgroup label="Tidak masuk"><option value="OFF">OFF · Libur</option><option value="C">C · Cuti roster</option><option value="CT">CT · Cuti tahunan</option></optgroup>
          </select>
        </Field>
        <Field label="Keterangan" hint="Misalnya: tukar shift dengan Budi, dipanggil masuk saat OFF.">
          <input value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={500} />
        </Field>
      </form>
    </Modal>
  )
}

const STATUS_ORDER = ['alpa', 'terlambat_pulang_cepat', 'terlambat', 'pulang_cepat', 'tidak_lengkap', 'berlangsung', 'belum', 'tanpa_jadwal_masuk', 'libur_masuk', 'hadir', 'S', 'I', 'C', 'libur', 'tanpa_jadwal']
const DAILY_SORT = {
  name: (r) => r.name, crew: (r) => r.crew_name, plan: (r) => r.plan_code, actual: (r) => r.actual_code,
  in: (r) => r.time_in, out: (r) => r.time_out, late: (r) => r.late_minutes || null, early: (r) => r.early_minutes || null,
  work: (r) => r.work_minutes || null, status: (r) => { const i = STATUS_ORDER.indexOf(r.status); return i < 0 ? 99 : i },
}

/* Kategori yang sama dengan strip status di Dashboard (backend: dashboard.overview) */
const CATS = { hadir: 'Hadir', terlambat: 'Terlambat', belum_datang: 'Belum datang', alpa: 'Alpa', sia: 'Sakit · Izin · Cuti', libur: 'Libur / cuti roster', belum_waktu: 'Shift belum mulai', tanpa_jadwal: 'Belum ada jadwal' }
function catOf(i) {
  if (['S', 'I', 'C'].includes(i.status)) return 'sia'
  if (i.status === 'belum') return 'belum_waktu'
  if (i.status === 'berlangsung' && !i.scan_count) return 'belum_datang'
  if (['alpa', 'libur', 'tanpa_jadwal'].includes(i.status)) return i.status
  return i.deviation !== 'tanpa_rencana' && i.late_minutes ? 'terlambat' : 'hadir'
}

function Daily({ masters, cat, q }) {
  const [day, setDay] = useState(todayISO())
  const [filters, setFilters] = useState({ q, crew_id: '', site_id: '', department_id: '' })
  const [status, setStatus] = useState(cat ? `cat:${cat}` : '')
  const [detail, setDetail] = useState(null)
  const [edit, setEdit] = useState(null)
  const { isAdmin } = useAuth()
  const shifts = useLoad(() => api('/roster/shifts'), [])
  const res = useLoad(() => api(`/attendance/daily${qs({ day, ...filters })}`), [day, filters])
  const all = res.data?.items || []
  const nBeda = all.filter((i) => BEDA.includes(i.deviation)).length
  const nTanpa = all.filter((i) => i.deviation === 'tanpa_rencana').length
  const items = useMemo(() => all.filter((i) => !status || (status.startsWith('cat:') ? catOf(i) === status.slice(4) : status === 'dev:beda' ? BEDA.includes(i.deviation) : status === 'dev:tanpa' ? i.deviation === 'tanpa_rencana' : i.status === status)), [all, status])
  const { sorted, th } = useSort(items, DAILY_SORT)
  const counts = res.data?.counts || {}
  const chip = (k, label, n, kind) => (
    <button key={k} type="button" className="chip" aria-pressed={status === k} onClick={() => setStatus(k)}>
      {kind && <i className={`dot dot-${kind}`} />}{label}<b>{n}</b>
    </button>
  )

  return (
    <section className="card">
      <Filters filters={filters} setFilters={setFilters} masters={masters}>
        <label className="inline-field">Tanggal <input type="date" value={day} onChange={(e) => e.target.value && setDay(e.target.value)} /></label>
      </Filters>
      <div className="chips-row">
        <div className="chips" role="group" aria-label="Saring status">
          {chip('', 'Semua', res.data?.items.length ?? 0)}
          {cat && chip(`cat:${cat}`, `Dashboard: ${CATS[cat]}`, all.filter((i) => catOf(i) === cat).length)}
          {ORDER.filter((k) => counts[k]).map((k) => chip(k, res.data.labels[k], counts[k], STATUS_KIND[k]))}
          {nBeda > 0 && chip('dev:beda', 'Beda rencana', nBeda)}
          {nTanpa > 0 && chip('dev:tanpa', 'Tanpa rencana', nTanpa)}
        </div>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => download(`/attendance/daily.xlsx${qs({ day, ...filters })}`)}><Icon name="download" size={16} />Export Excel</button>
      </div>
      {res.error && <div className="alert alert-danger">{res.error.message}</div>}
      {!res.data ? <Loading label="Menghitung…" /> : items.length === 0 ? <Empty>Tidak ada data.</Empty> : (
        <div className="table-wrap"><table>
          <thead><tr>{th('Karyawan', 'name')}{th('Kelompok', 'crew')}{th('Rencana', 'plan')}{th('Aktual', 'actual')}{th('Masuk', 'in')}{th('Pulang', 'out')}{th('Telat', 'late', 'num')}{th('Pulang cepat', 'early', 'num')}{th('Kerja', 'work', 'num')}{th('Status', 'status')}</tr></thead>
          <tbody>{sorted.map((r) => (
            <tr key={r.id}>
              <td className="nowrap"><button type="button" className="link-btn strong" onClick={() => setDetail(r)}>{r.name}</button> <span className="mono muted">{r.pin}</span></td>
              <td className="nowrap">{r.crew_name || '–'}</td>
              <td className="nowrap"><ShiftChip code={r.plan_code || ''} color={r.plan_color} /></td>
              <td className="nowrap"><ActualCell r={r} isAdmin={isAdmin} onEdit={setEdit} /></td>
              <td><TimeCell value={r.time_in} shiftDate={r.date} /></td>
              <td><TimeCell value={r.time_out} shiftDate={r.date} /></td>
              <td className="num">{r.late_minutes ? `${r.late_minutes}m` : ''}</td>
              <td className="num">{r.early_minutes ? `${r.early_minutes}m` : ''}</td>
              <td className="num">{r.work_minutes ? mins(r.work_minutes) : ''}</td>
              <td><StatusBadge status={r.status} label={r.status_label} />{BEDA.includes(r.deviation) && <div className="dev-note">{r.deviation_label}</div>}</td>
            </tr>))}</tbody>
        </table></div>
      )}
      {detail && <EmployeeDetail emp={detail} dateFrom={addDays(day, -6)} dateTo={day} onClose={() => setDetail(null)} />}
      {edit && <ActualModal row={edit} shifts={shifts.data || []} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); res.reload() }} />}
    </section>
  )
}

function Recap({ masters }) {
  const d = new Date()
  const [range, setRange] = useState({ date_from: `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`, date_to: todayISO() })
  const [filters, setFilters] = useState({ q: '', crew_id: '', site_id: '', department_id: '' })
  const [page, setPage] = useState(1)
  const [detail, setDetail] = useState(null)
  const { sort, th } = useSortState()
  useEffect(() => setPage(1), [filters, range, sort])
  const sortQ = sort ? { sort: sort.key, dir: sort.dir === 1 ? 'asc' : 'desc' } : {}
  const res = useLoad(() => api(`/attendance/recap${qs({ ...range, ...filters, ...sortQ, page, page_size: 50 })}`), [range, filters, page, sort])

  return (
    <section className="card">
      <Filters filters={filters} setFilters={setFilters} masters={masters}>
        <label className="inline-field">Dari <input type="date" value={range.date_from} max={range.date_to} onChange={(e) => e.target.value && setRange({ ...range, date_from: e.target.value })} /></label>
        <label className="inline-field">Sampai <input type="date" value={range.date_to} min={range.date_from} onChange={(e) => e.target.value && setRange({ ...range, date_to: e.target.value })} /></label>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => download(`/attendance/recap.xlsx${qs({ ...range, ...filters })}`)}><Icon name="download" size={16} />Export Excel</button>
      </Filters>
      {res.error && <div className="alert alert-danger">{res.error.message}</div>}
      {!res.data ? <Loading label="Menghitung…" /> : res.data.items.length === 0 ? <Empty>Tidak ada data.</Empty> : (
        <>
          <div className="table-wrap"><table>
            <thead><tr>
              {th('Karyawan', 'name')}{th('Kelompok', 'crew_name')}{th('Hari kerja', 'hari_kerja', 'num')}{th('Hadir', 'hadir', 'num')}{th('Telat', 'late_minutes', 'num')}
              {th('Pulang cepat', 'pulang_cepat', 'num')}{th('Tdk lengkap', 'tidak_lengkap', 'num')}{th('Alpa', 'alpa', 'num')}{th('Sakit', 'sakit', 'num')}{th('Izin', 'izin', 'num')}{th('Cuti', 'cuti', 'num')}
              {th('Masuk libur', 'libur_masuk', 'num')}{th('Tukar shift', 'tukar_shift', 'num')}{th('Jam kerja', 'work_minutes', 'num')}
            </tr></thead>
            <tbody>{res.data.items.map((r) => (
              <tr key={r.id}>
                <td className="nowrap"><button type="button" className="link-btn strong" onClick={() => setDetail(r)}>{r.name}</button> <span className="mono muted">{r.pin}</span></td>
                <td className="nowrap">{r.crew_name || '–'}</td>
                <td className="num">{r.hari_kerja}</td>
                <td className="num">{r.hadir}</td>
                <td className="num" title={r.late_minutes ? `${r.late_minutes} menit` : ''}>{r.terlambat || ''}{r.late_minutes ? <span className="muted small"> ({r.late_minutes}m)</span> : ''}</td>
                <td className="num">{r.pulang_cepat || ''}</td>
                <td className="num">{r.tidak_lengkap || ''}</td>
                <td className={`num ${r.alpa ? 'text-danger strong' : ''}`}>{r.alpa || ''}</td>
                <td className="num">{r.sakit || ''}</td>
                <td className="num">{r.izin || ''}</td>
                <td className="num">{r.cuti || ''}</td>
                <td className="num">{r.libur_masuk || ''}</td>
                <td className="num">{r.tukar_shift || ''}</td>
                <td className="num">{mins(r.work_minutes)}</td>
              </tr>))}</tbody>
          </table></div>
          <Pager page={page} pageSize={50} total={res.data.total} onPage={setPage} />
        </>
      )}
      {detail && <EmployeeDetail emp={detail} dateFrom={range.date_from} dateTo={range.date_to} onClose={() => setDetail(null)} />}
    </section>
  )
}

function addDays(isoDate, n) {
  const x = new Date(`${isoDate}T00:00:00`)
  x.setDate(x.getDate() + n)
  return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}-${String(x.getDate()).padStart(2, '0')}`
}

export default function Attendance() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') || 'harian'
  const masters = useMasters()
  const cat = params.get('kategori') in CATS ? params.get('kategori') : ''
  const q = params.get('q') || ''
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Kehadiran</h1>
          <p className="muted">Rencana jadwal dibanding scan</p>
        </div>
      </div>
      <Tabs items={[['harian', 'Harian'], ['rekap', 'Rekap periode']]} value={tab} onChange={(k) => setParams({ tab: k })} />
      {tab === 'harian' ? <Daily key={`${cat}|${q}`} masters={masters} cat={cat} q={q} /> : <Recap masters={masters} />}
    </div>
  )
}
