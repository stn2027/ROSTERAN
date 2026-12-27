import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import Icon from './icons.jsx'

/* ---------- formatting ---------- */
const pad = (n) => String(n).padStart(2, '0')

export function fmtDateTime(v) {
  if (!v) return '–'
  const d = new Date(v)
  if (Number.isNaN(d.getTime())) return v
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

/** Device wall-clock time (naive ISO, no timezone): show as-is. */
export function fmtWall(v) {
  if (!v) return '–'
  const [d, t = ''] = v.split('T')
  const [y, m, day] = d.split('-')
  return `${day}/${m}/${y} ${t.slice(0, 8)}`.trim()
}

export function fmtAgo(v) {
  if (!v) return 'belum pernah'
  const s = Math.round((Date.now() - new Date(v).getTime()) / 1000)
  if (s < 60) return `${s} dtk lalu`
  if (s < 3600) return `${Math.round(s / 60)} mnt lalu`
  if (s < 86400) return `${Math.round(s / 3600)} jam lalu`
  return `${Math.round(s / 86400)} hari lalu`
}

export const fmtNum = (n) => (n === null || n === undefined ? '–' : Number(n).toLocaleString('id-ID'))

export function todayISO() {
  const d = new Date()
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/* ---------- toast ---------- */
const ToastCtx = createContext(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const push = useCallback((text, kind = 'ok') => {
    const id = Math.random()
    setItems((x) => [...x, { id, text, kind }])
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), kind === 'error' ? 6000 : 3500)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`toast toast-${t.kind}`}><Icon name={t.kind === 'error' ? 'alert' : 'ok'} />{t.text}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

/* ---------- small components ---------- */
export function Badge({ kind = 'neutral', children }) {
  return <span className={`badge badge-${kind}`}>{children}</span>
}

export function StatusDot({ online }) {
  if (online === null || online === undefined) return <Badge>Belum dicek</Badge>
  return online ? <Badge kind="ok">Online</Badge> : <Badge kind="danger">Offline</Badge>
}

const FOCUSABLE = 'a[href],button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled),[tabindex]:not([tabindex="-1"])'

export function Modal({ title, onClose, children, footer, wide, role = 'dialog' }) {
  const ref = useRef(null)
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    const opener = document.activeElement
    const box = ref.current
    const onKey = (e) => {
      const stack = document.querySelectorAll('.modal')
      if (stack[stack.length - 1] !== box) return // only the top dialog reacts
      if (e.key === 'Escape') close.current()
      if (e.key !== 'Tab') return
      const els = [...box.querySelectorAll(FOCUSABLE)]
      if (!els.length) return
      const first = els[0]
      const last = els[els.length - 1]
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus() }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', onKey)
    const target = box.querySelector('.modal-body input,.modal-body select,.modal-body textarea,.modal-foot button') || box.querySelector('button')
    target?.focus()
    return () => {
      document.removeEventListener('keydown', onKey)
      opener?.focus?.()
    }
  }, [])
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${wide ? 'modal-wide' : ''}`} role={role} aria-modal="true" aria-label={title} ref={ref}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Tutup"><Icon name="close" /></button>
        </div>
        {children && <div className="modal-body">{children}</div>}
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  )
}

/* ---------- konfirmasi: if (await confirm({ title, text, action, danger })) ---------- */
const ConfirmCtx = createContext(async () => false)
export const useConfirm = () => useContext(ConfirmCtx)

export function ConfirmProvider({ children }) {
  const [ask, setAsk] = useState(null)
  const confirm = useCallback((opts) => new Promise((resolve) => setAsk({ ...opts, resolve })), [])
  const answer = (v) => { ask.resolve(v); setAsk(null) }
  return (
    <ConfirmCtx.Provider value={confirm}>
      {children}
      {ask && (
        <Modal title={ask.title} role="alertdialog" onClose={() => answer(false)}
          footer={<>
            <button type="button" className="btn btn-ghost" onClick={() => answer(false)}>Batal</button>
            <button type="button" className={`btn ${ask.danger ? 'btn-danger' : 'btn-primary'}`} onClick={() => answer(true)}>{ask.action}</button>
          </>}>
          {ask.text && <p>{ask.text}</p>}
        </Modal>
      )}
    </ConfirmCtx.Provider>
  )
}

/** Kerangka tabel saat memuat, supaya tata letak tidak melompat. */
export function Loading({ rows = 6, label = 'Memuat…' }) {
  return (
    <div className="skeleton" role="status" aria-label={label}>
      {Array.from({ length: rows }, (_, i) => <span key={i} style={{ width: `${[96, 88, 93, 80, 90, 84][i % 6]}%` }} />)}
    </div>
  )
}

/** Tab halaman. items: [kunci, label, jumlah?] */
export function Tabs({ items, value, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {items.map(([k, label]) => (
        <button key={k} type="button" role="tab" aria-selected={value === k} className={value === k ? 'active' : ''} onClick={() => onChange(k)}>{label}</button>
      ))}
    </div>
  )
}

/** Kotak cari dengan ikon. */
export function SearchInput({ placeholder, ...props }) {
  return (
    <span className="search">
      <Icon name="search" size={16} />
      <input type="search" placeholder={placeholder} aria-label={placeholder} {...props} />
    </span>
  )
}

export function Pager({ page, pageSize, total, onPage }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  return (
    <div className="pager">
      <span className="muted">
        {fmtNum(total)} data · halaman {page} dari {pages}
      </span>
      <div className="pager-btns">
        <button type="button" className="btn btn-ghost btn-sm" disabled={page <= 1} onClick={() => onPage(page - 1)}><Icon name="left" size={14} /> Sebelumnya</button>
        <button type="button" className="btn btn-ghost btn-sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>Berikutnya <Icon name="right" size={14} /></button>
      </div>
    </div>
  )
}

export function Empty({ children }) {
  return <div className="empty"><Icon name="inbox" size={28} /><div>{children}</div></div>
}

export function Field({ label, hint, children, error }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
      {error && <span className="field-error">{error}</span>}
    </label>
  )
}

export function useLoad(fn, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const reload = useCallback(() => {
    setState((s) => ({ ...s, loading: true }))
    return fn()
      .then((data) => setState({ data, error: null, loading: false }))
      .catch((error) => setState((s) => ({ ...s, error, loading: false })))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  useEffect(() => {
    reload()
  }, [reload])
  return { ...state, reload }
}

/** Urutkan tabel di sisi klien. cols: { key: (row) => nilai }. Nilai kosong selalu di bawah. */
export function useSort(items, cols, initial = null) {
  const { sort, th } = useSortState(initial)
  const sorted = useMemo(() => {
    if (!sort || !cols[sort.key]) return items
    const get = cols[sort.key]
    const empty = (v) => v === null || v === undefined || v === ''
    return [...items].sort((a, b) => {
      const x = get(a), y = get(b)
      if (empty(x) || empty(y)) return empty(x) === empty(y) ? 0 : empty(x) ? 1 : -1
      const c = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), 'id', { numeric: true, sensitivity: 'base' })
      return c * sort.dir
    })
  }, [items, sort, cols])
  return { sorted, th }
}

/** Hanya status urutan + judul kolom yang bisa diklik (untuk pengurutan di server). */
export function useSortState(initial = null) {
  const [sort, setSort] = useState(initial) // { key, dir: 1 | -1 }
  const th = (label, key, className = '') => {
    const active = sort?.key === key
    const next = () => setSort(!active ? { key, dir: 1 } : sort.dir === 1 ? { key, dir: -1 } : null)
    return (
      <th className={`${className} th-sort`} aria-sort={active ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none'}>
        <button type="button" onClick={next} title="Klik untuk mengurutkan">
          {label}<Icon name={active ? (sort.dir === 1 ? 'up' : 'down') : 'updown'} size={13} className="sort-ind" />
        </button>
      </th>
    )
  }
  return { sort, th }
}
