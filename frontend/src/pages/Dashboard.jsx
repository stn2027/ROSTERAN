import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../App.jsx'
import Icon from '../components/icons.jsx'
import { Badge, Empty, Loading, fmtAgo, fmtNum, useLoad, useToast } from '../components/ui.jsx'

export function PullStatus({ status, error }) {
  const map = { ok: ['ok', 'Berhasil'], skipped: ['neutral', 'Tidak ada log baru'], failed: ['danger', 'Gagal'], running: ['info', 'Berjalan'] }
  const [kind, label] = map[status] || ['neutral', status]
  return <span title={error || ''}><Badge kind={kind}>{label}</Badge></span>
}

const CATS = [
  ['hadir', 'Hadir', 'ok'],
  ['terlambat', 'Terlambat', 'warn'],
  ['belum_datang', 'Belum datang', 'danger'],
  ['alpa', 'Alpa', 'danger-deep'],
  ['sia', 'Sakit · Izin · Cuti', 'info'],
  ['libur', 'Libur / cuti roster', 'off'],
  ['belum_waktu', 'Shift belum mulai', 'wait'],
  ['tanpa_jadwal', 'Belum ada jadwal', 'none'],
]

function useClock() {
  const [now, setNow] = useState(new Date())
  useEffect(() => { const t = setInterval(() => setNow(new Date()), 1000); return () => clearInterval(t) }, [])
  return now
}

function fmtIn(sec) {
  if (sec <= 0) return 'sebentar lagi'
  if (sec < 60) return `${sec} dtk lagi`
  return `${Math.ceil(sec / 60)} mnt lagi`
}

/* ---------- komposisi status hari ini ---------- */
function StatusStrip({ counts, total, noSchedule }) {
  return (
    <section className="card status-strip" aria-label="Status karyawan hari ini">
      <div className="status-bar" role="img" aria-label={CATS.filter(([k]) => counts[k]).map(([k, l]) => `${l} ${counts[k]}`).join(', ')}>
        {CATS.map(([k, label, tone]) => (counts[k] ? <span key={k} className={`fill-${tone}`} style={{ flexGrow: counts[k] }} title={`${label}: ${counts[k]}`} /> : null))}
      </div>
      <div className="status-cells">
        <Link to="/karyawan" className="status-cell">
          <span className="status-label">Karyawan aktif</span>
          <span className="status-val">{fmtNum(total)}</span>
        </Link>
        {CATS.map(([k, label, tone]) => (
          <Link key={k} to={`/kehadiran?kategori=${k}`} className={`status-cell ${counts[k] ? '' : 'is-zero'}`}>
            <span className="status-label"><i className={`dot fill-${tone}`} />{label}</span>
            <span className="status-val">{fmtNum(counts[k])}{k === 'hadir' && noSchedule > 0 && <small>{noSchedule} tanpa jadwal</small>}</span>
          </Link>
        ))}
      </div>
    </section>
  )
}

/* ---------- pita 24 jam: shift, scan, dan jam sekarang pada satu sumbu ---------- */
const toH = (t) => { const [h, m] = t.split(':').map(Number); return h + m / 60 }
const pc = (h) => `${(h / 24) * 100}%`

function ShiftBar({ s }) {
  const a = toH(s.start)
  const b = toH(s.end)
  const night = b <= a
  return (
    <>
      <span className={`band-bar ${night ? 'is-cut' : ''}`} style={{ background: s.color, left: pc(a), width: pc((night ? 24 : b) - a) }} />
      {night && b > 0 && <span className="band-tail" style={{ '--c': s.color, width: pc(b) }} title={`Shift ${s.code} yang mulai kemarin, selesai ${s.end}`} />}
    </>
  )
}

