import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, qs } from '../api.js'
import { useAuth } from '../App.jsx'
import { inkOn } from '../color.js'
import EmployeePicker from '../components/EmployeePicker.jsx'
import RosterSheet from '../components/RosterSheet.jsx'
import Icon from '../components/icons.jsx'
import { Badge, Empty, Field, Loading, Modal, Pager, SearchInput, Tabs, useConfirm, useLoad, useToast } from '../components/ui.jsx'

const pad = (n) => String(n).padStart(2, '0')
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
const DOW = ['Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab', 'Min']
const fmtD = (s) => (s ? s.split('-').reverse().join('/') : '–')

function monthRange(ym) {
  const [y, m] = ym.split('-').map(Number)
  return [iso(new Date(y, m - 1, 1)), iso(new Date(y, m, 0))]
}

const SPECIAL_CLASS = { OFF: 'is-off', C: 'is-roster', CT: 'is-annual' }

export function ShiftChip({ code, color }) {
  if (!code) return <span className="muted">–</span>
  if (SPECIAL_CLASS[code]) return <span className={`pattern-day ${SPECIAL_CLASS[code]}`}>{code}</span>
  return <span className="pattern-day" style={{ background: color, color: inkOn(color) }}>{code}</span>
}

/* ---------------------------------------------------------------- calendar */

function OverrideModal({ target, shifts, onClose, onDone }) {
  const toast = useToast()
  const [form, setForm] = useState({ date_from: target.date_from, date_to: target.date_to, mode: 'shift', shift_id: shifts[0]?.id || '', notes: '' })
  const [error, setError] = useState('')
  const submit = async (e) => {
    e?.preventDefault()
    try {
      const r = await api('/roster/overrides', {
        method: 'POST',
        body: { employee_ids: target.employees.map((x) => x.id), ...form, shift_id: form.mode === 'shift' ? Number(form.shift_id) : null },
      })
      toast(form.mode === 'clear' ? 'Jadwal dikembalikan ke pola' : `${r.cells} sel jadwal diubah`)
      onDone()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <Modal title="Ubah jadwal" onClose={onClose}
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button><button form="ov-form" className="btn btn-primary">Simpan</button></>}>
      <form id="ov-form" className="form-stack" onSubmit={submit}>
        <p className="muted">
          {target.employees.length === 1 ? target.employees[0].name : `${target.employees.length} karyawan`} · menimpa pola rotasi
        </p>
        <div className="form-grid">
          <Field label="Dari"><input type="date" value={form.date_from} onChange={(e) => setForm({ ...form, date_from: e.target.value })} required /></Field>
          <Field label="Sampai"><input type="date" value={form.date_to} min={form.date_from} onChange={(e) => setForm({ ...form, date_to: e.target.value })} required /></Field>
        </div>
        <Field label="Jadwal">
          <select value={form.mode === 'shift' ? `s${form.shift_id}` : form.mode}
            onChange={(e) => {
              const v = e.target.value
              setForm({ ...form, mode: v.startsWith('s') ? 'shift' : v, shift_id: v.startsWith('s') ? v.slice(1) : form.shift_id })
            }}>
            {shifts.filter((s) => s.is_active).map((s) => <option key={s.id} value={`s${s.id}`}>{s.code} · {s.name} ({s.start_time}–{s.end_time})</option>)}
            <option value="off">OFF (libur)</option>
            <option value="clear">Kembalikan ke pola rotasi</option>
          </select>
        </Field>
        <Field label="Catatan"><input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></Field>
        {error && <div className="alert alert-danger">{error}</div>}
      </form>
    </Modal>
  )
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']
const KIND_SHORT = { LN: 'Libur nasional', CB: 'Cuti bersama', PK: 'Peringatan' }

function NatCal({ from, to }) {
  const all = useLoad(() => api('/roster/holidays'), [])
  if (!all.data) return null
  const fmt = (h) => `${Number(h.date.slice(8))} ${MONTHS[Number(h.date.slice(5, 7)) - 1]}`
  const inMonth = all.data.filter((h) => h.date >= from && h.date <= to)
  const next = all.data.filter((h) => h.date > to).slice(0, 4)
  const item = (h) => (
    <span key={h.id} className={h.kind === 'PK' ? 'natcal-ev' : 'natcal-off'} title={KIND_SHORT[h.kind]}>
      <b>{fmt(h)}</b> {h.name}
    </span>
  )
  return (
    <div className="natcal">
      <span className="natcal-label">Tanggal penting</span>
      {inMonth.length ? inMonth.map(item) : <span className="muted">Tidak ada bulan ini</span>}
      {next.length > 0 && <><span className="natcal-label">Berikutnya</span>{next.map(item)}</>}
    </div>
  )
}

const MONTHS_FULL = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']

/* Kalender tahunan: libur nasional, cuti bersama, peringatan (Hari K3 Nasional). */
function YearCalendar() {
  const [year, setYear] = useState(new Date().getFullYear())
  const list = useLoad(() => api(`/roster/holidays?year=${year}`), [year])
  const today = iso(new Date())
  const byDate = Object.fromEntries((list.data || []).map((h) => [String(h.date).slice(0, 10), h]))
  return (
    <section className="card">
      <div className="filters">
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setYear(year - 1)} aria-label="Tahun sebelumnya"><Icon name="left" size={16} /></button>
        <strong className="year">{year}</strong>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setYear(year + 1)} aria-label="Tahun berikutnya"><Icon name="right" size={16} /></button>
        <span className="legend">
          <span><span className="swatch cal-ln" />Libur nasional</span>
          <span><span className="swatch cal-cb" />Cuti bersama</span>
          <span><span className="swatch cal-pk" />Hari peringatan</span>
        </span>
        <span className="muted small">Tidak mengubah Jadwal Kerja</span>
      </div>
      <div className="ycal">
        {MONTHS_FULL.map((mname, m) => {
          const first = new Date(year, m, 1)
          const lead = (first.getDay() + 6) % 7 // Senin = 0
          const n = new Date(year, m + 1, 0).getDate()
          const cells = [...Array(lead).fill(null), ...Array.from({ length: n }, (_, i) => i + 1)]
          const hs = (list.data || []).filter((h) => Number(String(h.date).slice(5, 7)) === m + 1)
          return (
            <div key={m} className="ycal-month">
              <h3>{mname}</h3>
              <div className="ycal-grid">
                {DOW.map((d) => <span key={d} className="ycal-dow">{d.slice(0, 3)}</span>)}
                {cells.map((d, i) => {
                  if (!d) return <span key={`e${i}`} />
                  const ds = `${year}-${pad(m + 1)}-${pad(d)}`
                  const h = byDate[ds]
                  return (
                    <span key={ds} title={h ? h.name : ''}
                      className={`ycal-day ${h ? `cal-${h.kind.toLowerCase()}` : ''} ${ds === today ? 'is-today' : ''}`}>{d}</span>
                  )
                })}
              </div>
              <ul className="ycal-list">
                {hs.map((h) => (
                  <li key={h.id}><b className={`cal-${h.kind.toLowerCase()}-t`}>{Number(String(h.date).slice(8, 10))}</b> {h.name}</li>
                ))}
              </ul>
            </div>
          )
        })}
      </div>
    </section>
  )
}

