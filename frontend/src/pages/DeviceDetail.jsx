import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../App.jsx'
import Icon from '../components/icons.jsx'
import { Badge, Empty, Loading, SearchInput, StatusDot, fmtAgo, fmtDateTime, fmtNum, fmtWall, useConfirm, useLoad, useToast } from '../components/ui.jsx'
import { DeviceForm, VENDORS } from './Devices.jsx'
import { PullStatus } from './Dashboard.jsx'

function useJob(onDone) {
  const [job, setJob] = useState(null)
  const timer = useRef(null)
  useEffect(() => () => clearTimeout(timer.current), [])
  const track = (j) => {
    setJob(j)
    if (j.status === 'pending' || j.status === 'running') {
      timer.current = setTimeout(() => api(`/jobs/${j.id}`).then(track).catch(() => setJob(null)), 1500)
    } else {
      onDone(j)
    }
  }
  return [job, track]
}

export default function DeviceDetail() {
  const { id } = useParams()
  const { isAdmin, isSuper } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const confirm = useConfirm()
  const device = useLoad(() => api(`/devices/${id}`), [id])
  const pulls = useLoad(() => api(`/devices/${id}/pulls?limit=30`), [id])
  const users = useLoad(() => api(`/devices/${id}/users`), [id])
  const fp = useLoad(() => api(`/fingerprints/summary`), [id])
  const [editing, setEditing] = useState(false)
  const [userFilter, setUserFilter] = useState('')

  const refreshAll = () => { device.reload(); pulls.reload(); users.reload(); fp.reload() }
  const [job, track] = useJob((j) => {
    if (j.status === 'done') {
      const r = j.result || {}
      toast(j.kind === "pull" ? `Tarik log selesai: ${fmtNum(r.inserted)} log baru dari ${fmtNum(r.fetched)}`
        : j.kind === "fingerprints" ? `Data jari: ${fmtNum(r.baru)} baru, ${fmtNum(r.berubah)} berubah, ${fmtNum(r.sama)} sama`
        : "Mesin online, data diperbarui")
    } else {
      toast(`Gagal: ${j.error}`, 'error')
    }
    refreshAll()
  })

  const run = (kind) => api(`/devices/${id}/${kind}`, { method: 'POST' }).then(track).catch((e) => toast(e.message, 'error'))
  const busy = job && (job.status === 'pending' || job.status === 'running')

  const remove = async () => {
    if (!await confirm({ title: 'Hapus mesin dari aplikasi?', text: 'Hanya data di aplikasi. Mesin tidak disentuh.', action: 'Hapus mesin', danger: true })) return
    try {
      await api(`/devices/${id}`, { method: 'DELETE' })
      toast('Mesin dihapus dari aplikasi')
      navigate('/mesin')
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  if (device.error) return <div className="page"><div className="alert alert-danger">{device.error.message}</div></div>
  const d = device.data
  if (!d) return <div className="page"><section className="card"><Loading rows={8} /></section></div>

  const hik = d.vendor === 'hikvision'
  const filteredUsers = (users.data || []).filter((u) => {
    const q = userFilter.trim().toLowerCase()
    return !q || u.pin.includes(q) || u.name.toLowerCase().includes(q)
  })

  return (
    <div className="page">
      <Link to="/mesin" className="back"><Icon name="left" size={16} />Mesin Absen</Link>
      <div className="page-head">
        <div>
          <h1>{d.name} <StatusDot online={d.online} /></h1>
          <p className="muted">{VENDORS[d.vendor]} · {d.ip}:{d.port}{d.use_https && ' (HTTPS)'} · {d.site_name || 'tanpa site'} · zona {d.timezone}{!d.is_active && ' · nonaktif'}</p>
        </div>
        {isAdmin && (
          <div className="actions">
            {isSuper && <button type="button" className="btn btn-ghost" onClick={() => setEditing(true)}>Ubah</button>}
            <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => run('check')}>Cek koneksi</button>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => run('pull')}>
              {busy ? (job.kind === 'pull' ? 'Menarik log…' : 'Mengecek…') : 'Tarik log sekarang'}
            </button>
          </div>
        )}
      </div>

      {d.last_error && d.online === false && <div className="alert alert-danger">{d.login_rejected ? 'Login ditolak' : 'Gagal terhubung'}: {d.last_error}</div>}

      <div className="grid-2">
        <section className="card">
          <div className="card-head"><h2>Info mesin</h2><span className="muted small">dicek {fmtAgo(d.last_check_at)}</span></div>
          <dl className="kv">
            <dt>Nama di mesin</dt><dd>{d.device_name || '–'}</dd>
            <dt>Serial number</dt><dd>{d.serial_number || '–'}</dd>
            <dt>Firmware</dt><dd>{d.firmware || '–'}</dd>
            <dt>Platform</dt><dd>{d.platform || '–'}</dd>
            <dt>MAC</dt><dd>{d.mac || '–'}</dd>
            <dt>Jam mesin</dt>
            <dd>
              {fmtWall(d.device_time)}
              {d.time_offset_seconds !== null && (
                <span className={`small ${Math.abs(d.time_offset_seconds) > 120 ? 'text-warn' : 'muted'}`}>
                  {' '}(selisih {d.time_offset_seconds > 0 ? '+' : ''}{d.time_offset_seconds} dtk)
                </span>
              )}
            </dd>
            <dt>User</dt><dd>{fmtNum(d.user_count)}{d.user_cap !== null && ` / ${fmtNum(d.user_cap)}`} · admin {fmtNum(d.admin_count)}</dd>
            {hik && <><dt>Wajah</dt><dd>{fmtNum(d.face_count)}</dd></>}
            <dt>Sidik jari</dt><dd>{fmtNum(d.finger_count)}{d.finger_cap !== null && ` / ${fmtNum(d.finger_cap)}`}</dd>
            <dt>{hik ? 'Event di mesin' : 'Log di mesin'}</dt><dd>{fmtNum(d.record_count)}{d.record_cap !== null && ` / ${fmtNum(d.record_cap)}`}</dd>
            <dt>Tarik terakhir</dt><dd>{fmtDateTime(d.last_pull_at)}</dd>
          </dl>
        </section>

        <section className="card">
          <div className="card-head"><h2>Audit keamanan</h2><span className="muted small">hanya membaca</span></div>
          {d.online === null ? (
            <Empty>Belum ada data. Jalankan cek koneksi.</Empty>
          ) : d.security_flags.length === 0 ? (
            <div className="alert alert-ok">Tidak ada temuan.</div>
          ) : (
            <ul className="flags">
              {d.security_flags.map((f) => (
                <li key={f.code} className={`flag flag-${f.level}`}><Icon name={f.level === 'info' ? 'info' : 'alert'} size={17} />{f.text}</li>
              ))}
            </ul>
          )}
          <dl className="kv">
            <dt>Perbaikan</dt><dd>{hik ? 'Langsung di halaman web mesin' : 'Langsung di menu mesin'}</dd>
            <dt>Batas jaringan</dt><dd>Port {d.port} hanya untuk server aplikasi (ACL)</dd>
          </dl>
        </section>
      </div>

      {!hik && <FingerprintCard fp={fp.data} deviceId={Number(id)} isAdmin={isSuper} busy={busy} onRun={() => run("fingerprints/pull")} />}

      <section className="card">
        <div className="card-head"><h2>Riwayat tarik log</h2></div>
        {!pulls.data?.length ? (
          <Empty>Belum ada tarikan.</Empty>
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Mulai</th><th>Pemicu</th><th>Status</th><th className="num">Log di mesin</th><th className="num">Dibaca</th><th className="num">Baru</th><th>Keterangan</th></tr></thead>
              <tbody>
                {pulls.data.map((p) => (
                  <tr key={p.id}>
                    <td>{fmtDateTime(p.started_at)}</td>
                    <td>{p.trigger === 'manual' ? 'Manual' : 'Terjadwal'}</td>
                    <td><PullStatus status={p.status} error={p.error} /></td>
                    <td className="num">{fmtNum(p.records_on_device)}</td>
                    <td className="num">{fmtNum(p.fetched)}</td>
                    <td className="num">{fmtNum(p.inserted)}</td>
                    <td className="small muted cell-wrap">{p.error || (p.status === 'skipped' ? 'Jumlah log di mesin tidak berubah' : '')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card">
        <div className="card-head">
          <h2>User di mesin <span className="muted">({fmtNum(users.data?.length)})</span></h2>
          <SearchInput placeholder="Cari PIN / nama" value={userFilter} onChange={(e) => setUserFilter(e.target.value)} />
        </div>
        {!users.data?.length ? (
          <Empty>Belum ada data user. Jalankan cek koneksi.</Empty>
        ) : (
          <div className="table-wrap table-scroll">
            <table>
              <thead><tr>{!hik && <th className="num">UID</th>}<th>PIN</th><th>Nama di mesin</th><th>Hak</th>{!hik && <><th>Password mesin</th><th>Kartu</th></>}</tr></thead>
              <tbody>
                {filteredUsers.map((u) => (
                  <tr key={u.pin}>
                    {!hik && <td className="num">{u.uid}</td>}
                    <td className="mono">{u.pin}</td>
                    <td>{u.name || '–'}</td>
                    <td>{u.is_admin ? <Badge kind="info">Admin</Badge> : 'User'}</td>
                    {!hik && <td>{u.has_password ? 'Ada' : '–'}</td>}
                    {!hik && <td className="mono">{u.card && u.card !== '0' ? u.card : '–'}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {isSuper && (
        <div className="danger-zone">
          <button type="button" className="btn btn-ghost btn-danger-text" onClick={remove}>Hapus mesin dari aplikasi</button>
          <span className="muted small">Hanya bila belum ada log tersimpan.</span>
        </div>
      )}

      {editing && <DeviceForm device={d} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); refreshAll() }} />}
    </div>
  )
}

function FingerprintCard({ fp, deviceId, isAdmin, busy, onRun }) {
  if (!fp) return null
  const dev = fp.devices.find((x) => x.id === deviceId) || {}
  return (
    <section className="card">
      <div className="card-head">
        <h2>Cadangan data jari di server</h2>
        {isAdmin && (
          <button type="button" className="btn btn-ghost btn-sm" disabled={!fp.enabled || busy} onClick={onRun}
            title={fp.enabled ? 'Baca data jari dari mesin (mesin tidak diubah)' : fp.disabled_reason}>
            Tarik data jari
          </button>
        )}
      </div>
      {!fp.enabled ? (
        <div className="alert alert-info">{fp.disabled_reason}</div>
      ) : (
        <dl className="kv">
          <dt>Tarik terakhir</dt><dd>{dev.last_fp_sync_at ? fmtDateTime(dev.last_fp_sync_at) : 'belum pernah'}</dd>
          <dt>Jari di mesin saat itu</dt><dd>{fmtNum(dev.last_fp_count)}</dd>
          {dev.last_fp_error && (<><dt>Error terakhir</dt><dd className="text-danger">{dev.last_fp_error}</dd></>)}
        </dl>
      )}
      <dl className="kv">
        <dt>Template di server</dt><dd>{fmtNum(fp.templates)} jari, {fmtNum(fp.employees_with_backup)} karyawan</dd>
        <dt>Karyawan aktif tanpa cadangan</dt><dd>{fmtNum(fp.active_without_backup)} dari {fmtNum(fp.active_employees)}</dd>
        <dt>Penyimpanan</dt><dd>Terenkripsi, tidak bisa diunduh</dd>
        <dt>Pemulihan ke mesin</dt><dd>Belum aktif</dd>
      </dl>
    </section>
  )
}
