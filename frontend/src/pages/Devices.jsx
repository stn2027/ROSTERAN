import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../App.jsx'
import PasswordInput from '../components/PasswordInput.jsx'
import Icon from '../components/icons.jsx'
import { Badge, Empty, Field, Loading, Modal, StatusDot, fmtAgo, fmtNum, useLoad, useToast } from '../components/ui.jsx'

const TZ = ['Asia/Jakarta', 'Asia/Makassar', 'Asia/Jayapura']

export const VENDORS = { zk: 'ZKTeco / Solution', hikvision: 'Hikvision' }
const DEFAULT_PORTS = [4370, 80, 443]
const defaultPort = (vendor, https) => (vendor === 'zk' ? 4370 : https ? 443 : 80)

export function DeviceForm({ device, onClose, onSaved }) {
  const toast = useToast()
  const sites = useLoad(() => api('/masters/sites'), [])
  const [form, setForm] = useState(
    device
      ? { ...device, comm_key: '', site_id: device.site_id ?? '' }
      : { name: '', vendor: 'zk', site_id: '', ip: '', port: 4370, comm_key: '0', username: '', use_https: false, force_udp: false, timezone: 'Asia/Jakarta', is_active: true, notes: '' },
  )
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  const hik = form.vendor === 'hikvision'
  const newVendor = !device || device.vendor !== form.vendor
  // Port mengikuti merek dan HTTPS selama masih port bawaan
  const setLink = (patch) => {
    const next = { ...form, ...patch }
    if (DEFAULT_PORTS.includes(Number(form.port))) next.port = defaultPort(next.vendor, next.use_https)
    if (patch.vendor && patch.vendor !== form.vendor) next.comm_key = patch.vendor === 'zk' && !device ? '0' : ''
    setForm(next)
  }

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    const body = {
      name: form.name, vendor: form.vendor, username: form.username || '', use_https: form.use_https, site_id: form.site_id ? Number(form.site_id) : null, ip: form.ip, port: Number(form.port),
      comm_key: form.comm_key === '' ? null : form.comm_key, force_udp: form.force_udp, timezone: form.timezone,
      is_active: form.is_active, notes: form.notes || '',
    }
    try {
      const r = device
        ? await api(`/devices/${device.id}`, { method: 'PUT', body })
        : await api('/devices', { method: 'POST', body })
      toast(device ? 'Mesin disimpan' : 'Mesin ditambahkan. Cek koneksi berjalan di latar belakang.')
      onSaved(r)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      title={device ? 'Ubah mesin' : 'Tambah mesin'}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button>
          <button type="submit" form="device-form" className="btn btn-primary" disabled={busy}>{busy ? 'Menyimpan…' : 'Simpan'}</button>
        </>
      }
    >
      <form id="device-form" className="form-grid" onSubmit={submit}>
        <div className="field span-2">
          <span className="field-label">Merek</span>
          <div className="seg" role="group" aria-label="Merek mesin">
            {Object.entries(VENDORS).map(([k, label]) => (
              <button key={k} type="button" aria-pressed={form.vendor === k} className={form.vendor === k ? 'active' : ''} onClick={() => setLink({ vendor: k })}>{label}</button>
            ))}
          </div>
        </div>
        <Field label="Nama mesin"><input value={form.name} onChange={set('name')} required maxLength={100} /></Field>
        <Field label="Site">
          <select value={form.site_id} onChange={set('site_id')}>
            <option value="">– Tanpa site –</option>
            {(sites.data || []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </Field>
        <Field label="IP"><input value={form.ip} onChange={set('ip')} required placeholder="192.168.1.20" inputMode="decimal" /></Field>
        <Field label="Port"><input type="number" value={form.port} onChange={set('port')} min={1} max={65535} required /></Field>
        {hik ? (
          <>
            <Field label="Username mesin"><input value={form.username} onChange={set('username')} required maxLength={32} autoComplete="off" placeholder="admin" /></Field>
            <Field label="Password mesin" hint={newVendor ? 'Akun yang sama dengan halaman web mesin.' : 'Kosongkan bila tidak diubah.'}>
              <PasswordInput value={form.comm_key} onChange={set('comm_key')} required={newVendor} maxLength={64} autoComplete="new-password" />
            </Field>
          </>
        ) : (
          <Field label="Comm Key" hint={newVendor ? 'Default mesin ZK: 0' : 'Kosongkan bila tidak diubah.'}>
            <PasswordInput value={form.comm_key} onChange={set('comm_key')} required={newVendor} inputMode="numeric" pattern="[0-9]*" autoComplete="new-password" />
          </Field>
        )}
        <Field label="Zona waktu mesin">
          <select value={form.timezone} onChange={set('timezone')}>
            {TZ.map((t) => <option key={t}>{t}</option>)}
          </select>
        </Field>
        <Field label="Catatan"><input value={form.notes} onChange={set('notes')} /></Field>
        <div className="checks">
          <label className="check"><input type="checkbox" checked={form.is_active} onChange={set('is_active')} /> Aktif (ditarik otomatis)</label>
          {hik
            ? <label className="check"><input type="checkbox" checked={form.use_https} onChange={(e) => setLink({ use_https: e.target.checked })} /> HTTPS</label>
            : <label className="check"><input type="checkbox" checked={form.force_udp} onChange={set('force_udp')} /> Paksa UDP</label>}
        </div>
        {error && <div className="alert alert-danger span-2">{error}</div>}
      </form>
    </Modal>
  )
}

export default function Devices() {
  const { isSuper } = useAuth()
  const { data, error, reload } = useLoad(() => api('/devices'), [])
  const [editing, setEditing] = useState(null)

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Mesin Absen</h1>
          <p className="muted">Baca saja: jam, user, dan log di mesin tidak diubah.</p>
        </div>
        {isSuper && <button type="button" className="btn btn-primary" onClick={() => setEditing({})}><Icon name="plus" size={16} />Tambah mesin</button>}
      </div>
      {error && <div className="alert alert-danger">{error.message}</div>}
      <section className="card">
        {!data ? (
          <Loading />
        ) : data.length === 0 ? (
          <Empty>Belum ada mesin terdaftar.</Empty>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Mesin</th><th>Site</th><th>Status</th><th>SN / Firmware</th><th className="num">User</th><th className="num">Log di mesin</th><th>Tarik terakhir</th><th>Keamanan</th></tr>
              </thead>
              <tbody>
                {data.map((d) => (
                  <tr key={d.id} className={d.is_active ? '' : 'row-muted'}>
                    <td>
                      <Link to={`/mesin/${d.id}`} className="strong">{d.name}</Link>
                      <div className="muted small">{VENDORS[d.vendor]} · {d.ip}:{d.port}{!d.is_active && ' · nonaktif'}</div>
                    </td>
                    <td>{d.site_name || '–'}</td>
                    <td><StatusDot online={d.online} /></td>
                    <td><div>{d.serial_number || '–'}</div><div className="muted small">{d.firmware || ''}</div></td>
                    <td className="num">{fmtNum(d.user_count)}</td>
                    <td className="num">{fmtNum(d.record_count)}</td>
                    <td>{fmtAgo(d.last_pull_at)}</td>
                    <td>
                      {d.security_flags.filter((f) => f.level !== 'info').length === 0 ? (
                        d.online === null ? '–' : <Badge kind="ok">Aman</Badge>
                      ) : (
                        <Badge kind={d.security_flags.some((f) => f.level === 'danger') ? 'danger' : 'warn'}>
                          {d.security_flags.filter((f) => f.level !== 'info').length} temuan
                        </Badge>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {editing && (
        <DeviceForm
          device={editing.id ? editing : null}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); reload() }}
        />
      )}
    </div>
  )
}