function DayBand({ shifts, hourly, now, scans }) {
  const byHour = Object.fromEntries(hourly.map((d) => [d.hour, d.count]))
  const max = Math.max(1, ...hourly.map((d) => d.count))
  const h = now.getHours() + now.getMinutes() / 60
  const clock = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
  return (
    <section className="card band">
      <div className="card-head">
        <h2>Shift hari ini</h2>
        <Link to="/jadwal?tab=penugasan" className="more">Jadwal kerja <Icon name="right" size={14} /></Link>
      </div>
      <div className="band-grid">
        <div className="band-axis" aria-hidden="true">
          {[0, 3, 6, 9, 12, 15, 18, 21, 24].map((t) => <span key={t} className={Math.abs(t - h) < 2.2 ? 'is-hit' : Math.abs(t - h) < 5 ? 'is-near' : ''} style={{ left: pc(t) }}>{String(t).padStart(2, '0')}</span>)}
        </div>
        <span className="band-count band-count-head">Hadir</span>
        {shifts.length === 0 && <p className="band-empty">Belum ada karyawan yang dijadwalkan hari ini.</p>}
        {shifts.map((s) => (
          <div className="band-row" key={s.code}>
            <span className="band-label"><b>{s.code}</b><span>{s.start}–{s.end}</span></span>
            <div className="band-track" title={`${s.name} ${s.start}–${s.end}`}><ShiftBar s={s} /></div>
            <span className="band-count"><b>{fmtNum(s.present)}</b>/{fmtNum(s.expected)}</span>
          </div>
        ))}
        <div className="band-row band-scan">
          <span className="band-label"><b>Scan</b><span>per jam</span></span>
          <div className="band-track" role="img" aria-label={`Scan per jam, total ${scans}`}>
            {Array.from({ length: 24 }, (_, i) => (
              <span key={i} className="band-hour" title={`${String(i).padStart(2, '0')}:00 · ${byHour[i] || 0} scan`}>
                <i style={{ height: `${((byHour[i] || 0) / max) * 100}%` }} />
              </span>
            ))}
          </div>
          <span className="band-count"><b>{fmtNum(scans)}</b> scan</span>
        </div>
        <div className="band-now-wrap" aria-hidden="true"><div className="band-now" style={{ left: pc(h) }}><span>{clock}</span></div></div>
      </div>
    </section>
  )
}

/* ---------- mesin ---------- */
const DEV_STATE = { on: ['ok', 'Terhubung'], off: ['danger', 'Terputus'], warn: ['warn', 'Data tertunda'], unknown: ['neutral', 'Belum dicek'] }
const PULL_NOTE = { skipped: 'tidak ada log baru', failed: 'gagal', running: 'berjalan' }

function devState(d, poll, now) {
  const stale = poll && d.last_pull_at && (now - new Date(d.last_pull_at)) / 1000 > poll * 3
  return d.online === false ? 'off' : stale ? 'warn' : d.online ? 'on' : 'unknown'
}

/* 0 = terputus, 1 = perlu perhatian, 2 = sehat; yang bermasalah tampil lebih dulu */
function devRank(d, poll, now) {
  const state = devState(d, poll, now)
  if (state === 'off') return 0
  const full = d.record_cap && d.record_count / d.record_cap > 0.8
  return state !== 'on' || full || Math.abs(d.time_offset_seconds) > 120 || d.last_pull_status === 'failed' || d.flags.some((f) => f.level === 'danger') ? 1 : 2
}

function Device({ d, poll, now, open }) {
  const lastPull = d.last_pull_at ? new Date(d.last_pull_at) : null
  const state = devState(d, poll, now)
  const next = poll && lastPull ? Math.round((lastPull.getTime() + poll * 1000 - now.getTime()) / 1000) : null
  const danger = d.flags.filter((f) => f.level === 'danger').length
  const drift = d.time_offset_seconds
  const cap = d.record_cap ? Math.round((d.record_count / d.record_cap) * 100) : null
  const [kind, label] = DEV_STATE[state]
  const facts = [
    ['Hadir di sini', fmtNum(d.present_today)],
    ['Tarik terakhir', fmtAgo(d.last_pull_at), d.last_pull_status === 'ok' ? `+${fmtNum(d.last_pull_inserted)} log` : PULL_NOTE[d.last_pull_status], d.last_pull_status === 'failed' && 'text-danger'],
    ['Berikutnya', next === null ? '–' : fmtIn(next)],
    ['Jam mesin', drift === null || drift === undefined ? '–' : Math.abs(drift) < 60 ? 'Sesuai' : `Selisih ${Math.round(drift / 60)} mnt`, null, Math.abs(drift) > 120 && 'text-warn'],
    d.vendor === 'hikvision'
      ? ['User · wajah', `${fmtNum(d.user_count)} · ${fmtNum(d.face_count)}`]
      : ['User · jari', `${fmtNum(d.user_count)} · ${fmtNum(d.finger_count)}`],
    ['Log di mesin', fmtNum(d.record_count), cap !== null && `${cap}% memori`, cap > 80 && 'text-warn'],
  ]
  return (
    <li>
      <details className="dev" open={open}>
      <summary className="dev-head">
        <Icon name="right" size={14} />
        <Link to={`/mesin/${d.id}`} className="strong">{d.name}</Link>
        {!d.name.includes(d.ip) && <span className="muted small">{d.ip}</span>}
        <span className="dev-badges">
          {danger > 0 && <Link to={`/mesin/${d.id}`}><Badge kind="danger">{danger} temuan</Badge></Link>}
          <Badge kind={kind}>{label}</Badge>
        </span>
      </summary>
      {state === 'off' && d.last_error && <p className="small text-danger dev-error" title={d.last_error}>{d.last_error}</p>}
      <dl className="dev-facts">
        {facts.map(([k, v, note, cls]) => (
          <div key={k}><dt>{k}</dt><dd className={cls || ''}>{v}{note && <small>{note}</small>}</dd></div>
        ))}
      </dl>
      </details>
    </li>
  )
}

