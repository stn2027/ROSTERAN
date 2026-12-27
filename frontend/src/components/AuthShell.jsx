import Logo from './Logo.jsx'
import RosterBoard from './RosterBoard.jsx'

export default function AuthShell({ children }) {
  return (
    <div className="auth">
      <aside className="auth-side">
        <Logo size={32} />
        <RosterBoard />
      </aside>
      <main className="auth-main">
        <div className="auth-box">{children}</div>
      </main>
    </div>
  )
}