// eslint-disable-next-line no-unused-vars
function Calendar({ masters, shifts, isAdmin }) {
  const now = new Date()
  const [month, setMonth] = useState(`${now.getFullYear()}-${pad(now.getMonth() + 1)}`)
  const [filters, setFilters] = useState({ q: '', crew_id: '', site_id: '', department_id: '' })
  const [qInput, setQInput] = useState('')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState({})
  const [target, setTarget] = useState(null)
  const [from, to] = monthRange(month)

  useEffect(() => { const t = setTimeout(() => setFilters((f) => ({ ...f, q: qInput })), 300); return () => clearTimeout(t) }, [qInput])
  useEffect(() => setPage(1), [filters, month])

  const grid = useLoad(() => api(`/roster/schedule${qs({ date_from: from, date_to: to, ...filters, page, page_size: 50 })}`), [from, to, filters, page])
  const sel = Object.values(selected)
  const setF = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value }))
  const shiftMonth = (n) => {
    const [y, m] = month.split('-').map(Number)
    const d = new Date(y, m - 1 + n, 1)
    setMonth(`${d.getFullYear()}-${pad(d.getMonth() + 1)}`)
  }

  return (
    <section className="card">
      <div className="filters">
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => shiftMonth(-1)} aria-label="Bulan sebelumnya"><Icon name="left" size={16} /></button>
        <input type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} />
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => shiftMonth(1)} aria-label="Bulan berikutnya"><Icon name="right" size={16} /></button>
        <SearchInput placeholder="Cari nama / PIN" value={qInput} onChange={(e) => setQInput(e.target.value)} />
        <select value={filters.crew_id} onChange={setF('crew_id')}><option value="">Semua kelompok</option>{masters.crews.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
        <select value={filters.site_id} onChange={setF('site_id')}><option value="">Semua site</option>{masters.sites.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
        {isAdmin && sel.length > 0 && (
          <button type="button" className="btn btn-primary btn-sm" onClick={() => setTarget({ employees: sel, date_from: from, date_to: to })}>
            Ubah jadwal {sel.length} karyawan
          </button>
        )}
      </div>
      <div className="legend">
        {shifts.filter((s) => s.is_active).map((s) => <span key={s.id}><span className="swatch" style={{ background: s.color }} />{s.code} {s.start_time}–{s.end_time}</span>)}
        <span><span className="swatch" style={{ background: 'transparent' }} />OFF</span>
        <span>Sudut gelap: diubah manual</span>
        <span className="text-danger">Merah kecil: sakit, izin, atau cuti</span>
      </div>
      <NatCal from={from} to={to} />
      {!grid.data ? <Loading /> : grid.data.rows.length === 0 ? <Empty>Tidak ada karyawan.</Empty> : (
        <>
          <div className="sched-wrap" style={{ marginTop: 12 }}>
            <table className="sched">
              <thead>
                <tr>
                  <th className="emp">
                    {isAdmin && (
                      <input type="checkbox" aria-label="Pilih semua di halaman ini"
                        checked={grid.data.rows.every((r) => selected[r.id])}
                        onChange={(e) => setSelected((s) => {
                          const n = { ...s }
                          grid.data.rows.forEach((r) => (e.target.checked ? (n[r.id] = { id: r.id, name: r.name }) : delete n[r.id]))
                          return n
                        })} />
                    )}{' '}Karyawan
                  </th>
                  {grid.data.days.map((d) => (
                    <th key={d.date} className={`${d.weekday >= 5 ? 'weekend' : ''} ${d.holiday ? 'holiday' : ''} ${d.event ? 'event' : ''}`} title={d.holiday || d.event || ''}>
                      {Number(d.date.slice(8))}<small>{DOW[d.weekday]}</small>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {grid.data.rows.map((r) => (
                  <tr key={r.id}>
                    <td className="emp" title={`${r.name} · ${r.pin}`}>
                      {isAdmin && (
                        <input type="checkbox" checked={!!selected[r.id]} aria-label={`Pilih ${r.name}`}
                          onChange={(e) => setSelected((s) => { const n = { ...s }; e.target.checked ? (n[r.id] = { id: r.id, name: r.name }) : delete n[r.id]; return n })} />
                      )}{' '}
                      {r.name} <span className="mono">{r.crew_name || r.pin}</span>
                    </td>
                    {r.cells.map((c, i) => {
                      const d = grid.data.days[i].date
                      return (
                        <td key={d} style={c.color ? { background: c.color } : undefined}>
                          <button type="button" disabled={!isAdmin}
                            className={`sched-cell ${c.kind === 'off' ? 'off' : ''} ${c.kind === 'none' ? 'none' : ''} ${c.source === 'override' ? 'override' : ''}`}
                            style={c.color ? { color: inkOn(c.color) } : undefined}
                            title={`${r.name} · ${fmtD(d)} · ${c.code || 'tanpa jadwal'}${c.source === 'override' ? ' (manual)' : ''}`}
                            onClick={() => setTarget({ employees: [{ id: r.id, name: r.name }], date_from: d, date_to: d })}>
                            {c.code || '·'}
                            {c.absence && <span className="sia">{c.absence}</span>}
                          </button>
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager page={page} pageSize={50} total={grid.data.total} onPage={setPage} />
        </>
      )}
      {target && <OverrideModal target={target} shifts={shifts} onClose={() => setTarget(null)} onDone={() => { setTarget(null); setSelected({}); grid.reload() }} />}
    </section>
  )
}

/* ---------------------------------------------------------------- shifts */

const EMPTY_SHIFT = { code: '', name: '', start_time: '07:00', end_time: '19:00', break_minutes: 60, late_tolerance: 5, early_tolerance: 0, window_before: 180, window_after: 300, color: '#0FA3B1', require_checkout: true, is_active: true }

function ShiftForm({ item, onClose, onSaved }) {
  const toast = useToast()
  const [f, setF] = useState(item?.id ? item : EMPTY_SHIFT)
  const [error, setError] = useState('')
  useEffect(() => {
    if (item?.id) return
    api('/settings').then(({ values: v }) => setF((cur) => ({
      ...cur,
      late_tolerance: v.default_late_tolerance,
      early_tolerance: v.default_early_tolerance,
      break_minutes: v.default_break_minutes,
      window_before: v.default_window_before,
      window_after: v.default_window_after,
    }))).catch(() => {})
  }, [item?.id])
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.type === 'number' ? Number(e.target.value) : e.target.value })
  const overnight = f.end_time <= f.start_time
  const submit = async (e) => {
    e.preventDefault()
    try {
      await api(item?.id ? `/roster/shifts/${item.id}` : '/roster/shifts', { method: item?.id ? 'PUT' : 'POST', body: f })
      toast('Shift disimpan')
      onSaved()
    } catch (err) { setError(err.message) }
  }
  return (
    <Modal title={item?.id ? `Ubah shift ${item.code}` : 'Tambah shift'} onClose={onClose} wide
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button><button form="shift-form" className="btn btn-primary">Simpan</button></>}>
      <form id="shift-form" className="form-grid form-grid-3" onSubmit={submit}>
        <Field label="Kode"><input value={f.code} onChange={set('code')} required maxLength={10} placeholder="D" /></Field>
        <Field label="Nama"><input value={f.name} onChange={set('name')} required maxLength={60} placeholder="Day Shift" /></Field>
        <Field label="Warna"><input type="color" value={f.color} onChange={set('color')} /></Field>
        <Field label="Jam masuk"><input type="time" value={f.start_time} onChange={set('start_time')} required /></Field>
        <Field label="Jam pulang" hint={overnight ? 'Lintas hari: pulang keesokan harinya.' : ''}><input type="time" value={f.end_time} onChange={set('end_time')} required /></Field>
        <Field label="Istirahat (menit)"><input type="number" min={0} value={f.break_minutes} onChange={set('break_minutes')} /></Field>
        <Field label="Toleransi telat (menit)"><input type="number" min={0} value={f.late_tolerance} onChange={set('late_tolerance')} /></Field>
        <Field label="Toleransi pulang cepat (menit)"><input type="number" min={0} value={f.early_tolerance} onChange={set('early_tolerance')} /></Field>
        <div />
        <Field label="Scan diterima sebelum masuk (menit)" hint="Jendela awal scan untuk shift ini."><input type="number" min={0} value={f.window_before} onChange={set('window_before')} /></Field>
        <Field label="Scan diterima setelah pulang (menit)" hint="Jendela akhir scan untuk shift ini."><input type="number" min={0} value={f.window_after} onChange={set('window_after')} /></Field>
        <div className="checks">
          <label className="check" title="Bila dimatikan, satu scan masuk sudah dihitung hadir."><input type="checkbox" checked={f.require_checkout} onChange={set('require_checkout')} /> Wajib scan pulang</label>
          <label className="check"><input type="checkbox" checked={f.is_active} onChange={set('is_active')} /> Aktif</label>
        </div>
        {!f.require_checkout && <p className="muted small span-2">Satu scan masuk sudah dihitung hadir.</p>}
        {error && <div className="alert alert-danger span-2">{error}</div>}
      </form>
    </Modal>
  )
}

function Shifts({ shifts, reload, isAdmin }) {
  const confirm = useConfirm()
  const toast = useToast()
  const [editing, setEditing] = useState(null)
  const seed = async () => {
    try { await api('/roster/seed-defaults', { method: 'POST' }); toast('Shift & pola contoh dibuat'); reload() } catch (e) { toast(e.message, 'error') }
  }
  const remove = async (s) => {
    if (!await confirm({ title: `Hapus shift ${s.code}?`, action: 'Hapus shift', danger: true })) return
    try { await api(`/roster/shifts/${s.id}`, { method: 'DELETE' }); reload() } catch (e) { toast(e.message, 'error') }
  }
  return (
    <section className="card">
      <div className="card-head">
        <h2>Shift</h2>
        {isAdmin && <div className="actions">
          {shifts.length === 0 && <button type="button" className="btn btn-ghost btn-sm" onClick={seed}>Buat contoh D/N</button>}
          <button type="button" className="btn btn-primary btn-sm" onClick={() => setEditing({})}><Icon name="plus" size={16} />Tambah shift</button>
        </div>}
      </div>
      {shifts.length === 0 ? <Empty>Belum ada shift.</Empty> : (
        <div className="table-wrap"><table>
          <thead><tr><th>Kode</th><th>Nama</th><th>Jam</th><th className="num">Istirahat</th><th className="num">Tol. telat</th><th className="num">Tol. pulang</th><th>Jendela scan</th><th>Scan pulang</th><th>Status</th>{isAdmin && <th />}</tr></thead>
          <tbody>{shifts.map((s) => (
            <tr key={s.id} className={s.is_active ? '' : 'row-muted'}>
              <td><ShiftChip code={s.code} color={s.color} /></td>
              <td>{s.name}</td>
              <td className="mono">{s.start_time}–{s.end_time}{s.overnight && <span className="muted"> (+1)</span>}</td>
              <td className="num">{s.break_minutes} mnt</td>
              <td className="num">{s.late_tolerance} mnt</td>
              <td className="num">{s.early_tolerance} mnt</td>
              <td className="small muted">−{s.window_before} / +{s.window_after} mnt</td>
              <td>{s.require_checkout ? 'Wajib' : 'Tidak wajib'}</td>
              <td>{s.is_active ? <Badge kind="ok">Aktif</Badge> : <Badge>Nonaktif</Badge>}</td>
              {isAdmin && <td className="num nowrap">
                <button type="button" className="btn btn-quiet btn-sm" onClick={() => setEditing(s)}>Ubah</button>
                <button type="button" className="btn btn-quiet btn-sm btn-danger-text" onClick={() => remove(s)}>Hapus</button>
              </td>}
            </tr>))}</tbody>
        </table></div>
      )}
      {editing && <ShiftForm item={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />}
    </section>
  )
}

/* ---------------------------------------------------------------- patterns */

function PatternForm({ item, shifts, onClose, onSaved }) {
  const toast = useToast()
  const [f, setF] = useState(item?.id ? { ...item } : { name: '', days: [shifts[0]?.id ?? null], observe_holidays: false, is_active: true })
  const [error, setError] = useState('')
  const byId = useMemo(() => Object.fromEntries(shifts.map((s) => [s.id, s])), [shifts])

  const quick = (spec) => {
    // spec like [[id, n], [null, n]]
    setF({ ...f, days: spec.flatMap(([id, n]) => Array(n).fill(id)) })
  }
  const ds = shifts.find((s) => s.code === 'D')?.id ?? shifts[0]?.id
  const ns = shifts.find((s) => s.code === 'N')?.id ?? shifts[1]?.id ?? ds

  const submit = async (e) => {
    e.preventDefault()
    try {
      await api(item?.id ? `/roster/patterns/${item.id}` : '/roster/patterns', { method: item?.id ? 'PUT' : 'POST', body: f })
      toast('Pola disimpan')
      onSaved()
    } catch (err) { setError(err.message) }
  }
  const setDay = (i, v) => setF({ ...f, days: f.days.map((d, j) => (j === i ? (v === '' ? null : Number(v)) : d)) })

  return (
    <Modal title={item?.id ? `Ubah pola ${item.name}` : 'Tambah pola rotasi'} onClose={onClose} wide
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button><button form="pat-form" className="btn btn-primary">Simpan</button></>}>
      <form id="pat-form" className="form-stack" onSubmit={submit}>
        <Field label="Nama pola"><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required maxLength={80} placeholder="14-7 D/N" /></Field>
        <div>
          <div className="field-label" >Isi cepat</div>
          <div className="actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => quick([[ds, 5], [null, 2]])}>5-2</button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => quick([[ds, 6], [null, 1]])}>6-1</button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => quick([[ds, 10], [null, 4]])}>10-4</button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => quick([[ds, 14], [null, 7]])}>14-7</button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => quick([[ds, 7], [ns, 7], [null, 7]])}>7 D · 7 N · 7 OFF</button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => quick([[ds, 2], [ns, 2], [null, 2]])}>2-2-2</button>
          </div>
        </div>
        <div>
          <div className="field-label" >Siklus {f.days.length} hari (hari ke-1 = tanggal mulai penugasan)</div>
          <div className="pattern-editor">
            {f.days.map((d, i) => (
              <select key={i} value={d ?? ''} onChange={(e) => setDay(i, e.target.value)} aria-label={`Hari ${i + 1}`}
                style={d && byId[d] ? { background: byId[d].color, color: inkOn(byId[d].color) } : undefined}>
                {shifts.map((s) => <option key={s.id} value={s.id}>{i + 1}: {s.code}</option>)}
                <option value="">{i + 1}: OFF</option>
              </select>
            ))}
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setF({ ...f, days: [...f.days, f.days[f.days.length - 1] ?? null] })}>+ hari</button>
            {f.days.length > 1 && <button type="button" className="btn btn-ghost btn-sm" onClick={() => setF({ ...f, days: f.days.slice(0, -1) })}>− hari</button>}
          </div>
        </div>
        <label className="check"><input type="checkbox" checked={f.observe_holidays} onChange={(e) => setF({ ...f, observe_holidays: e.target.checked })} /> Libur saat tanggal merah (untuk pola kantor)</label>
        <label className="check"><input type="checkbox" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} /> Aktif</label>
        {error && <div className="alert alert-danger">{error}</div>}
      </form>
    </Modal>
  )
}

function Patterns({ shifts, isAdmin }) {
  const confirm = useConfirm()
  const toast = useToast()
  const list = useLoad(() => api('/roster/patterns'), [])
  const [editing, setEditing] = useState(null)
  const byCode = Object.fromEntries(shifts.map((s) => [s.code, s]))
  const remove = async (p) => {
    if (!await confirm({ title: `Hapus pola ${p.name}?`, action: 'Hapus pola', danger: true })) return
    try { await api(`/roster/patterns/${p.id}`, { method: 'DELETE' }); list.reload() } catch (e) { toast(e.message, 'error') }
  }
  return (
    <section className="card">
      <div className="card-head">
        <h2>Pola rotasi</h2>
        {isAdmin && <button type="button" className="btn btn-primary btn-sm" disabled={!shifts.length} onClick={() => setEditing({})}><Icon name="plus" size={16} />Tambah pola</button>}
      </div>
      {!shifts.length && <div className="alert alert-info">Buat shift dulu di tab Shift.</div>}
      {!list.data ? <Loading /> : list.data.length === 0 ? <Empty>Belum ada pola.</Empty> : (
        <div className="table-wrap"><table>
          <thead><tr><th>Nama</th><th className="num">Siklus</th><th>Urutan</th><th>Tanggal merah</th>{isAdmin && <th />}</tr></thead>
          <tbody>{list.data.map((p) => (
            <tr key={p.id} className={p.is_active ? '' : 'row-muted'}>
              <td className="strong">{p.name}</td>
              <td className="num">{p.cycle} hari</td>
              <td><div className="pattern-strip">{p.codes.map((c, i) => <ShiftChip key={i} code={c} color={byCode[c]?.color} />)}</div></td>
              <td>{p.observe_holidays ? 'Libur' : 'Tetap kerja'}</td>
              {isAdmin && <td className="num nowrap">
                <button type="button" className="btn btn-quiet btn-sm" onClick={() => setEditing(p)}>Ubah</button>
                <button type="button" className="btn btn-quiet btn-sm btn-danger-text" onClick={() => remove(p)}>Hapus</button>
              </td>}
            </tr>))}</tbody>
        </table></div>
      )}
      {editing && <PatternForm item={editing} shifts={shifts} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); list.reload() }} />}
    </section>
  )
}

/* ---------------------------------------------------------------- assignments */

function AssignmentForm({ item, masters, patterns, onClose, onSaved }) {
  const toast = useToast()
  const [f, setF] = useState(item?.id
    ? { ...item, target: item.crew_id ? 'crew' : 'employee', employee: item.employee_id ? { id: item.employee_id, name: item.employee_name, pin: item.employee_pin } : null, end_date: item.end_date || '' }
    : { target: 'crew', crew_id: '', employee: null, pattern_id: patterns[0]?.id || '', start_date: '', end_date: '', notes: '' })
  const [error, setError] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    const body = {
      pattern_id: Number(f.pattern_id), start_date: f.start_date, end_date: f.end_date || null, notes: f.notes || '',
      crew_id: f.target === 'crew' ? Number(f.crew_id) || null : null,
      employee_id: f.target === 'employee' ? f.employee?.id || null : null,
    }
    try {
      await api(item?.id ? `/roster/assignments/${item.id}` : '/roster/assignments', { method: item?.id ? 'PUT' : 'POST', body })
      toast('Penugasan disimpan')
      onSaved()
    } catch (err) { setError(err.message) }
  }
  return (
    <Modal title={item?.id ? 'Ubah penugasan' : 'Tugaskan pola rotasi'} onClose={onClose}
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button><button form="asg-form" className="btn btn-primary">Simpan</button></>}>
      <form id="asg-form" className="form-stack" onSubmit={submit}>
        <div className="seg" role="group" aria-label="Untuk">
          <button type="button" className={f.target === 'crew' ? 'active' : ''} aria-pressed={f.target === 'crew'} onClick={() => setF({ ...f, target: 'crew' })}>Per kelompok</button>
          <button type="button" className={f.target === 'employee' ? 'active' : ''} aria-pressed={f.target === 'employee'} onClick={() => setF({ ...f, target: 'employee' })}>Per karyawan</button>
        </div>
        {f.target === 'crew' ? (
          <Field label="Kelompok" hint={masters.crews.length ? 'Semua anggota kelompok mengikuti pola ini.' : 'Belum ada kelompok. Tambahkan di Master Data → Kelompok.'}>
            <select value={f.crew_id} onChange={(e) => setF({ ...f, crew_id: e.target.value })} required>
              <option value="">– Pilih kelompok –</option>
              {masters.crews.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </Field>
        ) : (
          <Field label="Karyawan" hint="Penugasan per karyawan mengalahkan penugasan kelompok."><EmployeePicker value={f.employee} onChange={(v) => setF({ ...f, employee: v })} required /></Field>
        )}
        <Field label="Pola rotasi">
          <select value={f.pattern_id} onChange={(e) => setF({ ...f, pattern_id: e.target.value })} required>
            {patterns.filter((p) => p.is_active).map((p) => <option key={p.id} value={p.id}>{p.name} ({p.cycle} hari)</option>)}
          </select>
        </Field>
        <div className="form-grid">
          <Field label="Mulai (hari ke-1 siklus)"><input type="date" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} required /></Field>
          <Field label="Selesai" hint="Kosong = berlaku terus."><input type="date" value={f.end_date} min={f.start_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} /></Field>
        </div>
        <Field label="Catatan"><input value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
        {error && <div className="alert alert-danger">{error}</div>}
      </form>
    </Modal>
  )
}

