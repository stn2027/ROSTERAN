import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { STATUS_CLASS } from '../components/PersonDays.jsx'
import { Field, Loading, useLoad, useToast } from '../components/ui.jsx'

const same = (a, b) => a.code.trim().toUpperCase() === b.code && a.label.trim() === b.label

function StatusCodes() {
  const toast = useToast()
  const { data, error: loadError, reload } = useLoad(() => api('/settings/status-codes'), [])
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const initial = () => Object.fromEntries(data.items.map((i) => [i.status, { code: i.code, label: i.label }]))
  useEffect(() => { if (data) setForm(initial()) }, [data])

  if (loadError) return <div className="alert alert-danger">{loadError.message}</div>
  if (!data || !form) return <Loading />

  const dirty = data.items.some((i) => !same(form[i.status], i))
  const isDefault = data.items.every((i) => same(form[i.status], { code: i.default_code, label: i.default_label }))
  const counts = {}
  for (const i of data.items) { const c = form[i.status].code.trim().toUpperCase(); counts[c] = (counts[c] || 0) + 1 }
  const isDup = (s) => { const c = form[s].code.trim().toUpperCase(); return c !== '' && counts[c] > 1 }
  const hasDup = data.items.some((i) => isDup(i.status))
  const set = (status, key) => (e) => setForm({ ...form, [status]: { ...form[status], [key]: e.target.value } })

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      const body = {}
      for (const i of data.items) if (!same(form[i.status], i)) body[i.status] = form[i.status]
      await api('/settings/status-codes', { method: 'PUT', body })
      toast('Kode status disimpan')
      await reload()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit}>
      <section className="card form-card settings-group">
        <h2>Kode status kehadiran</h2>
        <p className="muted small">Tampil di Laporan, rincian karyawan, jadwal, dan Excel. Cara hitung tidak berubah.</p>
        <div className="table-wrap status-codes"><table>
          <thead><tr><th>Bawaan</th><th>Kode</th><th>Keterangan</th></tr></thead>
          <tbody>{data.items.map((i) => (
            <tr key={i.status}>
              <td className="nowrap"><span className={`mx ${STATUS_CLASS[i.status]}`}>{i.default_code}</span> <span className="muted small">{i.default_label}</span></td>
              <td>
                <input className="code-input" value={form[i.status].code} onChange={set(i.status, 'code')} required maxLength={data.max_code}
                  autoComplete="off" aria-label={`Kode untuk ${i.default_label}`} aria-invalid={isDup(i.status)} />
                {isDup(i.status) && <span className="field-error">Kode kembar</span>}
              </td>
              <td><input value={form[i.status].label} onChange={set(i.status, 'label')} required maxLength={data.max_label}
                autoComplete="off" aria-label={`Keterangan untuk ${i.default_label}`} /></td>
            </tr>))}</tbody>
        </table></div>
      </section>
      {error && <div className="alert alert-danger">{error}</div>}
      <div className="form-actions">
        <button type="button" className="btn btn-ghost" disabled={isDefault || busy}
          onClick={() => setForm(Object.fromEntries(data.items.map((i) => [i.status, { code: i.default_code, label: i.default_label }])))}>Isi dengan bawaan</button>
        <button type="button" className="btn btn-ghost" disabled={!dirty || busy} onClick={() => setForm(initial())}>Batal</button>
        <button className="btn btn-primary" disabled={!dirty || hasDup || busy}>{busy ? 'Menyimpan…' : 'Simpan kode'}</button>
      </div>
    </form>
  )
}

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
          <p className="muted">Nilai bawaan dan kode yang berlaku untuk semua pengguna.</p>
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
      <StatusCodes />
    </div>
  )
}
