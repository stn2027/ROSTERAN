import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, download, qs } from '../api.js'
import { useAuth } from '../App.jsx'
import Icon from '../components/icons.jsx'
import { Badge, Empty, Field, Loading, Modal, Pager, SearchInput, Tabs, fmtDateTime, fmtNum, fmtWall, useConfirm, useLoad, useToast } from '../components/ui.jsx'

function useMasters() {
  const sites = useLoad(() => api('/masters/sites'), [])
  const departments = useLoad(() => api('/masters/departments'), [])
  const contractors = useLoad(() => api('/masters/contractors'), [])
  const crews = useLoad(() => api('/masters/crews'), [])
  return { sites: sites.data || [], departments: departments.data || [], contractors: contractors.data || [], crews: crews.data || [] }
}

function MasterSelect({ items, value, onChange, empty = '– Semua –' }) {
  return (
    <select value={value ?? ''} onChange={(e) => onChange(e.target.value)}>
      <option value="">{empty}</option>
      {items.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
    </select>
  )
}

function EmployeeForm({ emp, masters, onClose, onSaved }) {
  const toast = useToast()
  const [form, setForm] = useState(
    emp?.id ? { ...emp } : { pin: emp?.pin || '', nik: emp?.pin || '', name: emp?.name || '', department_id: '', site_id: '', contractor_id: '', crew_id: '', is_active: true, notes: '' },
  )
  const [error, setError] = useState('')
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const setV = (k) => (v) => setForm({ ...form, [k]: v })

  const submit = async (e) => {
    e.preventDefault()
    const num = (v) => (v === '' || v === null || v === undefined ? null : Number(v))
    const body = {
      pin: form.pin, nik: form.nik || null, name: form.name, department_id: num(form.department_id),
      site_id: num(form.site_id), contractor_id: num(form.contractor_id), crew_id: num(form.crew_id), is_active: form.is_active, notes: form.notes || '',
    }
    try {
      await api(emp?.id ? `/employees/${emp.id}` : '/employees', { method: emp?.id ? 'PUT' : 'POST', body })
      toast('Karyawan disimpan')
      onSaved()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <Modal
      title={emp?.id ? 'Ubah karyawan' : 'Tambah karyawan'}
      onClose={onClose}
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button><button form="emp-form" className="btn btn-primary">Simpan</button></>}
    >
      <form id="emp-form" className="form-grid" onSubmit={submit}>
        <Field label="PIN di mesin" hint="User ID yang dipakai saat scan."><input value={form.pin} onChange={set('pin')} required maxLength={32} /></Field>
        <Field label="NIK"><input value={form.nik || ''} onChange={set('nik')} maxLength={32} /></Field>
        <Field label="Nama"><input value={form.name} onChange={set('name')} required maxLength={120} /></Field>
        <Field label="Departemen"><MasterSelect items={masters.departments} value={form.department_id} onChange={setV('department_id')} empty="–" /></Field>
        <Field label="Site"><MasterSelect items={masters.sites} value={form.site_id} onChange={setV('site_id')} empty="–" /></Field>
        <Field label="Kontraktor"><MasterSelect items={masters.contractors} value={form.contractor_id} onChange={setV('contractor_id')} empty="–" /></Field>
        <Field label="Kelompok" hint="Jadwal kelompok dipakai bila karyawan tidak punya jadwal sendiri."><MasterSelect items={masters.crews} value={form.crew_id} onChange={setV('crew_id')} empty="–" /></Field>
        <Field label="Catatan"><input value={form.notes || ''} onChange={set('notes')} /></Field>
        <div className="checks"><label className="check"><input type="checkbox" checked={form.is_active} onChange={set('is_active')} /> Aktif</label></div>
        {error && <div className="alert alert-danger span-2">{error}</div>}
      </form>
      {emp?.id && <FingerBackup emp={emp} onChanged={onSaved} />}
    </Modal>
  )
}

const FINGER_NAMES = ['Kelingking kiri', 'Manis kiri', 'Tengah kiri', 'Telunjuk kiri', 'Jempol kiri',
  'Jempol kanan', 'Telunjuk kanan', 'Tengah kanan', 'Manis kanan', 'Kelingking kanan']

function FingerBackup({ emp, onChanged }) {
  const confirm = useConfirm()
  const toast = useToast()
  const { isSuper } = useAuth()
  const { data, reload } = useLoad(() => api(`/fingerprints/employee/${emp.id}`), [emp.id])
  if (!data) return null
  const remove = async () => {
    if (!await confirm({ title: `Hapus ${data.length} cadangan jari?`, text: `${emp.name} · tidak bisa dibatalkan. Data di mesin tidak disentuh.`, action: 'Hapus cadangan', danger: true })) return
    try {
      const r = await api(`/fingerprints/employee/${emp.id}`, { method: 'DELETE' })
      toast(`${r.deleted} cadangan jari dihapus dari server`)
      reload()
      onChanged?.()
    } catch (e) { toast(e.message, 'error') }
  }
  return (
    <div className="finger-backup">
      <h3 className="card-title">Cadangan jari di server</h3>
      {data.length === 0 ? (
        <p className="muted small">Belum ada.</p>
      ) : (
        <>
          <p className="small">
            {data.map((f) => FINGER_NAMES[f.finger_index] || `Jari ${f.finger_index}`).join(', ')}
            <span className="muted"> · diperbarui {fmtDateTime(data.reduce((a, f) => (f.updated_at > a ? f.updated_at : a), ''))}</span>
          </p>
          {isSuper && <button type="button" className="btn btn-ghost btn-sm btn-danger-text" onClick={remove}>Hapus cadangan jari</button>}
        </>
      )}
    </div>
  )
}

function ImportExcel({ onClose, onDone }) {
  const toast = useToast()
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const send = async (dryRun) => {
    const form = new FormData()
    form.append('file', file)
    setBusy(true)
    setError('')
    try {
      const r = await api(`/employees/import-excel?dry_run=${dryRun}`, { method: 'POST', form })
      if (dryRun) setPreview(r)
      else {
        toast(`Impor selesai: ${r.created} baru, ${r.updated} diperbarui`)
        onDone()
      }
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const nm = preview?.new_masters || {}
  const newMasterText = [['departemen', 'Departemen'], ['site', 'Site'], ['kontraktor', 'Kontraktor'], ['kelompok', 'Kelompok']]
    .filter(([k]) => nm[k]?.length).map(([k, l]) => `${l}: ${nm[k].join(', ')}`)

  return (
    <Modal
      title="Impor karyawan dari Excel"
      onClose={onClose}
      wide
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button>
          {preview ? (
            <button type="button" className="btn btn-primary" disabled={busy || preview.created + preview.updated === 0} onClick={() => send(false)}>
              {busy ? 'Mengimpor…' : `Impor ${preview.created + preview.updated} baris`}
            </button>
          ) : (
            <button type="button" className="btn btn-primary" disabled={!file || busy} onClick={() => send(true)}>{busy ? 'Memeriksa…' : 'Periksa file'}</button>
          )}
        </>
      }
    >
      <dl className="kv">
        <dt>Kolom</dt><dd>PIN, NIK, Nama, Departemen, Site, Kontraktor, Kelompok, Aktif</dd>
        <dt>Dicocokkan dengan</dt><dd>PIN</dd>
        <dt>Kolom tidak ada</dt><dd>Data lama tetap</dd>
        <dt>Master baru</dt><dd>Dibuat otomatis</dd>
        <dt>Template</dt><dd><button type="button" className="link-btn" onClick={() => download('/employees/template.xlsx')}>Unduh template Excel</button></dd>
      </dl>
      <input type="file" accept=".xlsx" onChange={(e) => { setFile(e.target.files[0] || null); setPreview(null) }} />
      {error && <div className="alert alert-danger">{error}</div>}
      {preview && (
        <div className="import-preview">
          <div className="stats stats-compact">
            <div className="stat"><span className="stat-label">Baris</span><span className="stat-value">{preview.rows}</span></div>
            <div className="stat"><span className="stat-label">Baru</span><span className="stat-value">{preview.created}</span></div>
            <div className="stat"><span className="stat-label">Diperbarui</span><span className="stat-value">{preview.updated}</span></div>
            <div className="stat"><span className="stat-label">Sama</span><span className="stat-value">{preview.unchanged}</span></div>
            <div className="stat"><span className="stat-label">Error</span><span className={`stat-value ${preview.errors.length ? 'text-danger' : ''}`}>{preview.errors.length}</span></div>
          </div>
          {newMasterText.length > 0 && <div className="alert alert-info">Master baru: {newMasterText.join(' · ')}</div>}
          {preview.errors.length > 0 && (
            <ul className="error-list">
              {preview.errors.slice(0, 50).map((e) => <li key={e.row}>Baris {e.row}: {e.error}</li>)}
            </ul>
          )}
        </div>
      )}
    </Modal>
  )
}

function UnknownPins({ isAdmin, onCreate }) {
  const { data } = useLoad(() => api('/employees/unknown-pins'), [])
  if (!data) return <Loading />
  if (!data.length) return <Empty>Semua PIN di log sudah terdaftar di master karyawan.</Empty>
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>PIN</th><th>Nama di mesin</th><th className="num">Jumlah scan</th><th>Pertama</th><th>Terakhir</th>{isAdmin && <th />}</tr></thead>
        <tbody>
          {data.map((r) => (
            <tr key={r.pin}>
              <td className="mono">{r.pin}</td>
              <td>{r.device_name || <span className="muted">tidak ada di mesin</span>}</td>
              <td className="num">{fmtNum(r.count)}</td>
              <td>{fmtWall(r.first_seen)}</td>
              <td>{fmtWall(r.last_seen)}</td>
              {isAdmin && <td className="num"><button type="button" className="btn btn-ghost btn-sm" onClick={() => onCreate({ pin: r.pin, name: r.device_name || '' })}>Daftarkan</button></td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function Employees() {
  const confirm = useConfirm()
  const { isAdmin } = useAuth()
  const toast = useToast()
  const masters = useMasters()
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') || 'list'
  const [filters, setFilters] = useState({ q: '', site_id: '', department_id: '', contractor_id: '', crew_id: '', active: 'true' })
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState(null)
  const [importing, setImporting] = useState(false)
  const [qInput, setQInput] = useState('')

  useEffect(() => {
    const t = setTimeout(() => setFilters((f) => ({ ...f, q: qInput })), 300)
    return () => clearTimeout(t)
  }, [qInput])
  useEffect(() => setPage(1), [filters])

  const list = useLoad(() => api(`/employees${qs({ ...filters, page, page_size: 50 })}`), [filters, page])
  const setF = (k) => (v) => setFilters((f) => ({ ...f, [k]: v }))

  const importDevice = async () => {
    if (!await confirm({ title: 'Impor karyawan dari mesin?', text: 'User mesin yang PIN-nya belum ada di master akan ditambahkan. Mesin tidak diubah.', action: 'Impor' })) return
    try {
      const r = await api('/employees/import-device', { method: 'POST', body: {} })
      toast(`${r.created} karyawan baru dibuat dari data mesin`)
      list.reload()
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Karyawan</h1>
          <p className="muted">Data karyawan dan PIN di mesin.</p>
        </div>
        <div className="actions">
          <button type="button" className="btn btn-ghost" onClick={() => download(`/employees/export.xlsx${qs(filters)}`)}><Icon name="download" size={16} />Export Excel</button>
          {isAdmin && (
            <>
              <button type="button" className="btn btn-ghost" onClick={importDevice}>Impor dari mesin</button>
              <button type="button" className="btn btn-ghost" onClick={() => setImporting(true)}>Impor Excel</button>
              <button type="button" className="btn btn-primary" onClick={() => setEditing({})}><Icon name="plus" size={16} />Tambah</button>
            </>
          )}
        </div>
      </div>

      <Tabs items={[['list', 'Daftar karyawan'], ['unknown', 'PIN belum di master']]} value={tab} onChange={(k) => setParams(k === 'list' ? {} : { tab: k })} />

      {tab === 'unknown' ? (
        <section className="card"><UnknownPins isAdmin={isAdmin} onCreate={setEditing} /></section>
      ) : (
        <section className="card">
          <div className="filters">
            <SearchInput placeholder="Cari nama / PIN / NIK" value={qInput} onChange={(e) => setQInput(e.target.value)} />
            <MasterSelect items={masters.sites} value={filters.site_id} onChange={setF('site_id')} empty="Semua site" />
            <MasterSelect items={masters.departments} value={filters.department_id} onChange={setF('department_id')} empty="Semua departemen" />
            <MasterSelect items={masters.contractors} value={filters.contractor_id} onChange={setF('contractor_id')} empty="Semua kontraktor" />
            <MasterSelect items={masters.crews} value={filters.crew_id} onChange={setF('crew_id')} empty="Semua kelompok" />
            <select value={filters.active} onChange={(e) => setF('active')(e.target.value)}>
              <option value="true">Aktif</option>
              <option value="false">Nonaktif</option>
              <option value="">Semua status</option>
            </select>
          </div>
          {list.error && <div className="alert alert-danger">{list.error.message}</div>}
          {!list.data ? (
            <Loading />
          ) : list.data.items.length === 0 ? (
            <Empty>
              Tidak ada karyawan.{isAdmin && list.data.total === 0 && !filters.q && ' Coba "Impor dari mesin" untuk mengisi data awal dari user di mesin.'}
            </Empty>
          ) : (
            <>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>PIN</th><th>NIK</th><th>Nama</th><th>Departemen</th><th>Site</th><th>Kontraktor</th><th>Kelompok</th><th className="num" title="Jumlah jari tercadang di server">Jari</th><th>Scan terakhir</th><th>Status</th>{isAdmin && <th />}</tr></thead>
                  <tbody>
                    {list.data.items.map((e) => (
                      <tr key={e.id} className={e.is_active ? '' : 'row-muted'}>
                        <td className="mono">{e.pin}</td>
                        <td className="mono">{e.nik || '–'}</td>
                        <td><Link to={`/log${qs({ q: e.pin })}`} className="strong">{e.name}</Link>{e.devices.length === 0 && <div className="muted small">tidak ada di mesin</div>}</td>
                        <td>{e.department_name || '–'}</td>
                        <td>{e.site_name || '–'}</td>
                        <td>{e.contractor_name || '–'}</td>
                        <td>{e.crew_name || "–"}</td>
                        <td className="num">{e.fp_count ? fmtNum(e.fp_count) : <span className="muted">–</span>}</td>
                        <td>{fmtWall(e.last_punch)}</td>
                        <td>{e.is_active ? <Badge kind="ok">Aktif</Badge> : <Badge>Nonaktif</Badge>}</td>
                        {isAdmin && <td className="num"><button type="button" className="btn btn-quiet btn-sm" onClick={() => setEditing(e)}>Ubah</button></td>}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pager page={page} pageSize={50} total={list.data.total} onPage={setPage} />
            </>
          )}
        </section>
      )}

      {editing && <EmployeeForm emp={editing} masters={masters} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); list.reload() }} />}
      {importing && <ImportExcel onClose={() => setImporting(false)} onDone={() => { setImporting(false); list.reload() }} />}
    </div>
  )
}