function Assignments({ masters, isAdmin }) {
  const confirm = useConfirm()
  const toast = useToast()
  const list = useLoad(() => api('/roster/assignments'), [])
  const patterns = useLoad(() => api('/roster/patterns'), [])
  const [editing, setEditing] = useState(null)
  const remove = async (a) => {
    if (!await confirm({ title: 'Hapus penugasan ini?', action: 'Hapus penugasan', danger: true })) return
    try { await api(`/roster/assignments/${a.id}`, { method: 'DELETE' }); list.reload() } catch (e) { toast(e.message, 'error') }
  }
  return (
    <section className="card">
      <div className="card-head">
        <h2>Penugasan pola</h2>
        {isAdmin && <button type="button" className="btn btn-primary btn-sm" disabled={!patterns.data?.length} onClick={() => setEditing({})}><Icon name="plus" size={16} />Tugaskan pola</button>}
      </div>
      <ol className="prio" aria-label="Urutan prioritas jadwal"><li>Perubahan harian</li><li>Per karyawan</li><li>Per kelompok</li></ol>
      {!list.data ? <Loading /> : list.data.length === 0 ? <Empty>Belum ada penugasan.</Empty> : (
        <div className="table-wrap"><table>
          <thead><tr><th>Untuk</th><th>Pola</th><th>Mulai</th><th>Selesai</th><th>Catatan</th>{isAdmin && <th />}</tr></thead>
          <tbody>{list.data.map((a) => (
            <tr key={a.id}>
              <td>{a.crew_id ? <><Badge kind="info">Kelompok</Badge> {a.crew_name}</> : <>{a.employee_name} <span className="mono muted">{a.employee_pin}</span></>}</td>
              <td>{a.pattern_name}</td>
              <td className="mono">{fmtD(a.start_date)}</td>
              <td className="mono">{a.end_date ? fmtD(a.end_date) : 'terus'}</td>
              <td className="muted small">{a.notes}</td>
              {isAdmin && <td className="num nowrap">
                <button type="button" className="btn btn-quiet btn-sm" onClick={() => setEditing(a)}>Ubah</button>
                <button type="button" className="btn btn-quiet btn-sm btn-danger-text" onClick={() => remove(a)}>Hapus</button>
              </td>}
            </tr>))}</tbody>
        </table></div>
      )}
      {editing && patterns.data && <AssignmentForm item={editing} masters={masters} patterns={patterns.data} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); list.reload() }} />}
    </section>
  )
}

