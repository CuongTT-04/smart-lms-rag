import { useEffect, useRef, useState } from 'react'
import { LoaderCircle, Sun } from 'lucide-react'
import LoginPage from './pages/LoginPage'
import AdminPage from './admin/AdminPage'
import TeacherHomePage from './pages/TeacherHomePage'
import StudentHomePage from './pages/StudentHomePage'
import RegisterPage from './pages/RegisterPage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import ResetPasswordPage from './pages/ResetPasswordPage'
import VerifyEmailPage from './pages/VerifyEmailPage'
import { currentUser, logout, authErrorMessage } from './services/auth.service'
import { clearAccessToken } from './services/api'
import { clearNavigation, NavigationProvider } from './hooks/useHistoryState'
import NotificationProvider from './components/notifications/NotificationProvider'

export default function App() {
  const path = window.location.pathname.replace(/\/+$/, '') || '/'
  const publicPage = ['/register', '/forgot-password', '/reset-password', '/verify-email'].includes(path)
  const [session, setSession] = useState({ checking: !publicPage, user: null, error: '' })
  const sessionRequestId = useRef(0)

  useEffect(() => {
    if (publicPage) return
    const controller = new AbortController()
    const requestId = ++sessionRequestId.current
    currentUser(controller.signal).then(
      (user) => {
        if (!controller.signal.aborted && requestId === sessionRequestId.current) {
          setSession({ checking: false, user, error: '' })
        }
      },
      (error) => {
        if (!controller.signal.aborted && requestId === sessionRequestId.current) {
          setSession({ checking: false, user: null, error: error.status === 401 ? '' : authErrorMessage(error) })
        }
      },
    )
    return () => controller.abort()
  }, [publicPage])

  function handleAuthenticated(user) {
    // Ignore any earlier bootstrap request that may finish after this login.
    sessionRequestId.current += 1
    setSession({ checking: false, user, error: '' })
  }

  function handleUserUpdated(user) {
    setSession((previous) => previous.user?.id === user.id ? { ...previous, user } : previous)
  }

  function handleSessionExpired(notice, noticeVariant = 'warning') {
    sessionRequestId.current += 1
    clearNavigation(session.user?.id)
    clearAccessToken()
    setSession({ checking: false, user: null, error: '', notice, noticeVariant })
  }

  useEffect(() => {
    function expired(event) {
      const notice = event?.detail?.notice || 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.'
      sessionRequestId.current += 1
      clearNavigation(session.user?.id)
      clearAccessToken()
      setSession({ checking: false, user: null, error: '', notice, noticeVariant: 'warning' })
    }
    window.addEventListener('ohayo:session-expired', expired)
    return () => window.removeEventListener('ohayo:session-expired', expired)
  }, [session.user?.id])

  useEffect(() => {
    document.title = publicPage
      ? `OHAYO | ${{ '/register': 'Đăng ký', '/forgot-password': 'Quên mật khẩu', '/reset-password': 'Đặt mật khẩu mới', '/verify-email': 'Xác minh email' }[path]}`
      : session.user?.role === 'TEACHER'
      ? 'OHAYO | Không gian giảng dạy'
      : session.user?.role === 'STUDENT'
        ? 'OHAYO | Không gian học tập'
        : session.user ? 'OHAYO | Quản trị hệ thống' : 'OHAYO | Đăng nhập'
  }, [session.user, path, publicPage])

  async function handleLogout() {
    try {
      await logout()
      clearNavigation(session.user?.id)
      setSession({ checking: false, user: null, error: '' })
    } catch (error) {
      if (error.status === 401) {
        try {
          const active = await currentUser()
          if (!active) {
            clearAccessToken()
            clearNavigation(session.user?.id)
            setSession({ checking: false, user: null, error: '' })
            return
          }
        } catch (sessionError) {
          if (sessionError.status === 401) {
            clearAccessToken()
            clearNavigation(session.user?.id)
            setSession({ checking: false, user: null, error: '' })
            return
          }
        }
      }
      throw error
    }
  }

  if (session.checking) return <main className="session-loading" aria-live="polite"><Sun className="brand-sun" size={36} aria-hidden="true" /><strong>OHAYO</strong><span><LoaderCircle className="spin" size={18} aria-hidden="true" /> Đang kết nối...</span></main>
  if (path === '/register') return <RegisterPage />
  if (path === '/forgot-password') return <ForgotPasswordPage />
  if (path === '/reset-password') return <ResetPasswordPage />
  if (path === '/verify-email') return <VerifyEmailPage />
  if (!session.user) return <LoginPage initialError={session.error} initialNotice={session.notice} initialNoticeVariant={session.noticeVariant} onAuthenticated={handleAuthenticated} />
  const profileProps = { user: session.user, onLogout: handleLogout, onUserUpdated: handleUserUpdated, onSessionExpired: handleSessionExpired }
  return <NavigationProvider key={session.user.id} owner={session.user.id}><NotificationProvider user={session.user}>{session.user.role === 'TEACHER' ? <TeacherHomePage {...profileProps} /> : session.user.role === 'STUDENT' ? <StudentHomePage {...profileProps} /> : <AdminPage {...profileProps} />}</NotificationProvider></NavigationProvider>
}
