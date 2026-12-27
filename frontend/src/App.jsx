import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { api, setUnauthorizedHandler } from './api.js'
import AuthShell from './components/AuthShell.jsx'
import { LogoMark } from './components/Logo.jsx'
import Layout from './components/Layout.jsx'
import Login from './pages/Login.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Devices from './pages/Devices.jsx'
import DeviceDetail from './pages/DeviceDetail.jsx'
import Employees from './pages/Employees.jsx'
import Logs from './pages/Logs.jsx'
import Masters from './pages/Masters.jsx'
import Users from './pages/Users.jsx'
import ActivityLog from './pages/ActivityLog.jsx'
import ChangePassword from './pages/ChangePassword.jsx'
import Schedule from './pages/Schedule.jsx'
import Sia from './pages/Sia.jsx'
import Attendance from './pages/Attendance.jsx'
import Report from './pages/Report.jsx'
import Settings from './pages/Settings.jsx'
import ApiAccess from './pages/ApiAccess.jsx'
import Guide from './pages/Guide.jsx'
import { ConfirmProvider, ToastProvider } from './components/ui.jsx'

const AuthCtx = createContext(null)
export const useAuth = () => useContext(AuthCtx)

export default function App() {
  const [user, setUser] = useState(undefined)
  const navigate = useNavigate()
  const location = useLocation()

  const refresh = useCallback(() => api('/auth/me').then(setUser).catch(() => setUser(null)), [])

  useEffect(() => {
    refresh()
  }, [refresh])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null)
      navigate('/login', { replace: true, state: { from: location.pathname } })
    })
  }, [navigate, location.pathname])

  const logout = async () => {
    await api('/auth/logout', { method: 'POST' }).catch(() => {})
    setUser(null)
    navigate('/login', { replace: true })
  }

  if (user === undefined) return <div className="boot" role="status" aria-label="Memuat"><LogoMark size={44} /></div>

  const isSuper = user?.role === 'superadmin'
  const isAdmin = isSuper || user?.role === 'admin'
  const mustChange = !!user?.must_change_password

  return (
    <AuthCtx.Provider value={{ user, setUser, logout, isAdmin, isSuper, refresh }}>
      <ToastProvider><ConfirmProvider>
        {user && mustChange ? (
          <Routes>
            <Route path="ganti-password" element={<AuthShell><ChangePassword forced /></AuthShell>} />
            <Route path="*" element={<Navigate to="/ganti-password" replace />} />
          </Routes>
        ) : (
        <Routes>
          <Route path="/login" element={user ? <Navigate to="/" replace /> : <Login />} />
          <Route element={user ? <Layout /> : <Navigate to="/login" replace state={{ from: location.pathname }} />}>
            <Route index element={<Dashboard />} />
            <Route path="mesin" element={<Devices />} />
            <Route path="mesin/:id" element={<DeviceDetail />} />
            <Route path="karyawan" element={<Employees />} />
            <Route path="log" element={<Logs />} />
            <Route path="master" element={<Masters />} />
            <Route path="jadwal" element={<Schedule />} />
            <Route path="sia" element={<Sia />} />
            <Route path="kehadiran" element={<Attendance />} />
            <Route path="laporan" element={<Report />} />
            <Route path="ganti-password" element={<ChangePassword />} />
            {isAdmin && <Route path="panduan" element={<Guide />} />}
            {isSuper && <Route path="pengguna" element={<Users />} />}
            {isSuper && <Route path="log-aktivitas" element={<ActivityLog />} />}
            {isSuper && <Route path="pengaturan" element={<Settings />} />}
            {isSuper && <Route path="akses-api" element={<ApiAccess />} />}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
        )}
      </ConfirmProvider></ToastProvider>
    </AuthCtx.Provider>
  )
}
