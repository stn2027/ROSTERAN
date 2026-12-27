/* Lembar Jadwal Kerja ala Excel: karyawan x tanggal.
   Klik/drag = pilih sel, ketik kode shift (atau OFF) lalu Enter, Delete = kembali ke pola,
   Ctrl+C / Ctrl+V (bisa dari/ke Excel), tarik kotak kecil di pojok seleksi = isi berulang. */
import { useCallback, useEffect, useRef, useState } from 'react'
import { inkOn } from '../color.js'
import Icon from './icons.jsx'
import { todayISO } from './ui.jsx'

const SPECIAL = { OFF: "Off", C: "Cuti roster", CT: "Cuti tahunan" }
const norm = (v) => String(v ?? '').trim().toUpperCase()
const scStyle = (c) => (c ? { '--sc': c, '--sct': inkOn(c) } : undefined)

export default function RosterSheet({ rows, days, shifts, editable, onSave, saving, DOW }) {
  const byCode = Object.fromEntries(shifts.map((s) => [s.code.toUpperCase(), s]))
  const base = useCallback((r, c) => rows[r].cells[c].code || '', [rows])
  const [edits, setEdits] = useState({}) // "r:c" -> code
  const [sel, setSel] = useState(null) // {r0,c0,r1,c1}
  const [anchor, setAnchor] = useState(null)
  const [fill, setFill] = useState(null) // target {r,c} during fill-drag
  const [typing, setTyping] = useState(null) // {r,c,text}
  const [brush, setBrush] = useState(null) // kode yang dipilih admin untuk dicat dengan drag
  const drag = useRef(null)
  const box = useRef(null)

  useEffect(() => { setEdits({}); setSel(null); setTyping(null) }, [rows, days])

  // Buka lembar pada hari ini: tiga hari sebelumnya tetap terlihat
  const today = todayISO()
  useEffect(() => {
    const wrap = box.current
    if (!wrap) return
    wrap.scrollLeft = 0
    const th = wrap.querySelector('th.today')
    const fixed = wrap.querySelector('th.grp')
    if (th && fixed) wrap.scrollLeft = th.offsetLeft - fixed.offsetLeft - fixed.offsetWidth - th.offsetWidth * 3
  }, [days[0]?.date])

  const val = (r, c) => (`${r}:${c}` in edits ? edits[`${r}:${c}`] : base(r, c))
  const rect = (s) => s && { r0: Math.min(s.r0, s.r1), r1: Math.max(s.r0, s.r1), c0: Math.min(s.c0, s.c1), c1: Math.max(s.c0, s.c1) }
  const R = rect(sel)

  const fillRect = () => {
    if (!R || !fill) return null
    const t = { ...R }
    const dr = fill.r > R.r1 ? fill.r - R.r1 : fill.r < R.r0 ? fill.r - R.r0 : 0
    const dc = fill.c > R.c1 ? fill.c - R.c1 : fill.c < R.c0 ? fill.c - R.c0 : 0
    if (Math.abs(dr) >= Math.abs(dc)) { if (dr > 0) t.r1 = fill.r; else if (dr < 0) t.r0 = fill.r } else if (dc > 0) t.c1 = fill.c; else t.c0 = fill.c
    return t
  }
  const F = fillRect()

  const setMany = (list) => setEdits((e) => {
    const n = { ...e }
    list.forEach(([r, c, v]) => {
      if (r < 0 || c < 0 || r >= rows.length || c >= days.length) return
      const code = norm(v)
      if (code === norm(base(r, c))) delete n[`${r}:${c}`]; else n[`${r}:${c}`] = code
    })
    return n
  })

  const applyFill = () => {
    if (!R || !F) return
    const h = R.r1 - R.r0 + 1
    const w = R.c1 - R.c0 + 1
    const mod = (a, m) => ((a % m) + m) % m
    const list = []
    for (let r = F.r0; r <= F.r1; r++) for (let c = F.c0; c <= F.c1; c++) {
      if (r >= R.r0 && r <= R.r1 && c >= R.c0 && c <= R.c1) continue
      list.push([r, c, val(R.r0 + mod(r - R.r0, h), R.c0 + mod(c - R.c0, w))])
    }
    setMany(list)
    setSel({ r0: F.r0, c0: F.c0, r1: F.r1, c1: F.c1 })
  }

  useEffect(() => {
    const up = () => {
      if (drag.current === "fill") applyFill()
      if (drag.current === "paint" && R) {
        const list = []
        for (let r = R.r0; r <= R.r1; r++) for (let c = R.c0; c <= R.c1; c++) list.push([r, c, brush])
        setMany(list)
      }
      drag.current = null
      setFill(null)
    }
    window.addEventListener('mouseup', up)
    return () => window.removeEventListener('mouseup', up)
  })

  const down = (r, c, e) => {
    if (e.button !== 0) return
    commitTyping()
    if (e.shiftKey && anchor) setSel({ r0: anchor.r, c0: anchor.c, r1: r, c1: c })
    else { setAnchor({ r, c }); setSel({ r0: r, c0: c, r1: r, c1: c }) }
    drag.current = brush !== null && editable ? "paint" : "sel"
    box.current?.focus()
  }
  const enter = (r, c) => {
    if (drag.current === "sel" || drag.current === "paint") setSel((s) => ({ ...s, r1: r, c1: c }))
    else if (drag.current === 'fill') setFill({ r, c })
  }

  const commitTyping = () => {
    if (!typing || !R) return
    const list = []
    for (let r = R.r0; r <= R.r1; r++) for (let c = R.c0; c <= R.c1; c++) list.push([r, c, typing.text])
    setMany(list)
    setTyping(null)
  }

  const move = (dr, dc, extend) => {
    if (!sel) return
    const r = Math.max(0, Math.min(rows.length - 1, (extend ? sel.r1 : sel.r0) + dr))
    const c = Math.max(0, Math.min(days.length - 1, (extend ? sel.c1 : sel.c0) + dc))
    if (extend) setSel({ ...sel, r1: r, c1: c })
    else { setSel({ r0: r, c0: c, r1: r, c1: c }); setAnchor({ r, c }) }
  }

  const key = (e) => {
    if (!R) return
    const arrows = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }
    if (typing) {
      if (e.key === 'Enter' || e.key === 'Tab') { e.preventDefault(); commitTyping(); move(e.key === 'Tab' ? 0 : 1, e.key === 'Tab' ? 1 : 0) }
      else if (e.key === 'Escape') setTyping(null)
      else if (e.key === 'Backspace') { e.preventDefault(); setTyping((t) => ({ ...t, text: t.text.slice(0, -1) })) }
      else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) { e.preventDefault(); setTyping((t) => ({ ...t, text: t.text + e.key })) }
      return
    }
    if (arrows[e.key]) { e.preventDefault(); move(...arrows[e.key], e.shiftKey); return }
    if (!editable) return
    if (e.key === 'Delete' || e.key === 'Backspace') {
      e.preventDefault()
      const list = []
      for (let r = R.r0; r <= R.r1; r++) for (let c = R.c0; c <= R.c1; c++) list.push([r, c, ''])
      setMany(list)
    } else if (e.key.length === 1 && /[a-z0-9]/i.test(e.key) && !e.ctrlKey && !e.metaKey) {
      e.preventDefault()
      setTyping({ text: e.key })
    }
  }

  const copy = (e) => {
    if (!R) return
    const lines = []
    for (let r = R.r0; r <= R.r1; r++) { const l = []; for (let c = R.c0; c <= R.c1; c++) l.push(val(r, c)); lines.push(l.join('\t')) }
    e.clipboardData.setData('text/plain', lines.join('\n'))
    e.preventDefault()
  }
  const paste = (e) => {
    if (!R || !editable) return
    e.preventDefault()
    const data = e.clipboardData.getData('text/plain').replace(/\r/g, '').replace(/\n$/, '').split('\n').map((l) => l.split('\t'))
    const h = data.length
    const w = Math.max(...data.map((l) => l.length))
    // satu nilai/blok kecil ke seleksi besar = diulang mengisi seleksi (seperti Excel)
    const H = (R.r1 - R.r0 + 1) % h === 0 ? R.r1 - R.r0 + 1 : h
    const W = (R.c1 - R.c0 + 1) % w === 0 ? R.c1 - R.c0 + 1 : w
    const list = []
    for (let i = 0; i < H; i++) for (let j = 0; j < W; j++) list.push([R.r0 + i, R.c0 + j, data[i % h][j % w] ?? ''])
    setMany(list)
    setSel({ r0: R.r0, c0: R.c0, r1: R.r0 + H - 1, c1: R.c0 + W - 1 })
  }

  const office = shifts.filter((s) => ['OFC', 'OFS'].includes(s.code.toUpperCase()))
  const dirty = Object.keys(edits)
  const invalid = dirty.filter((k) => edits[k] && !SPECIAL[edits[k]] && !byCode[edits[k]])
  const save = () => onSave(dirty.map((k) => {
    const [r, c] = k.split(':').map(Number)
    return { employee_id: rows[r].id, date: days[c].date, code: edits[k] }
  }))

  const inR = (t, r, c) => t && r >= t.r0 && r <= t.r1 && c >= t.c0 && c <= t.c1

  return (
    <>
      {editable && (
        <div className="sheet-bar">
          <div className="brush-groups" role="group" aria-label="Pilih isi lalu drag di tabel">
            {(() => {
              const sh = shifts.filter((s) => !["OFC", "OFS"].includes(s.code.toUpperCase()))
                .map((s) => ({ code: s.code.toUpperCase(), label: `${s.start_time}–${s.end_time}`, color: s.color, title: s.name, night: s.overnight }))
              return [
                ['Siang', sh.filter((b) => !b.night)],
                ['Malam', sh.filter((b) => b.night)],
                ['Libur', [{ code: 'OFF', label: 'Off' }, { code: 'C', label: 'Cuti roster' }, { code: 'CT', label: 'Cuti tahunan' }, { code: '', label: 'Hapus isi' }]],
              ].filter(([, list]) => list.length).map(([g, list]) => (
                <div key={g} className="brush-row">
                  <span className="brush-group">{g}</span>
                  {list.map((b) => (
                    <button key={b.code || 'x'} type="button" aria-pressed={brush === b.code} title={b.title || b.label}
                      className={`brush ${brush === b.code ? 'on' : ''} ${b.code === 'OFF' ? 'off' : ''} ${b.code === "C" ? "roster" : ""} ${b.code === "CT" ? "annual" : ""} ${b.code === '' ? 'clear' : ''}`}
                      style={scStyle(b.color)}
                      onClick={() => setBrush(brush === b.code ? null : b.code)}>
                      <b>{b.code || <Icon name="close" size={14} />}</b> <span className={b.color ? 'mono' : ''}>{b.label}</span>
                    </button>
                  ))}
                </div>
              ))
            })()}
            {office.length > 0 && (
              <div className="brush-row">
                <span className="brush-group">Office, otomatis</span>
                {office.map((s) => <span key={s.code} className="brush is-key" style={scStyle(s.color)} title={s.name}><b>{s.code}</b> <span>{s.start_time}–{s.end_time}</span></span>)}
              </div>
            )}
          </div>
        </div>
      )}
      {editable && (
        <div className="sheet-bar sheet-bar-2">
          <span className="muted small">{brush !== null ? 'Tarik di tabel untuk mengisi. Klik pilihan lagi untuk berhenti.' : 'Pilih kode lalu tarik di tabel, ketik kode langsung, atau tempel dari Excel.'}</span>
          <span className="spacer" />
          {invalid.length > 0 && <span className="text-danger small">{invalid.length} sel kode tidak dikenal</span>}
          {dirty.length > 0 && <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEdits({})}>Batal</button>}
          <button type="button" className="btn btn-primary btn-sm" disabled={!dirty.length || invalid.length > 0 || saving} onClick={save}>
            {saving ? 'Menyimpan…' : `Simpan${dirty.length ? ` (${dirty.length})` : ''}`}
          </button>
        </div>
      )}
      <div className="sched-wrap sheet" tabIndex={0} ref={box} onKeyDown={key} onCopy={copy} onPaste={paste} onBlur={commitTyping}>
        <table className="sched">
          <thead><tr>
            <th className="emp">Karyawan</th>
            <th className="nik">NIK</th>
            <th className="grp">Kelompok</th>
            {days.map((d) => (
              <th key={d.date} className={`${d.weekday >= 5 ? 'weekend' : ''} ${d.holiday ? 'holiday' : ''} ${d.event ? 'event' : ''} ${d.date === today ? 'today' : ''}`} title={d.holiday || d.event || ''}>
                {Number(d.date.slice(8))}<small>{DOW[d.weekday]}</small>
              </th>
            ))}
          </tr></thead>
          <tbody>{rows.map((row, r) => (
            <tr key={row.id}>
              <td className="emp" title={`${row.name} · PIN ${row.pin}`}>{row.name}</td>
              <td className="nik mono">{row.nik || <span className="muted">{row.pin}</span>}</td>
              <td className={`grp ${row.crew_name ? "" : "grp-none"}`}>{row.crew_name || 'Belum'}</td>
              {days.map((d, c) => {
                const v = val(r, c)
                const s = byCode[v]
                const changed = `${r}:${c}` in edits
                const bad = v && !SPECIAL[v] && !s
                const ab = row.cells[c].absence
                const isEnd = R && r === R.r1 && c === R.c1
                return (
                  <td key={d.date}
                    className={`sc ${d.date === today ? 'today' : ''} ${inR(R, r, c) ? 'sel' : ''} ${inR(F, r, c) && !inR(R, r, c) ? 'fill' : ''} ${changed ? 'chg' : ''} ${bad ? 'bad' : ''} ${row.cells[c].source === 'override' && !changed ? 'ovr' : ''} ${v === "OFF" ? "off" : ""} ${v === "C" ? "roster" : ""} ${v === "CT" ? "annual" : ""}`}
                    style={scStyle(s?.color)}
                    onMouseDown={(e) => down(r, c, e)} onMouseEnter={() => enter(r, c)}>
                    {typing && isEnd ? <span className="typing">{typing.text}</span> : v}
                    {ab && <span className="sia">{ab}</span>}
                    {editable && isEnd && !typing && (
                      <span className="fill-handle" onMouseDown={(e) => { e.stopPropagation(); e.preventDefault(); drag.current = 'fill'; setFill({ r, c }) }} />
                    )}
                  </td>
                )
              })}
            </tr>
          ))}</tbody>
        </table>
      </div>
    </>
  )
}
