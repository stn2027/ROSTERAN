import { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../App.jsx'
import { roleLabel } from '../roles.js'
import Icon from './icons.jsx'
import Logo from './Logo.jsx'

export default function Layout() {
  const { user, setUser, logout, isAdmin, isSuper } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  const [navOpen, setNavOpen] = useState(false)
  const menuRef = useRef(null)
  const navigate = useNavigate()
  const stopImpersonate = async () => {
    try { setUser(await api('/auth/impersonate-stop', { method: 'POST' })); navigate('/pengguna') } catch { window.location.reload() }
  }
  const location = useLocation()

  useEffect(() => { setNavOpen(false); setMenuOpen(false) }, [location.pathname])
  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape') { setNavOpen(false); setMenuOpen(false) } }
    document.addEventListener('keydown', esc)
    return () => document.removeEventListener('keydown', esc)
  }, [])
  useEffect(() => {
    const close = (e) => menuRef.current && !menuRef.current.contains(e.target) && setMenuOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const viewLinks = [
    ['/', 'Dashboard', 'home', true],
    ['/kehadiran', 'Kehadiran', 'check'],
    ['/laporan', 'Laporan', 'chart'],
    ['/log', 'Log Scan', 'list'],
  ]
  const manageLinks = [
    ['/sia', 'Sakit · Izin · Cuti', 'medical'],
    ['/jadwal', 'Jadwal Shift', 'calendar'],
    ['/karyawan', 'Karyawan', 'people'],
  ]
  const setupLinks = [
    ...(isAdmin ? [['/panduan', 'Panduan Admin', 'book']] : []),
    ['/master', 'Master Data', 'tag'],
    ['/mesin', 'Mesin Absen', 'device'],
    ...(isSuper ? [
      ['/pengaturan', 'Pengaturan', 'sliders'],
      ['/pengguna', 'Pengguna', 'shield'],
      ['/akses-api', 'Akses API', 'key'],
      ['/log-aktivitas', 'Log Aktivitas', 'history'],
    ] : []),
  ]

  const nav = (items) =>
    items.map(([to, label, icon, end]) => (
      <NavLink key={to} to={to} end={end} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
        <Icon name={icon} />
        <span>{label}</span>
      </NavLink>
    ))

  const name = user.full_name || user.email

  return (
    <div className={`shell ${navOpen ? 'nav-open' : ''}`}>
      <a className="skip-link" href="#konten">Langsung ke isi</a>
      <aside className="sidebar" id="menu-utama">
        <div className="brand"><Logo size={28} /></div>
        <nav className="nav" aria-label="Menu utama">
          <div className="nav-section">Lihat</div>
          {nav(viewLinks)}
          <div className="nav-section">Kelola</div>
          {nav(manageLinks)}
          <div className="nav-section">Pengaturan</div>
          {nav(setupLinks)}
        </nav>
        <div className="account" ref={menuRef}>
          {menuOpen && (
            <div className="menu" role="menu">
              <button type="button" role="menuitem" onClick={() => { setMenuOpen(false); navigate('/ganti-password') }}>
                <Icon name="key" size={17} /> Ganti Password
              </button>
              <button type="button" role="menuitem" onClick={logout}>
                <Icon name="logout" size={17} /> Keluar
              </button>
            </div>
          )}
          <button type="button" className="account-btn" aria-haspopup="menu" aria-expanded={menuOpen} onClick={() => setMenuOpen((o) => !o)}>
            <span className="avatar" aria-hidden="true">{name.slice(0, 1).toUpperCase()}</span>
            <span className="account-name">{name}<small>{roleLabel(user.role)}</small></span>
            <Icon name="updown" size={16} />
          </button>
        </div>
      </aside>
      <div className="nav-scrim" onClick={() => setNavOpen(false)} />

      <div className="main">
        <header className="topbar">
          <button type="button" className="icon-btn" aria-label="Buka menu" aria-controls="menu-utama" aria-expanded={navOpen} onClick={() => setNavOpen(true)}>
            <Icon name="menu" size={22} />
          </button>
          <Logo size={24} />
        </header>
        {user.impersonator && (
          <div className="imp-banner" role="status">
            <Icon name="people" />
            <span>Masuk sebagai <b>{name}</b> ({roleLabel(user.role)}) · tercatat atas nama {user.impersonator.email}</span>
            <button type="button" className="btn btn-sm" onClick={stopImpersonate}>Kembali ke akun saya</button>
          </div>
        )}
        <main className="content" id="konten">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
