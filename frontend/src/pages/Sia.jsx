import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, download, qs } from '../api.js'
import { useAuth } from '../App.jsx'
import EmployeePicker from '../components/EmployeePicker.jsx'
import Icon from '../components/icons.jsx'
import { Badge, Empty, Field, Loading, Modal, Pager, SearchInput, todayISO, useConfirm, useLoad, useToast } from '../components/ui.jsx'

const TYPES = [['S', 'Sakit'], ['I', 'Izin'], ['C', 'Cuti']]
const KIND = { S: 'info', I: 'info', C: 'info' }
const fmtD = (s) => (s ? s.split('-').reverse().join('/') : '–')

function AbsenceForm({ item, onClose, onSaved }) {
  const toast = useToast()
  const today = todayISO()
  const [f, setF] = useState(item?.id
    ? { ...item, employee: { id: item.employee_id, name: item.employee_name, pin: item.pin } }
    : { employee: null, type: 'S', date_from: today, date_to: today, notes: '' })
  const [error, setError] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    if (!f.employee) return setError('Pilih karyawan')
    try {
      const body = { employee_id: f.employee.id, type: f.type, date_from: f.date_from, date_to: f.date_to, notes: f.notes || '' }
      await api(item?.id ? `/absences/${item.id}` : '/absences', { method: item?.id ? 'PUT' : 'POST', body })
      toast('Data SIA disimpan')
      onSaved()
    } catch (err) { setError(err.message) }
  }
  return (
    <Modal title={item?.id ? 'Ubah SIA' : 'Catat Sakit / Izin / Cuti'} onClose={onClose}
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button><button form="sia-form" className="btn btn-primary">Simpan</button></>}>
      <form id="sia-form" className="form-stack" onSubmit={submit}>
        <Field label="Karyawan"><EmployeePicker value={f.employee} onChange={(v) => setF({ ...f, employee: v })} required /></Field>
        <Field label="Jenis">
          <div className="checks" role="radiogroup">
            {TYPES.map(([k, l]) => (
              <label key={k} className="check"><input type="radio" name="type" checked={f.type === k} onChange={() => setF({ ...f, type: k })} /> {l}</label>
            ))}
          </div>
        </Field>
        <div className="form-grid">
          <Field label="Dari"><input type="date" value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value, date_to: e.target.value > f.date_to ? e.target.value : f.date_to })} required /></Field>
          <Field label="Sampai"><input type="date" value={f.date_to} min={f.date_from} onChange={(e) => setF({ ...f, date_to: e.target.value })} required /></Field>
        </div>
        <Field label="Keterangan" hint="Mis. nomor surat dokter, alasan izin."><textarea rows={3} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} maxLength={1000} /></Field>
        {error && <div className="alert alert-danger">{error}</div>}
      </form>
    </Modal>
  )
}

export default function Sia() {
  const { isAdmin } = useAuth()
  const confirm = useConfirm()
  const toast = useToast()
  const d = new Date()
  const first = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`
  const [filters, setFilters] = useState({ date_from: first, date_to: '', q: '', type: '' })
  const [qInput, setQInput] = useState('')
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState(null)
  useEffect(() => { const t = setTimeout(() => setFilters((f) => ({ ...f, q: qInput })), 300); return () => clearTimeout(t) }, [qInput])
  useEffect(() => setPage(1), [filters])
  const list = useLoad(() => api(`/absences${qs({ ...filters, page, page_size: 50 })}`), [filters, page])
  const set = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value }))

  const remove = async (a) => {
    if (!await confirm({ title: `Hapus catatan ${a.type_label.toLowerCase()}?`, text: `${a.employee_name} · ${fmtD(a.date_from)}–${fmtD(a.date_to)}`, action: 'Hapus catatan', danger: true })) return
    try { await api(`/absences/${a.id}`, { method: 'DELETE' }); toast('Dihapus'); list.reload() } catch (e) { toast(e.message, 'error') }
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Sakit · Izin · Cuti</h1>
          <p className="muted">Hari yang tercatat di sini tidak dihitung alpa.</p>
        </div>
        <div className="actions">
          <button type="button" className="btn btn-ghost" onClick={() => download(`/absences/export.xlsx${qs(filters)}`)}><Icon name="download" size={16} />Export Excel</button>
          {isAdmin && <button type="button" className="btn btn-primary" onClick={() => setEditing({})}><Icon name="plus" size={16} />Catat SIA</button>}
        </div>
      </div>
      <section className="card">
        <div className="filters">
          <label className="inline-field">Dari <input type="date" value={filters.date_from} onChange={set('date_from')} /></label>
          <label className="inline-field">Sampai <input type="date" value={filters.date_to} onChange={set('date_to')} /></label>
          <SearchInput placeholder="Cari nama / PIN / NIK" value={qInput} onChange={(e) => setQInput(e.target.value)} />
          <select value={filters.type} onChange={set('type')}>
            <option value="">Semua jenis</option>
            {TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </div>
        {!list.data ? <Loading /> : list.data.items.length === 0 ? (
          <Empty>Tidak ada catatan. Untuk melihat Alpa, buka <Link to="/kehadiran?tab=rekap">Rekap periode</Link>.</Empty>
        ) : (
          <>
            <div className="table-wrap"><table>
              <thead><tr><th>Karyawan</th><th>Jenis</th><th>Dari</th><th>Sampai</th><th className="num">Hari</th><th>Keterangan</th>{isAdmin && <th />}</tr></thead>
              <tbody>{list.data.items.map((a) => (
                <tr key={a.id}>
                  <td className="nowrap"><span className="strong">{a.employee_name}</span> <span className="mono muted">{a.pin}</span></td>
                  <td><Badge kind={KIND[a.type]}>{a.type_label}</Badge></td>
                  <td className="mono">{fmtD(a.date_from)}</td>
                  <td className="mono">{fmtD(a.date_to)}</td>
                  <td className="num">{a.days}</td>
                  <td className="cell-wrap small">{a.notes}</td>
                  {isAdmin && <td className="num nowrap">
                    <button type="button" className="btn btn-quiet btn-sm" onClick={() => setEditing(a)}>Ubah</button>
                    <button type="button" className="btn btn-quiet btn-sm btn-danger-text" onClick={() => remove(a)}>Hapus</button>
                  </td>}
                </tr>))}</tbody>
            </table></div>
            <Pager page={page} pageSize={50} total={list.data.total} onPage={setPage} />
          </>
        )}
      </section>
      {editing && <AbsenceForm item={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); list.reload() }} />}
    </div>
  )
}
