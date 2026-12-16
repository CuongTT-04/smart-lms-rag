import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { LoaderCircle, Sun } from 'lucide-react'
import LoginPage from './pages/LoginPage'
import LandingPage from './pages/LandingPage'
import PublicCoursesPage from './pages/PublicCoursesPage'
import PublicCourseDetailPage from './pages/PublicCourseDetailPage'
import RegisterPage from './pages/RegisterPage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import ResetPasswordPage from './pages/ResetPasswordPage'
import VerifyEmailPage from './pages/VerifyEmailPage'
import { currentUser, logout, authErrorMessage } from './services/auth.service'
import { safePublicNext } from './services/publicCourse.service'
import { clearAccessToken } from './services/api'
import { clearNavigation, NavigationProvider } from './hooks/useHistoryState'
import NotificationProvider from './components/notifications/NotificationProvider'
import TopToastViewport from './components/TopToastViewport'
import { clearTopToasts } from './utils/topToast'

const AdminPage = lazy(() => import('./admin/AdminPage'))
const TeacherHomePage = lazy(() => import('./pages/TeacherHomePage'))
const StudentHomePage = lazy(() => import('./pages/StudentHomePage'))

function readLocation() {
  return {
    pathname: window.location.pathname.replace(/\/+$/, '') || '/',
    search: window.location.search || '',
    state: window.history.state,
  }
}

function parseCatalogRoute(pathname, search) {
  if (pathname === '/courses') {
    const params = new URLSearchParams(search)
    const rawPage = Number.parseInt(params.get('page') || '1', 10)
    return {
      type: 'list',
      query: params.get('q') || '',
      page: Number.isFinite(rawPage) && rawPage > 0 ? rawPage : 1,
    }
  }
  const detailMatch = pathname.match(/^\/courses\/([^/]+)$/)
  if (detailMatch) {
    return {
      type: 'detail',
      courseId: decodeURIComponent(detailMatch[1]),
    }
  }
  return null
}

