import { useState } from 'react'
import { api } from '../api.js'
import Icon from '../components/icons.jsx'
import { Badge, Empty, Field, Loading, Modal, fmtDateTime, fmtNum, useConfirm, useLoad, useToast } from '../components/ui.jsx'

function CreateKey({ onClose, onCreated }) {
  const toast = useToast()
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      const r = await api('/api-keys', { method: 'POST', body: { name } })
      setCreated(r)
      onCreated()
    } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }
  const copy = async () => {
    try { await navigator.clipboard.writeText(created.key); toast('API key disalin') } catch { toast('Gagal menyalin, salin manual', 'error') }
  }
  if (created) {
    return (
      <Modal title={`API key · ${created.name}`} onClose={onClose}
        footer={<button type="button" className="btn btn-primary" onClick={onClose}>Sudah saya simpan</button>}>
        <div className="alert alert-info">Salin sekarang. Kunci ini hanya ditampilkan sekali.</div>
        <div className="api-key-box">
          <code>{created.key}</code>
          <button type="button" className="btn btn-sm btn-primary" onClick={copy}>Salin</button>
        </div>
        <p className="muted small">Kalau bocor, cabut lalu buat yang baru.</p>
      </Modal>
    )
  }
  return (
    <Modal title="Buat API key" onClose={onClose}
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button><button type="submit" form="key-form" className="btn btn-primary" disabled={busy}>{busy ? 'Membuat…' : 'Buat'}</button></>}>
      <form id="key-form" onSubmit={submit} autoComplete="off">
        <Field label="Nama aplikasi" hint="Siapa yang memakai kunci ini, misalnya: Payroll HR, Dashboard Produksi.">
          <input value={name} onChange={(e) => setName(e.target.value)} required minLength={2} maxLength={120} autoFocus />
        </Field>
      </form>
    </Modal>
  )
}

const ENDPOINTS = [
  ['GET', '/attendance', 'date_from, date_to (maks. 31 hari), pin, crew, page, page_size (maks. 500)',
    'Kehadiran olahan per karyawan per tanggal: rencana dan shift aktual, jam masuk/pulang, terlambat, pulang cepat, jam kerja, status.'],
  ['GET', '/scans', 'after_id, date_from, date_to, pin, limit (maks. 5000)',
    'Scan mentah dari mesin. Untuk sinkron bertahap: simpan next_after_id, kirim lagi sebagai after_id.'],
  ['GET', '/employees', 'pin, crew, include_inactive', 'Daftar karyawan: PIN, NIK, nama, kelompok, bagian, site, kontraktor.'],
]

export default function ApiAccess() {
  const toast = useToast()
  const confirm = useConfirm()
  const list = useLoad(() => api('/api-keys'), [])
  const [creating, setCreating] = useState(false)
  const base = `${window.location.origin}/api/v1`
  const revoke = async (k) => {
    if (!await confirm({ title: `Cabut API key ${k.name}?`, text: 'Aplikasi yang memakainya langsung tidak bisa menarik data.', action: 'Cabut API key', danger: true })) return
    try { await api(`/api-keys/${k.id}`, { method: 'DELETE' }); toast('API key dicabut'); list.reload() } catch (e) { toast(e.message, 'error') }
  }
  return (
    <div className="page">
      <div className="page-head">
        <div><h1>Akses API</h1><p className="muted">Kunci baca saja untuk aplikasi lain.</p></div>
        <button type="button" className="btn btn-primary" onClick={() => setCreating(true)}><Icon name="plus" size={16} />Buat API key</button>
      </div>
      <section className="card">
        {!list.data ? <Loading /> : list.data.length === 0 ? <Empty>Belum ada API key.</Empty> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Aplikasi</th><th>Kunci</th><th>Status</th><th>Dibuat</th><th>Terakhir dipakai</th><th className="num">Panggilan</th><th /></tr></thead>
              <tbody>{list.data.map((k) => (
                <tr key={k.id} className={k.is_active ? '' : 'row-muted'}>
                  <td>{k.name}<div className="muted small">{k.created_by}</div></td>
                  <td><code>{k.prefix}…</code></td>
                  <td>{k.is_active ? <Badge kind="ok">Aktif</Badge> : <Badge>Dicabut</Badge>}</td>
                  <td>{fmtDateTime(k.created_at)}</td>
                  <td>{k.last_used_at ? <>{fmtDateTime(k.last_used_at)}<div className="muted small mono">{k.last_used_ip}</div></> : '–'}</td>
                  <td className="num">{fmtNum(k.use_count)}</td>
                  <td className="num">{k.is_active && <button type="button" className="btn btn-quiet btn-sm btn-danger-text" onClick={() => revoke(k)}>Cabut</button>}</td>
                </tr>))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card api-doc">
        <div className="card-head"><h2>Cara memakai</h2><a className="more" href="/api/docs#/API%20eksternal%20(v1)" target="_blank" rel="noreferrer">Dokumentasi lengkap <Icon name="right" size={14} /></a></div>
        <dl className="kv">
          <dt>Alamat dasar</dt><dd><code>{base}</code></dd>
          <dt>Header kunci</dt><dd><code>X-API-Key</code> atau <code>Authorization: Bearer …</code></dd>
          <dt>Jam</dt><dd>Jam mesin (WIB)</dd>
          <dt>Shift malam</dt><dd>Dicatat pada tanggal mulai shift</dd>
          <dt>Data hari ini</dt><dd>Bisa berstatus "Sedang bekerja"; tarik ulang beberapa hari terakhir</dd>
        </dl>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Endpoint</th><th>Parameter</th><th>Isi</th></tr></thead>
            <tbody>{ENDPOINTS.map(([m, p, q, d]) => (
              <tr key={p}><td className="nowrap"><code>{m} {p}</code></td><td className="small">{q}</td><td className="small">{d}</td></tr>))}
            </tbody>
          </table>
        </div>
        <h3 className="card-title">Contoh</h3>
        <pre className="api-pre">{`curl -H "X-API-Key: rst_xxxxx" \\
  "${base}/attendance?date_from=2026-11-01&date_to=2026-11-30&crew=Field&page=1"`}</pre>
      </section>
      {creating && <CreateKey onClose={() => setCreating(false)} onCreated={() => list.reload()} />}
    </div>
  )
}
