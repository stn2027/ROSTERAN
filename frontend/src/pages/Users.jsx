import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../App.jsx'
import PasswordInput from '../components/PasswordInput.jsx'
import Icon from '../components/icons.jsx'
import { Badge, Field, Loading, Modal, fmtDateTime, useConfirm, useLoad, useToast } from '../components/ui.jsx'
import { ROLES, roleLabel } from '../roles.js'

function UserForm({ item, onClose, onSaved }) {
  const toast = useToast()
  const isNew = !item?.id
  const [form, setForm] = useState(isNew ? { email: '', full_name: '', role: 'viewer', password: '', is_active: true } : item)
  const [error, setError] = useState('')
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    try {
      if (isNew) {
        await api('/users', { method: 'POST', body: { email: form.email, full_name: form.full_name, role: form.role, password: form.password } })
      } else {
        await api(`/users/${item.id}`, { method: 'PUT', body: { full_name: form.full_name, role: form.role, is_active: form.is_active } })
      }
      toast('Pengguna disimpan')
      onSaved()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <Modal title={isNew ? 'Tambah pengguna' : `Ubah ${item.email}`} onClose={onClose}
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button><button form="user-form" className="btn btn-primary">Simpan</button></>}>
      <form id="user-form" className="form-stack" onSubmit={submit} autoComplete="off">
        {isNew && <Field label="Email" hint="Dipakai untuk login."><input type="email" value={form.email} onChange={set('email')} required maxLength={254} autoComplete="off" /></Field>}
        <Field label="Nama lengkap"><input value={form.full_name} onChange={set('full_name')} maxLength={120} /></Field>
        <Field label="Role" hint={ROLES.find((r) => r.value === form.role)?.hint}>
          <select value={form.role} onChange={set('role')}>
            {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
          </select>
        </Field>
        {isNew && <Field label="Password sementara" hint="Minimal 6 karakter. Pengguna wajib menggantinya saat login pertama."><PasswordInput value={form.password} onChange={set('password')} required minLength={6} autoComplete="new-password" /></Field>}
        {!isNew && <label className="check"><input type="checkbox" checked={form.is_active} onChange={set('is_active')} /> Aktif</label>}
        {error && <div className="alert alert-danger">{error}</div>}
      </form>
    </Modal>
  )
}

function ResetForm({ item, onClose }) {
  const toast = useToast()
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    try {
      await api(`/users/${item.id}/reset-password`, { method: 'POST', body: { password } })
      toast(`Password ${item.email} direset. Wajib diganti saat login berikutnya.`)
      onClose()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <Modal title={`Reset password ${item.email}`} onClose={onClose}
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button><button form="reset-form" className="btn btn-primary">Reset</button></>}>
      <form id="reset-form" className="form-stack" onSubmit={submit} autoComplete="off">
        <Field label="Password baru" hint="Minimal 6 karakter. Semua sesi pengguna ini dikeluarkan dan ia wajib menggantinya saat login.">
          <PasswordInput value={password} onChange={(e) => setPassword(e.target.value)} required minLength={6} autoComplete="new-password" />
        </Field>
        {error && <div className="alert alert-danger">{error}</div>}
      </form>
    </Modal>
  )
}

export default function Users() {
  const { user, setUser } = useAuth()
  const navigate = useNavigate()
  const toast = useToast()
  const confirm = useConfirm()
  const list = useLoad(() => api('/users'), [])
  const impersonate = async (u) => {
    if (!await confirm({ title: `Masuk sebagai ${u.full_name || u.email}?`, text: 'Tampilan dan hak akses mengikuti pengguna ini, paling lama 2 jam.', action: 'Masuk sebagai' })) return
    try {
      setUser(await api(`/auth/impersonate/${u.id}`, { method: 'POST' }))
      navigate('/')
    } catch (e) { toast(e.message, 'error') }
  }
  const [editing, setEditing] = useState(null)
  const [resetting, setResetting] = useState(null)

  return (
    <div className="page">
      <div className="page-head">
        <div><h1>Pengguna</h1><p className="muted">Akun yang bisa masuk ke ROSTERAN.</p></div>
        <button type="button" className="btn btn-primary" onClick={() => setEditing({})}><Icon name="plus" size={16} />Tambah pengguna</button>
      </div>
      <section className="card">
        {!list.data ? <Loading /> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Username / email</th><th>Nama</th><th>Role</th><th>Status</th><th>Login terakhir</th><th /></tr></thead>
              <tbody>
                {list.data.map((u) => (
                  <tr key={u.id} className={u.is_active ? '' : 'row-muted'}>
                    <td className="mono">{u.email}{u.id === user.id && <span className="muted small"> (Anda)</span>}</td>
                    <td>{u.full_name || '–'}</td>
                    <td>{u.role === 'viewer' ? roleLabel(u.role) : <Badge kind={u.role === 'superadmin' ? 'ok' : 'info'}>{roleLabel(u.role)}</Badge>}</td>
                    <td>{u.is_active ? <Badge kind="ok">Aktif</Badge> : <Badge>Nonaktif</Badge>}{u.must_change_password && <div className="muted small">belum ganti password</div>}</td>
                    <td>{fmtDateTime(u.last_login_at)}</td>
                    <td className="num nowrap">
                      <button type="button" className="btn btn-quiet btn-sm" onClick={() => setEditing(u)}>Ubah</button>
                      {u.id !== user.id && <button type="button" className="btn btn-quiet btn-sm" onClick={() => setResetting(u)}>Reset password</button>}
                      {u.id !== user.id && u.is_active && !user.impersonator && <button type="button" className="btn btn-quiet btn-sm" onClick={() => impersonate(u)}>Masuk sebagai</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {editing && <UserForm item={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); list.reload() }} />}
      {resetting && <ResetForm item={resetting} onClose={() => setResetting(null)} />}
    </div>
  )
}
