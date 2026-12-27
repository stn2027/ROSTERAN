import { useState } from 'react'
import { api } from '../api.js'
import { useAuth } from '../App.jsx'
import Icon from '../components/icons.jsx'
import { Badge, Empty, Field, Loading, Modal, Tabs, useConfirm, useLoad, useToast } from '../components/ui.jsx'

const KINDS = [
  ['sites', 'Site'],
  ['departments', 'Departemen'],
  ['contractors', 'Kontraktor'],
  ['crews', 'Kelompok'],
]

function MasterForm({ kind, label, item, onClose, onSaved }) {
  const toast = useToast()
  const [form, setForm] = useState(item?.id ? item : { code: '', name: '', is_active: true })
  const [error, setError] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    try {
      await api(item?.id ? `/masters/${kind}/${item.id}` : `/masters/${kind}`, { method: item?.id ? 'PUT' : 'POST', body: form })
      toast(`${label} disimpan`)
      onSaved()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <Modal title={`${item?.id ? 'Ubah' : 'Tambah'} ${label.toLowerCase()}`} onClose={onClose}
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Batal</button><button form="master-form" className="btn btn-primary">Simpan</button></>}>
      <form id="master-form" className="form-stack" onSubmit={submit}>
        <Field label="Kode"><input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required maxLength={30} /></Field>
        <Field label="Nama"><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required maxLength={120} /></Field>
        <label className="check"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} /> Aktif</label>
        {error && <div className="alert alert-danger">{error}</div>}
      </form>
    </Modal>
  )
}

export default function Masters() {
  const { isAdmin } = useAuth()
  const confirm = useConfirm()
  const toast = useToast()
  const [kind, setKind] = useState('sites')
  const label = KINDS.find(([k]) => k === kind)[1]
  const list = useLoad(() => api(`/masters/${kind}`), [kind])
  const [editing, setEditing] = useState(null)

  const remove = async (item) => {
    if (!await confirm({ title: `Hapus ${label.toLowerCase()} ${item.name}?`, action: `Hapus ${label.toLowerCase()}`, danger: true })) return
    try {
      await api(`/masters/${kind}/${item.id}`, { method: 'DELETE' })
      toast('Dihapus')
      list.reload()
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  return (
    <div className="page page-narrow">
      <div className="page-head">
        <div><h1>Master Data</h1><p className="muted">Site, departemen, kontraktor, dan kelompok kerja.</p></div>
        {isAdmin && <button type="button" className="btn btn-primary" onClick={() => setEditing({})}><Icon name="plus" size={16} />Tambah {label.toLowerCase()}</button>}
      </div>
      <Tabs items={KINDS} value={kind} onChange={setKind} />
      <section className="card">
        {!list.data ? <Loading /> : list.data.length === 0 ? <Empty>Belum ada data.</Empty> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Kode</th><th>Nama</th><th>Status</th>{isAdmin && <th />}</tr></thead>
              <tbody>
                {list.data.map((m) => (
                  <tr key={m.id} className={m.is_active ? '' : 'row-muted'}>
                    <td className="mono">{m.code}</td>
                    <td>{m.name}</td>
                    <td>{m.is_active ? <Badge kind="ok">Aktif</Badge> : <Badge>Nonaktif</Badge>}</td>
                    {isAdmin && (
                      <td className="num nowrap">
                        <button type="button" className="btn btn-quiet btn-sm" onClick={() => setEditing(m)}>Ubah</button>
                        <button type="button" className="btn btn-quiet btn-sm btn-danger-text" onClick={() => remove(m)}>Hapus</button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {editing && <MasterForm kind={kind} label={label} item={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); list.reload() }} />}
    </div>
  )
}