/* ---------------------------------------------------------------- holidays */

const KIND_LABEL = { LN: "Libur nasional", CB: "Cuti bersama", PK: "Hari peringatan" }

// eslint-disable-next-line no-unused-vars
function Holidays({ isAdmin }) {
  const toast = useToast()
  const [year, setYear] = useState(new Date().getFullYear())
  const list = useLoad(() => api(`/roster/holidays?year=${year}`), [year])
  const [f, setF] = useState({ date: "", name: "", kind: "LN" })
  const add = async (e) => {
    e.preventDefault()
    try { await api('/roster/holidays', { method: 'POST', body: f }); setF({ date: "", name: "", kind: "LN" }); list.reload() } catch (err) { toast(err.message, 'error') }
  }
  const remove = async (h) => {
    try { await api(`/roster/holidays/${h.id}`, { method: 'DELETE' }); list.reload() } catch (e) { toast(e.message, 'error') }
  }
  return (
    <section className="card">
      <div className="card-head">
        <h2>Data kalender nasional</h2>
        <input type="number" value={year} onChange={(e) => setYear(Number(e.target.value))} style={{ width: 100 }} aria-label="Tahun" />
      </div>
      {isAdmin && (
        <form className="filters" onSubmit={add}>
          <input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} required />
          <input placeholder="Nama hari libur" aria-label="Nama hari libur" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required />
          <select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })} aria-label="Jenis"><option value="LN">Libur nasional</option><option value="CB">Cuti bersama</option><option value="PK">Hari peringatan</option></select>
          <button className="btn btn-primary btn-sm">Tambah</button>
        </form>
      )}
      {!list.data ? <Loading /> : list.data.length === 0 ? <Empty>Belum ada hari libur di {year}.</Empty> : (
        <div className="table-wrap"><table>
          <thead><tr><th>Tanggal</th><th>Nama</th><th>Jenis</th>{isAdmin && <th />}</tr></thead>
          <tbody>{list.data.map((h) => (
            <tr key={h.id}><td className="mono">{fmtD(h.date)}</td><td>{h.name}</td><td>{KIND_LABEL[h.kind] || h.kind}</td>
              {isAdmin && <td className="num"><button type="button" className="btn btn-quiet btn-sm btn-danger-text" onClick={() => remove(h)}>Hapus</button></td>}</tr>
          ))}</tbody>
        </table></div>
      )}
    </section>
  )
}

