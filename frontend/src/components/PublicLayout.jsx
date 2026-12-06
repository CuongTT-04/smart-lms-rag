import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Menu, Sun, X } from 'lucide-react'
import { shouldInterceptLink } from '../services/publicCourse.service'
import { useOverlayLayer } from '../utils/overlayManager'
import '../pages/landing.css'
import '../pages/public-courses.css'

export default function PublicLayout({ children, activeNav = 'courses', onNavigate, authenticated = false, onOpenWorkspace }) {
  const [menu, setMenu] = useState(false)
  const [scrolled, setScrolled] = useState(false)
  const menuToggle = useRef(null)
  const navigation = useRef(null)

  useOverlayLayer({
    active: menu,
    elementRef: navigation,
    trapRef: navigation,
    lockScroll: true,
    onEscape: () => setMenu(false),
    initialFocusSelector: 'a',
  })

  useEffect(() => {
    const update = () => setScrolled(window.scrollY > 24)
    update()
    window.addEventListener('scroll', update, { passive: true })
    return () => window.removeEventListener('scroll', update)
  }, [])

  function closeMenu() {
    setMenu(false)
    menuToggle.current?.focus()
  }

  function handleInternalLink(event, href) {
    if (!onNavigate || !shouldInterceptLink(event)) return
    event.preventDefault()
    setMenu(false)
    onNavigate(href)
  }

  return (
    <div className="landing-page pc-page">
      <a href="#pc-content" className="lp-skip">Bỏ qua điều hướng</a>
      <header className={`lp-header${scrolled ? ' is-scrolled' : ''}`}>
        <div className="lp-wrap lp-header-inner">
          <a href="/" className="lp-brand" aria-label="OHAYO, trang chủ" onClick={event => handleInternalLink(event, '/')}>
            <Sun aria-hidden="true" size={31} />OHAYO<span>.</span>
          </a>
          <nav className={`lp-nav${menu ? ' is-open' : ''}`} aria-label="Điều hướng công khai" id="pc-navigation" ref={navigation}>
            <a href="/" onClick={event => { closeMenu(); handleInternalLink(event, '/') }}>Trang chủ</a>
            <a
              href="/courses"
              className={activeNav === 'courses' ? 'is-active' : ''}
              aria-current={activeNav === 'courses' ? 'page' : undefined}
              onClick={event => { closeMenu(); handleInternalLink(event, '/courses') }}
            >
              Khóa học công khai
            </a>
            <a href="/#giang-day" onClick={closeMenu}>Giảng dạy</a>
            <a href="/#cach-hoc" onClick={closeMenu}>Cách học</a>
          </nav>
          {authenticated && onOpenWorkspace ? (
            <button type="button" className="lp-button lp-login" onClick={onOpenWorkspace}>
              Vào không gian học tập<ArrowRight size={17} />
            </button>
          ) : (
            <a href="/login" className="lp-button lp-login">
              Đăng nhập<ArrowRight size={17} />
            </a>
          )}
          <button
            type="button"
            className="lp-menu-toggle lp-icon-button"
            ref={menuToggle}
            onClick={() => setMenu(current => !current)}
            aria-expanded={menu}
            aria-controls="pc-navigation"
            aria-label={menu ? 'Đóng điều hướng' : 'Mở điều hướng'}
          >
            {menu ? <X /> : <Menu />}
          </button>
        </div>
      </header>

      <main id="pc-content" className="pc-main">
        {children}
      </main>

      <footer className="lp-footer pc-footer">
        <div className="lp-wrap lp-footer-grid">
          <div className="lp-footer-brand">
            <a href="/" className="lp-brand" onClick={event => handleInternalLink(event, '/')}>
              <Sun size={31} />OHAYO<span>.</span>
            </a>
            <p>Không gian học tập kết nối<br />giáo viên, học viên và trợ lý Ayo.</p>
          </div>
          <div>
            <h2>Khám phá</h2>
            <a href="/courses" onClick={event => handleInternalLink(event, '/courses')}>Khóa học công khai</a>
            <a href="/#gioi-thieu">Về OHAYO</a>
            <a href="/#cach-hoc">Cách học với Ayo</a>
          </div>
          <div>
            <h2>Tài khoản</h2>
            <a href="/login">Đăng nhập</a>
            <a href="/register?role=STUDENT">Đăng ký học viên</a>
            <a href="/register?role=TEACHER">Đăng ký giáo viên</a>
          </div>
        </div>
        <div className="lp-wrap lp-footer-bottom">
          <span>© {new Date().getFullYear()} OHAYO</span>
        </div>
      </footer>
    </div>
  )
}
