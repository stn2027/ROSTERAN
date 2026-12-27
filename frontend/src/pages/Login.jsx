import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../App.jsx'
import AuthShell from '../components/AuthShell.jsx'
import PasswordInput from '../components/PasswordInput.jsx'
import { Field } from '../components/ui.jsx'

export default function Login() {
  const { setUser } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const u = await api('/auth/login', { method: 'POST', body: form })
      setUser(u)
      navigate(location.state?.from || '/', { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell>
      <form className="auth-form" onSubmit={submit}>
        <div>
          <h1>Masuk</h1>
          <p className="muted">Jadwal shift dan kehadiran karyawan</p>
        </div>
        <Field label="Username atau email">
          <input type="text" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })}
            autoComplete="username" autoCapitalize="none" spellCheck={false} autoFocus required />
        </Field>
        <Field label="Password">
          <PasswordInput value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} autoComplete="current-password" required />
        </Field>
        {error && <div className="alert alert-danger" role="alert">{error}</div>}
        <button className="btn btn-primary btn-lg btn-block" disabled={busy}>{busy ? 'Memproses…' : 'Masuk'}</button>
      </form>
    </AuthShell>
  )
}