/* ---------------------------------------------------------------- jadwal kerja (lembar ala Excel) */

function WorkSheet({ masters, shifts, isAdmin }) {
  const toast = useToast()
  const now = new Date()
  const [month, setMonth] = useState(`${now.getFullYear()}-${pad(now.getMonth() + 1)}`)
  const [filters, setFilters] = useState({ q: '', crew_id: '', site_id: '' })
  const [qInput, setQInput] = useState('')
  const [page, setPage] = useState(1)
  const [saving, setSaving] = useState(false)
  const [from, to] = monthRange(month)
  useEffect(() => { const t = setTimeout(() => setFilters((f) => ({ ...f, q: qInput })), 300); return () => clearTimeout(t) }, [qInput])
  useEffect(() => setPage(1), [filters, month])
  const grid = useLoad(() => api(`/roster/schedule${qs({ date_from: from, date_to: to, ...filters, page, page_size: 200 })}`), [from, to, filters, page])
  const setF = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value }))
  const shiftMonth = (n) => {
    const [y, m] = month.split('-').map(Number)
    const d = new Date(y, m - 1 + n, 1)
    setMonth(`${d.getFullYear()}-${pad(d.getMonth() + 1)}`)
  }
  const save = async (cells) => {
    setSaving(true)
    try {
      const r = await api('/roster/overrides/cells', { method: 'POST', body: { cells } })
      toast(`${r.cells} sel tersimpan`)
      grid.reload()
    } catch (e) { toast(e.message, 'error') } finally { setSaving(false) }
  }
  return (
    <section className="card">
      <div className="filters">
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => shiftMonth(-1)} aria-label="Bulan sebelumnya"><Icon name="left" size={16} /></button>
        <input type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} />
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => shiftMonth(1)} aria-label="Bulan berikutnya"><Icon name="right" size={16} /></button>
        <SearchInput placeholder="Cari nama / PIN" value={qInput} onChange={(e) => setQInput(e.target.value)} />
        <select value={filters.crew_id} onChange={setF('crew_id')}><option value="">Semua kelompok</option>{masters.crews.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
        <select value={filters.site_id} onChange={setF('site_id')}><option value="">Semua site</option>{masters.sites.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
      </div>
      <NatCal from={from} to={to} />
      {isAdmin && shifts.length === 0 && <div className="alert alert-info">Belum ada shift, baru bisa isi OFF. Buat shift di tab Shift.</div>}
      {!grid.data ? <Loading /> : grid.data.rows.length === 0 ? <Empty>Tidak ada karyawan.</Empty> : (
        <>
          <RosterSheet rows={grid.data.rows} days={grid.data.days} shifts={shifts.filter((s) => s.is_active)} editable={isAdmin} onSave={save} saving={saving} DOW={DOW} />
          <Pager page={page} pageSize={200} total={grid.data.total} onPage={setPage} />
        </>
      )}
    </section>
  )
}