function Panel({ title, count, tone = 'neutral', children, foot, className = '' }) {
  return (
    <section className={`card panel ${className}`}>
      <div className="card-head">
        <h2>{title}</h2>
        {count !== undefined && <Badge kind={tone}>{fmtNum(count)}</Badge>}
        {foot}
      </div>
      <div className="panel-body">{children}</div>
    </section>
  )
}

function Row({ name, pin, sub, right, lead, to }) {
  return (
    <li className="row">
      {lead && <span className="row-lead">{lead}</span>}
      <span className="row-main">
        <span className="row-name">{to ? <Link to={to}>{name}</Link> : name || <span className="text-warn">PIN {pin} belum di master</span>}</span>
        <span className="row-sub">{sub}</span>
      </span>
      {right && <span className="row-right">{right}</span>}
    </li>
  )
}

function Group({ title, items, render }) {
  if (!items?.length) return null
  return (
    <>
      <h3 className="panel-sub">{title}<span>{items.length}</span></h3>
      <ul className="rows">{items.map(render)}</ul>
    </>
  )
}

export default function Dashboard() {
  const { data, error, reload } = useLoad(() => api('/dashboard/overview'), [])
  const { isAdmin } = useAuth()
  const toast = useToast()
  const [loading, setLoading] = useState(false)
  const now = useClock()

  useEffect(() => { const t = setInterval(reload, 30000); return () => clearInterval(t) }, [reload])

  const loadNow = async () => {
    setLoading(true)
    try {
      const jobs = await api('/devices/pull-all', { method: 'POST' })
      for (let i = 0; i < 60; i++) {
        await new Promise((r) => setTimeout(r, 2000))
        const st = await Promise.all(jobs.map((j) => api(`/jobs/${j.id}`)))
        if (st.every((j) => j.status !== 'pending' && j.status !== 'running')) break
      }
    } catch (e) { toast(e.message, 'error') }
    setLoading(false)
    reload()
  }

  const head = (extra) => (
    <div className="page-head">
      <div>
        <h1>Dashboard</h1>
        <p className="muted">
          {now.toLocaleDateString('id-ID', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}
          {' · '}{now.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
        </p>
      </div>
      {extra}
    </div>
  )

  if (!data) {
    return (
      <div className="page">
        {head()}
        {error ? <div className="alert alert-danger">{error.message}</div> : <section className="card"><Loading rows={8} /></section>}
      </div>
    )
  }

  const devices = [...data.devices].sort((a, b) => devRank(a, data.poll_seconds, now) - devRank(b, data.poll_seconds, now))
  const crewOf = (p) => p.crew || 'Belum ada kelompok'
  const attention = data.missing.length + data.late.length + (data.changed?.length || 0)

  return (
    <div className="page dash">
      {head(
        <div className="actions">
          {data.unknown_today > 0 && <Link to="/karyawan?tab=unknown" className="btn btn-ghost btn-warn"><Icon name="alert" size={16} />{data.unknown_today} PIN belum di master</Link>}
          {isAdmin && data.devices.length > 0 && (
            <button type="button" className="btn btn-primary" disabled={loading} onClick={loadNow} title="Ambil data dari semua mesin sekarang">
              <Icon name="refresh" size={16} className={loading ? 'spin' : ''} />{loading ? 'Menarik data…' : 'Muat Data'}
            </button>
          )}
        </div>,
      )}
      {error && <div className="alert alert-danger">Data belum diperbarui: {error.message}</div>}

      <StatusStrip counts={data.counts} total={data.employees} noSchedule={data.no_schedule.length} />

      <div className="dash-mid">
        <DayBand shifts={data.by_shift || []} hourly={data.hourly} now={now} scans={data.scans_today} />
        <Panel title="Mesin absen" className="panel-dev" foot={<Link to="/mesin" className="more">Semua <Icon name="right" size={14} /></Link>}>
          {data.devices.length === 0
            ? <Empty>Belum ada mesin terdaftar. <Link to="/mesin">Tambah mesin</Link></Empty>
            : <ul className="devs">{devices.map((d, i) => <Device key={d.id} d={d} poll={data.poll_seconds} now={now} open={devices.length === 1 || (i === 0 && devRank(d, data.poll_seconds, now) < 2)} />)}</ul>}
        </Panel>
      </div>

      <div className="dash-grid">
        <Panel title="Perlu dicek" count={attention} tone={data.missing.length ? 'danger' : attention ? 'warn' : 'ok'}
          foot={<Link to="/kehadiran" className="more">Kehadiran <Icon name="right" size={14} /></Link>}>
          {!attention && !data.no_schedule.length && <Empty>Semua sesuai jadwal.</Empty>}
          <Group title="Belum datang / alpa" items={data.missing} render={(p) => (
            <Row key={p.id} to={`/kehadiran?q=${encodeURIComponent(p.pin)}`} name={p.name} pin={p.pin} sub={`${crewOf(p)} · ${p.shift} ${p.start}`}
              right={<Badge kind="danger">{p.status === 'alpa' ? 'Alpa' : 'Belum'}</Badge>} />
          )} />
          <Group title="Terlambat" items={data.late} render={(p) => (
            <Row key={p.id} to={`/kehadiran?q=${encodeURIComponent(p.pin)}`} name={p.name} pin={p.pin} sub={`${crewOf(p)} · ${p.shift} ${p.start} · masuk ${p.time_in}`}
              right={<span className="text-warn strong-num">+{p.late} mnt</span>} />
          )} />
          <Group title="Beda dari rencana" items={data.changed} render={(p) => (
            <Row key={p.id} to={`/kehadiran?q=${encodeURIComponent(p.pin)}`} name={p.name} pin={p.pin} sub={`${crewOf(p)} · ${p.label}`}
              right={<span className="swap">{p.plan || '–'}<Icon name="right" size={13} />{p.actual || '–'}</span>} />
          )} />
          <Group title="Masuk tanpa jadwal" items={data.no_schedule} render={(p) => (
            <Row key={p.id} to={`/kehadiran?q=${encodeURIComponent(p.pin)}`} name={p.name} pin={p.pin} sub={crewOf(p)} right={p.time_in} />
          )} />
        </Panel>

        <Panel title="Scan terbaru" count={data.scans_today} foot={<Link to="/log" className="more">Log scan <Icon name="right" size={14} /></Link>}>
          {data.feed.length === 0 ? <Empty>Belum ada scan hari ini.</Empty> : (
            <ul className="rows">{data.feed.map((f, i) => <Row key={`${f.pin}-${f.time}-${i}`} lead={f.time} name={f.name} pin={f.pin} sub={crewOf(f)} />)}</ul>
          )}
        </Panel>

        <div className="dash-side">
          <Panel title="Per kelompok">
            {data.by_crew.length === 0 ? <Empty>Belum ada karyawan.</Empty> : (
              <ul className="crews">{data.by_crew.map((g) => (
                <li key={g.name}>
                  <span className="crew-name">{g.name}</span>
                  <span className="crew-num">{g.expected ? <><b>{g.present}</b>/{g.expected}</> : <><b>{g.present}</b> tanpa jadwal</>}</span>
                  <span className="meter"><i style={{ width: `${g.expected ? Math.min(100, Math.round((g.present / g.expected) * 100)) : 0}%` }} /></span>
                </li>
              ))}</ul>
            )}
          </Panel>
          <Panel title="Riwayat tarik data">
            {data.pulls.length === 0 ? <Empty>Belum ada tarikan.</Empty> : (
              <ul className="rows">{data.pulls.map((p) => (
                <Row key={p.id} name={fmtAgo(p.started_at)} sub={`${p.trigger === 'manual' ? 'Manual' : 'Otomatis'} · ${p.device_name}${p.inserted ? ` · +${fmtNum(p.inserted)} log` : ''}`}
                  right={<PullStatus status={p.status} error={p.error} />} />
              ))}</ul>
            )}
          </Panel>
        </div>
      </div>
    </div>
  )
}
