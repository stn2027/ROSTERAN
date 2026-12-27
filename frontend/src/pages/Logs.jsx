import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, download, qs } from '../api.js'
import Icon from '../components/icons.jsx'
import { Badge, Empty, Loading, Pager, SearchInput, fmtWall, todayISO, useLoad } from '../components/ui.jsx'

export default function Logs() {
  const [params] = useSearchParams()
  const today = todayISO()
  const [filters, setFilters] = useState({
    date_from: params.get('date_from') || (params.get('q') ? addDays(today, -30) : today),
    date_to: params.get('date_to') || today,
    q: params.get('q') || '',
    device_id: '',
    site_id: '',
    unknown_only: false,
  })
  const [qInput, setQInput] = useState(filters.q)
  const [page, setPage] = useState(1)
  const devices = useLoad(() => api('/devices'), [])
  const sites = useLoad(() => api('/masters/sites'), [])

  useEffect(() => {
    const t = setTimeout(() => setFilters((f) => ({ ...f, q: qInput })), 300)
    return () => clearTimeout(t)
  }, [qInput])
  useEffect(() => setPage(1), [filters])

  const query = { ...filters, unknown_only: filters.unknown_only || '' }
  const list = useLoad(() => api(`/logs${qs({ ...query, page, page_size: 100 })}`), [filters, page])
  const set = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Log Scan</h1>
          <p className="muted">Scan mentah dari mesin, menurut jam mesin.</p>
        </div>
        <button type="button" className="btn btn-ghost" onClick={() => download(`/logs/export.xlsx${qs(query)}`)}><Icon name="download" size={16} />Export Excel</button>
      </div>
      <section className="card">
        <div className="filters">
          <label className="inline-field">Dari <input type="date" value={filters.date_from} onChange={set('date_from')} max={filters.date_to} /></label>
          <label className="inline-field">Sampai <input type="date" value={filters.date_to} onChange={set('date_to')} min={filters.date_from} /></label>
          <SearchInput placeholder="Cari PIN / nama / NIK" value={qInput} onChange={(e) => setQInput(e.target.value)} />
          <select value={filters.device_id} onChange={set('device_id')}>
            <option value="">Semua mesin</option>
            {(devices.data || []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <select value={filters.site_id} onChange={set('site_id')}>
            <option value="">Semua site</option>
            {(sites.data || []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <label className="check"><input type="checkbox" checked={filters.unknown_only} onChange={set('unknown_only')} /> Hanya PIN belum di master</label>
        </div>
        {list.error && <div className="alert alert-danger">{list.error.message}</div>}
        {!list.data ? (
          <Loading />
        ) : list.data.items.length === 0 ? (
          <Empty>Tidak ada log pada filter ini.</Empty>
        ) : (
          <>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Waktu scan</th><th>PIN</th><th>NIK</th><th>Nama</th><th>Departemen</th><th>Mesin</th><th>Site</th></tr></thead>
                <tbody>
                  {list.data.items.map((r) => (
                    <tr key={r.id}>
                      <td className="mono">{fmtWall(r.punch_time)}</td>
                      <td className="mono">{r.pin}</td>
                      <td className="mono">{r.nik || '–'}</td>
                      <td>
                        {r.known ? r.employee_name : (
                          <>
                            <span>{r.device_user_name || '–'}</span> <Badge kind="warn">Belum di master</Badge>
                          </>
                        )}
                      </td>
                      <td>{r.department_name || '–'}</td>
                      <td>{r.device_name}</td>
                      <td>{r.site_name || '–'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager page={page} pageSize={100} total={list.data.total} onPage={setPage} />
          </>
        )}
      </section>
    </div>
  )
}

function addDays(iso, n) {
  const d = new Date(`${iso}T00:00:00`)
  d.setDate(d.getDate() + n)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
