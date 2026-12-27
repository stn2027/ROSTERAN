import { useEffect, useRef, useState } from 'react'
import { api, qs } from '../api.js'

/** Search-as-you-type single employee picker. value = {id, name, pin} | null */
export default function EmployeePicker({ value, onChange, placeholder = 'Cari nama / PIN / NIK', required }) {
  const [q, setQ] = useState(value ? `${value.name} (${value.pin})` : '')
  const [items, setItems] = useState([])
  const [open, setOpen] = useState(false)
  const ref = useRef(null)

  useEffect(() => {
    if (!open) return
    const t = setTimeout(() => {
      api(`/employees${qs({ q, page_size: 20, active: 'true' })}`).then((r) => setItems(r.items)).catch(() => setItems([]))
    }, 200)
    return () => clearTimeout(t)
  }, [q, open])

  useEffect(() => {
    const close = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const pick = (e) => {
    onChange({ id: e.id, name: e.name, pin: e.pin })
    setQ(`${e.name} (${e.pin})`)
    setOpen(false)
  }

  return (
    <div className="picker" ref={ref}>
      <input
        value={q}
        placeholder={placeholder}
        required={required && !value}
        onFocus={() => setOpen(true)}
        onChange={(e) => { setQ(e.target.value); setOpen(true); if (value) onChange(null) }}
        onKeyDown={(e) => { if (e.key === 'Escape') setOpen(false) }}
        role="combobox"
        aria-expanded={open}
        aria-autocomplete="list"
      />
      {open && items.length > 0 && (
        <div className="picker-list" role="listbox">
          {items.map((e) => (
            <button type="button" role="option" key={e.id} onClick={() => pick(e)}>
              <span className="strong">{e.name}</span> <span className="mono muted">{e.pin}</span>
              {e.crew_name && <span className="muted small"> · {e.crew_name}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
