import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../App.jsx'
import PasswordInput from '../components/PasswordInput.jsx'
import { Field } from '../components/ui.jsx'

const EMPTY = { old_password: '', new_password: '', confirm_password: '' }

export default function ChangePassword({ forced = false }) {
  const { refresh, logout } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const clientError = () => {
    if (form.new_password.length < 6) return 'Password baru minimal 6 karakter'
    if (form.new_password !== form.confirm_password) return 'Ulangi password baru tidak sama'
    if (form.new_password === form.old_password) return 'Password baru harus berbeda dari password lama'
    return ''
  }

  const submit = async (e) => {
    e.preventDefault()
    setSuccess('')
    const ce = clientError()
    if (ce) return setError(ce)
    setError('')
    setBusy(true)
    try {
      const r = await api('/auth/change-password', { method: 'POST', body: form })
      setSuccess(r.message)
      setForm(EMPTY)
      if (forced) {
        await refresh()
        navigate('/', { replace: true })
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const fields = (
    <>
      <Field label="Password lama">
        <PasswordInput value={form.old_password} onChange={set('old_password')} autoComplete="current-password" required />
      </Field>
      <Field label="Password baru" hint="Minimal 6 karakter, berbeda dari password lama.">
        <PasswordInput value={form.new_password} onChange={set('new_password')} autoComplete="new-password" required />
      </Field>
      <Field label="Ulangi password baru">
        <PasswordInput value={form.confirm_password} onChange={set('confirm_password')} autoComplete="new-password" required />
      </Field>
      {error && <div className="alert alert-danger" role="alert">{error}</div>}
      {success && <div className="alert alert-ok" role="status">{success}</div>}
    </>
  )

  if (forced) {
    return (
      <form className="auth-form" onSubmit={submit}>
        <div>
          <h1>Ganti password</h1>
          <p className="muted">Password sementara wajib diganti sebelum mulai.</p>
        </div>
        {fields}
        <button className="btn btn-primary btn-lg btn-block" disabled={busy}>{busy ? 'Menyimpan…' : 'Simpan dan lanjutkan'}</button>
        <button type="button" className="btn btn-ghost btn-lg btn-block" onClick={logout}>Keluar</button>
      </form>
    )
  }

  return (
    <div className="page page-form">
      <div className="page-head">
        <div>
          <h1>Ganti Password</h1>
          <p className="muted">Sesi di perangkat lain otomatis dikeluarkan.</p>
        </div>
      </div>
      <form className="card form-card" onSubmit={submit}>
        {fields}
        <div className="form-actions">
          <button className="btn btn-primary" disabled={busy}>{busy ? 'Menyimpan…' : 'Simpan password baru'}</button>
        </div>
      </form>
    </div>
  )
}