export default function App() {
  const [location, setLocation] = useState(readLocation)
  const path = location.pathname
  const catalogRoute = parseCatalogRoute(path, location.search)
  const publicPage = ['/register', '/forgot-password', '/reset-password', '/verify-email'].includes(path)
  const isCatalogPage = Boolean(catalogRoute)
  const [session, setSession] = useState({ checking: !publicPage && !isCatalogPage, user: null, error: '' })
  const [landing, setLanding] = useState(path === '/')
  const sessionRequestId = useRef(0)
  const catalogPageRef = useRef(isCatalogPage)

  useEffect(() => {
    catalogPageRef.current = isCatalogPage
  }, [isCatalogPage])

  useEffect(() => {
    function handlePopState() {
      const next = readLocation()
      setLocation(next)
      setLanding(next.pathname === '/')
    }
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  function navigatePublic(to, state = null) {
    window.history.pushState(state, '', to)
    const next = readLocation()
    setLocation(next)
    setLanding(next.pathname === '/')
    try {
      window.scrollTo?.({ top: 0, behavior: 'auto' })
    } catch {
      // Ignore jsdom scrollTo stub errors.
    }
  }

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
          setSession({
            checking: false,
            user: null,
            error: error?.status === 401 || catalogPageRef.current ? '' : authErrorMessage(error),
          })
        }
      },
    )
    return () => controller.abort()
  }, [publicPage])

  function handleAuthenticated(user) {
    clearTopToasts()
    // Ignore any earlier bootstrap request that may finish after this login.
    sessionRequestId.current += 1
    const next = safePublicNext(new URLSearchParams(window.location.search).get('next'))
    if (next) {
      window.history.replaceState(null, '', next)
      setLocation(readLocation())
    }
    setLanding(false)
    setSession({ checking: false, user, error: '' })
  }

  function handleUserUpdated(user) {
    setSession((previous) => previous.user?.id === user.id ? { ...previous, user } : previous)
  }

  function handleSessionExpired(notice, noticeVariant = 'warning') {
    clearTopToasts()
    sessionRequestId.current += 1
    clearNavigation(session.user?.id)
    clearAccessToken()
    setSession({ checking: false, user: null, error: '', notice, noticeVariant })
  }

  useEffect(() => {
    function expired(event) {
      clearTopToasts()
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
      : catalogRoute?.type === 'list'
        ? catalogRoute.query ? `OHAYO | Tìm kiếm “${catalogRoute.query}”` : 'OHAYO | Khóa học công khai'
        : catalogRoute?.type === 'detail'
          ? 'OHAYO | Giới thiệu khóa học'
          : session.user?.role === 'TEACHER'
            ? 'OHAYO | Không gian giảng dạy'
            : session.user?.role === 'STUDENT'
              ? 'OHAYO | Không gian học tập'
              : session.user ? 'OHAYO | Quản trị hệ thống' : landing && !session.error && !session.notice ? 'OHAYO | Học tập cùng Ayo' : 'OHAYO | Đăng nhập'
  }, [session.user, session.error, session.notice, path, publicPage, landing, catalogRoute])

  async function handleLogout() {
    setLanding(false)
    try {
      await logout()
      clearTopToasts()
      clearNavigation(session.user?.id)
      setSession({ checking: false, user: null, error: '' })
    } catch (error) {
      if (error.status === 401) {
        try {
          const active = await currentUser()
          if (!active) {
            clearTopToasts()
            clearAccessToken()
            clearNavigation(session.user?.id)
            setSession({ checking: false, user: null, error: '' })
            return
          }
        } catch (sessionError) {
          if (sessionError.status === 401) {
            clearTopToasts()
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

  if (catalogRoute?.type === 'list') {
    return (
      <PublicCoursesPage
        query={catalogRoute.query}
        page={catalogRoute.page}
        onNavigate={navigatePublic}
        authenticated={Boolean(session.user)}
        onOpenWorkspace={session.user ? () => navigatePublic('/') : undefined}
      />
    )
  }
  if (catalogRoute?.type === 'detail') {
    const backHref = typeof location.state?.from === 'string' && location.state.from.startsWith('/courses')
      ? location.state.from
      : '/courses'
    return (
      <PublicCourseDetailPage
        courseId={catalogRoute.courseId}
        backHref={backHref}
        onNavigate={navigatePublic}
        authenticated={Boolean(session.user)}
        userRole={session.user?.role || ''}
        onOpenWorkspace={session.user ? () => navigatePublic('/') : undefined}
      />
    )
  }
  if (session.checking) return <main className="session-loading" aria-live="polite"><Sun className="brand-sun" size={36} aria-hidden="true" /><strong>OHAYO</strong><span><LoaderCircle className="spin" size={18} aria-hidden="true" /> Đang kết nối...</span></main>
  if (path === '/register') return <RegisterPage />
  if (path === '/forgot-password') return <ForgotPasswordPage />
  if (path === '/reset-password') return <ResetPasswordPage />
  if (path === '/verify-email') return <VerifyEmailPage />
  if (!session.user && landing && !session.error && !session.notice) return <LandingPage onNavigate={navigatePublic} />
  if (!session.user) return <LoginPage initialError={session.error} initialNotice={session.notice} initialNoticeVariant={session.noticeVariant} onAuthenticated={handleAuthenticated} />
  const profileProps = { user: session.user, onLogout: handleLogout, onUserUpdated: handleUserUpdated, onSessionExpired: handleSessionExpired }
  return <><Suspense fallback={<main className="session-loading" role="status">Đang mở không gian của bạn…</main>}><NavigationProvider key={session.user.id} owner={session.user.id}><NotificationProvider user={session.user}>{session.user.role === 'TEACHER' ? <TeacherHomePage {...profileProps} /> : session.user.role === 'STUDENT' ? <StudentHomePage {...profileProps} /> : <AdminPage {...profileProps} />}</NotificationProvider></NavigationProvider></Suspense><TopToastViewport /></>
}