/* ---------------------------------------------------------------- page */

const WEEKDAYS = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu', 'Minggu']

function WeeklySchedules({ shifts, isAdmin }) {
  const toast = useToast()
  const pats = useLoad(() => api('/roster/patterns'), [])
  const asg = useLoad(() => api('/roster/assignments'), [])
  const [edits, setEdits] = useState({})
  const [saving, setSaving] = useState(null)
  if (!pats.data || !asg.data) return null
  // Weekly pattern = 7-day cycle assigned to a kelompok starting on a Monday, so day 1 = Senin.
  const items = asg.data
    .filter((a) => a.crew_id && new Date(`${a.start_date}T00:00:00`).getDay() === 1)
    .map((a) => ({ a, p: pats.data.find((p) => p.id === a.pattern_id && p.cycle === 7) }))
    .filter((x) => x.p)
  if (!items.length) return null
  const active = shifts.filter((s) => s.is_active)

  const save = async (p) => {
    setSaving(p.id)
    try {
      await api(`/roster/patterns/${p.id}`, { method: 'PUT', body: { name: p.name, days: edits[p.id], observe_holidays: p.observe_holidays, is_active: p.is_active } })
      toast('Jadwal mingguan disimpan')
      setEdits((e) => { const n = { ...e }; delete n[p.id]; return n })
      pats.reload()
    } catch (e) { toast(e.message, 'error') } finally { setSaving(null) }
  }

  return items.map(({ a, p }) => {
    const days = edits[p.id] || p.days
    const setDay = (i, v) => setEdits({ ...edits, [p.id]: days.map((d, j) => (j === i ? (v === '' ? null : Number(v)) : d)) })
    return (
      <section key={a.id} className="card">
        <div className="card-head">
          <div><h2>Jadwal mingguan kelompok {a.crew_name}</h2><p className="muted small">Berlaku untuk semua anggota, termasuk tanggal yang sudah lewat.</p></div>
          {isAdmin && edits[p.id] && <button type="button" className="btn btn-primary btn-sm" disabled={saving === p.id} onClick={() => save(p)}>{saving === p.id ? 'Menyimpan…' : 'Simpan'}</button>}
        </div>
        <div className="week-grid">
          {WEEKDAYS.map((w, i) => (
            <label key={w} className="week-day">
              <span>{w}</span>
              <select value={days[i] ?? ''} disabled={!isAdmin} onChange={(e) => setDay(i, e.target.value)}>
                {active.map((s) => <option key={s.id} value={s.id}>{s.code} · {s.start_time}–{s.end_time}</option>)}
                {days[i] && !active.some((s) => s.id === days[i]) && <option value={days[i]}>{shifts.find((s) => s.id === days[i])?.code || '?'} (nonaktif)</option>}
                <option value="">OFF (libur)</option>
              </select>
            </label>
          ))}
        </div>
      </section>
    )
  })
}

const TABS = [['shift', 'Shift'], ['penugasan', 'Jadwal Kerja'], ['kalender', 'Kalender']]

export default function Schedule() {
  const { isAdmin } = useAuth()
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') || 'shift'
  const shifts = useLoad(() => api('/roster/shifts'), [])
  const crews = useLoad(() => api('/masters/crews'), [])
  const sites = useLoad(() => api('/masters/sites'), [])
  const masters = { crews: crews.data || [], sites: sites.data || [] }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Jadwal Shift</h1>
          <p className="muted">Jam shift, jadwal kerja, dan kalender nasional.</p>
        </div>
      </div>
      <Tabs items={TABS} value={tab} onChange={(k) => setParams({ tab: k })} />
      {tab === 'kalender' && <YearCalendar />}
      {tab === 'penugasan' && <WorkSheet masters={masters} shifts={shifts.data || []} isAdmin={isAdmin} />}
      {tab === 'pola' && <Patterns shifts={shifts.data || []} isAdmin={isAdmin} />}
      {tab === 'shift' && <><Shifts shifts={shifts.data || []} reload={shifts.reload} isAdmin={isAdmin} /><WeeklySchedules shifts={shifts.data || []} isAdmin={isAdmin} /></>}
    </div>
  )
}
