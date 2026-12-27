import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { Field, Loading, useLoad, useToast } from '../components/ui.jsx'

export default function Settings() {
  const toast = useToast()
  const { data, error: loadError, reload } = useLoad(() => api('/settings'), [])
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { if (data) setForm(data.values) }, [data])

  if (loadError) return <div className="page"><div className="alert alert-danger">{loadError.message}</div></div>
  if (!data || !form) return <div className="page"><Loading /></div>

  const groups = []
  for (const p of data.params) {
    let g = groups.find((x) => x.name === p.group)
    if (!g) groups.push((g = { name: p.group, params: [] }))
    g.params.push(p)
  }
  const dirty = data.params.some((p) => form[p.key] !== data.values[p.key])

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      const body = {}
      for (const p of data.params) if (form[p.key] !== data.values[p.key]) body[p.key] = form[p.key]
      await api('/settings', { method: 'PUT', body })
      toast('Pengaturan disimpan')
      await reload()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page page-narrow">
      <div className="page-head">
        <div>
          <h1>Pengaturan</h1>
          <p className="muted">Nilai bawaan untuk semua mesin dan shift baru.</p>
        </div>
      </div>
      <form onSubmit={submit}>
        {groups.map((g) => (
          <section key={g.name} className="card form-card settings-group">
            <h2>{g.name}</h2>
            <div className="form-grid">
              {g.params.map((p) => (
                <Field key={p.key} label={`${p.label} (${p.unit})`}
                  hint={[p.hint, `Rentang ${p.min}–${p.max}, bawaan ${p.default}.`].filter(Boolean).join(' ')}>
                  <input type="number" min={p.min} max={p.max} step={1} required value={form[p.key]}
                    onChange={(e) => setForm({ ...form, [p.key]: e.target.value === '' ? '' : Number(e.target.value) })} />
                </Field>
              ))}
            </div>
          </section>
        ))}
        {error && <div className="alert alert-danger">{error}</div>}
        <div className="form-actions">
          <button type="button" className="btn btn-ghost" disabled={!dirty || busy} onClick={() => setForm(data.values)}>Batal</button>
          <button className="btn btn-primary" disabled={!dirty || busy}>{busy ? 'Menyimpan…' : 'Simpan'}</button>
        </div>
      </form>
    </div>
  )
}
