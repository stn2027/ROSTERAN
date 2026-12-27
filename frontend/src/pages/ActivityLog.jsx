import { useState } from 'react'
import { api, qs } from '../api.js'
import { Empty, Loading, Pager, SearchInput, fmtDateTime, useLoad } from '../components/ui.jsx'

const LABELS = {
  login: 'Login',
  login_failed: 'Login gagal',
  logout: 'Logout',
  change_password: 'Ganti password',
  export: 'Unduh Excel',
  user_create: 'Tambah pengguna',
  user_update: 'Ubah pengguna',
  user_reset_password: 'Reset password pengguna',
  'settings.update': 'Ubah pengaturan',
  'status_codes.update': 'Ubah kode status',
  device_create: 'Tambah mesin',
  device_update: 'Ubah mesin',
  device_delete: 'Hapus mesin',
  device_pull_request: 'Tarik log manual',
  'fingerprint.sync': 'Tarik data jari',
  'fingerprint.pull_request': 'Minta tarik data jari',
  'fingerprint.delete': 'Hapus cadangan jari',
  employee_create: 'Tambah karyawan',
  employee_update: 'Ubah karyawan',
  employee_import_device: 'Impor karyawan dari mesin',
  employee_import_excel: 'Impor karyawan dari Excel',
  shift_create: 'Tambah shift',
  shift_update: 'Ubah shift',
  shift_delete: 'Hapus shift',
  pattern_create: 'Tambah pola rotasi',
  pattern_update: 'Ubah pola rotasi',
  pattern_delete: 'Hapus pola rotasi',
  assignment_create: 'Tugaskan pola',
  assignment_update: 'Ubah penugasan',
  assignment_delete: 'Hapus penugasan',
  override_set: 'Ubah jadwal harian',
  holiday_create: 'Tambah hari libur',
  holiday_delete: 'Hapus hari libur',
  impersonate_start: 'Mulai masuk sebagai pengguna lain',
  impersonate_stop: 'Selesai masuk sebagai pengguna lain',
  override_sheet: 'Ubah lembar jadwal kerja',
  absence_create: 'Catat SIA',
  absence_update: 'Ubah SIA',
  absence_delete: 'Hapus SIA',
  roster_seed_defaults: 'Buat shift contoh',
  sites_create: 'Tambah site', sites_update: 'Ubah site', sites_delete: 'Hapus site',
  departments_create: 'Tambah departemen', departments_update: 'Ubah departemen', departments_delete: 'Hapus departemen',
  contractors_create: 'Tambah kontraktor', contractors_update: 'Ubah kontraktor', contractors_delete: 'Hapus kontraktor',
  crews_create: 'Tambah kelompok', crews_update: 'Ubah kelompok', crews_delete: 'Hapus kelompok',
}
const label = (a) => LABELS[a] || a
const WARN = new Set(['login_failed', 'user_reset_password', 'fingerprint.delete', 'device_delete', 'export'])

function Detail({ a }) {
  if (!a.detail) return null
  const text = JSON.stringify(a.detail)
  return <span title={text}>{text.length > 160 ? `${text.slice(0, 160)}…` : text}</span>
}

export default function ActivityLog() {
  const [f, setF] = useState({ q: '', action: '', date_from: '', date_to: '' })
  const [page, setPage] = useState(1)
  const params = { ...f, page, page_size: 50 }
  const { data, error } = useLoad(() => api(`/users/activity${qs(params)}`), [JSON.stringify(params)])
  const set = (k) => (e) => { setPage(1); setF({ ...f, [k]: e.target.value }) }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Log Aktivitas</h1>
          <p className="muted">Siapa mengubah apa, kapan, dan dari mana.</p>
        </div>
      </div>
      <section className="card">
        <div className="filters">
          <SearchInput placeholder="Cari pengguna / IP" value={f.q} onChange={set('q')} />
          <select value={f.action} onChange={set('action')} aria-label="Jenis aktivitas">
            <option value="">Semua aktivitas</option>
            {(data?.actions || []).map((a) => <option key={a} value={a}>{label(a)}</option>)}
          </select>
          <input type="date" value={f.date_from} onChange={set('date_from')} aria-label="Dari tanggal" />
          <input type="date" value={f.date_to} min={f.date_from || undefined} onChange={set('date_to')} aria-label="Sampai tanggal" />
        </div>
        {error ? <div className="alert alert-danger">{error.message}</div>
          : !data ? <Loading />
          : data.items.length === 0 ? <Empty>Tidak ada aktivitas untuk filter ini.</Empty> : (
            <>
              <div className="table-wrap">
                <table className="activity-table">
                  <thead><tr><th>Waktu</th><th>Pengguna</th><th>IP</th><th>Aktivitas</th><th>Objek</th><th>Detail</th></tr></thead>
                  <tbody>
                    {data.items.map((a) => (
                      <tr key={a.id}>
                        <td className="nowrap">{fmtDateTime(a.at)}</td>
                        <td className="mono">{a.actor || <span className="muted">sistem</span>}</td>
                        <td className="mono small">{a.ip || '–'}</td>
                        <td className={WARN.has(a.action) ? 'strong' : ''}>{label(a.action)}</td>
                        <td>{a.entity ? `${a.entity}${a.entity_id ? ` #${a.entity_id}` : ''}` : '–'}</td>
                        <td className="small muted mono activity-detail"><Detail a={a} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pager page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
            </>
          )}
      </section>
    </div>
  )
}
