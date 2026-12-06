import { useEffect, useRef, useState } from 'react'
import { ArrowDown, ArrowRight, ArrowUp, BookOpen, Check, CheckCheck, FileText, GraduationCap, Layers3, Menu, MessageCircle, NotebookPen, ShieldCheck, Sparkles, Sun, X } from 'lucide-react'
import PublicCourseSearchBar from '../components/PublicCourseSearchBar'
import { publicCatalogUrl, publicCourseUrl, shouldInterceptLink } from '../services/publicCourse.service'
import { useOverlayLayer } from '../utils/overlayManager'
import './landing.css'
import './public-courses.css'

const workflows = [
  { image: 'teaching', title: 'Tổ chức bài giảng', text: 'Khóa học và lớp học', icon: GraduationCap },
  { image: 'classroom', title: 'Theo sát từng buổi học', text: 'Học liệu và video', icon: BookOpen },
  { image: 'together', title: 'Luyện tập có hướng dẫn', text: 'Bài tập và gợi ý AI', icon: MessageCircle },
  { image: 'reading', title: 'Nhìn lại kết quả học tập', text: 'Bài nộp và tiến độ', icon: NotebookPen },
]
const learning = [
  { icon: FileText, title: 'Đọc đúng học liệu', label: 'Tài liệu & tóm tắt', text: 'Mở tài liệu ngay trong buổi học. Chọn khoảng trang để Ayo hỗ trợ tóm tắt nội dung.' },
  { icon: MessageCircle, title: 'Hỏi đến khi hiểu bài', label: 'Hỏi đáp & dẫn nguồn', text: 'Nối tiếp câu hỏi trong cùng hội thoại. Đối chiếu câu trả lời với trang học liệu được trích dẫn.' },
  { icon: CheckCheck, title: 'Tự làm, rồi xem lại', label: 'Luyện tập & kết quả', text: 'Nhận gợi ý theo bước ở bài ôn tập, tự hoàn thành bài làm và theo dõi kết quả sau đó.' },
]
const photoSizes = { hero: [1100, 733], study: [1100, 733], teaching: [600, 373], classroom: [600, 424], together: [600, 400], reading: [600, 451] }

function Photo({ name, className = '', eager = false, alt = '', small = false }) {
  const [width, height] = photoSizes[name]
  const srcSet = small ? `/landing/${name}-90.webp 90w, /landing/${name}-180.webp 180w`
    : name === 'hero' ? '/landing/hero-360.webp 360w, /landing/hero-720.webp 720w, /landing/hero.webp 1100w'
    : name === 'study' ? '/landing/study-480.webp 480w, /landing/study.webp 1100w' : undefined
  const sizes = small ? '(max-width:700px) 21vw, 12vw' : '(max-width:700px) 85vw, 42vw'
  return <img className={className} src={`/landing/${name}${small ? '-180' : ''}.webp`} srcSet={srcSet} sizes={srcSet ? sizes : undefined} width={width} height={height} alt={alt} loading={eager ? 'eager' : 'lazy'} fetchPriority={eager ? 'high' : 'auto'} decoding="async" data-source="stand-in" data-subject="education" />
}

export default function LandingPage({ onNavigate }) {
  const [menu, setMenu] = useState(false)
  const [scrolled, setScrolled] = useState(false)
  const menuToggle = useRef(null)
  const navigation = useRef(null)
  useOverlayLayer({ active: menu, elementRef: navigation, trapRef: navigation, lockScroll: true, onEscape: () => setMenu(false), initialFocusSelector: 'a' })
  useEffect(() => {
    const update = () => setScrolled(window.scrollY > 70)
    update(); window.addEventListener('scroll', update, { passive: true })
    return () => window.removeEventListener('scroll', update)
  }, [])
  useEffect(() => {
    document.documentElement.dataset.type = 'software'
    return () => { delete document.documentElement.dataset.type }
  }, [])
  useEffect(() => {
    if (!window.IntersectionObserver || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    const animations = []
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue
        if (entry.target.animate) animations.push(entry.target.animate([
          { opacity: .2, transform: 'translateY(26px) scale(.985)' },
          { opacity: 1, transform: 'translateY(0) scale(1)' },
        ], { duration: 700, easing: 'cubic-bezier(.2,.7,.3,1)' }))
        observer.unobserve(entry.target)
      }
    }, { threshold: .18 })
    document.querySelectorAll('.landing-page [data-reveal]').forEach(element => observer.observe(element))
    return () => { observer.disconnect(); animations.forEach(animation => animation.cancel()) }
  }, [])
  function closeMenu() { setMenu(false); menuToggle.current?.focus() }
  function navigateTo(href, state = null) {
    if (onNavigate) onNavigate(href, state)
    else window.location.assign(href)
  }
  function handlePublicLink(event, href) {
    if (!onNavigate || !shouldInterceptLink(event)) return
    event.preventDefault()
    closeMenu()
    onNavigate(href)
  }

  return <div className="landing-page">
    <a href="#lp-content" className="lp-skip">Bỏ qua điều hướng</a>
    <header className={`lp-header${scrolled ? ' is-scrolled' : ''}`}>
      <div className="lp-wrap lp-header-inner">
        <a href="/#lp-top" className="lp-brand" aria-label="OHAYO, trang chủ"><Sun aria-hidden="true" size={31} />OHAYO<span>.</span></a>
        <nav className={`lp-nav${menu ? ' is-open' : ''}`} aria-label="Điều hướng trang chủ" id="lp-navigation" ref={navigation}>
          <a href="/courses" onClick={event => handlePublicLink(event, '/courses')}>Khóa học</a>
          <a href="#giang-day" onClick={closeMenu}>Giảng dạy</a>
          <a href="#gioi-thieu" onClick={closeMenu}>Về OHAYO</a>
          <a href="#cach-hoc" onClick={closeMenu}>Cách học</a>
          <a href="#tham-gia" onClick={closeMenu}>Tham gia</a>
        </nav>
        <a href="/login" className="lp-button lp-login">Đăng nhập<ArrowRight size={17} /></a>
        <button className="lp-menu-toggle lp-icon-button" ref={menuToggle} onClick={() => setMenu(current => !current)} aria-expanded={menu} aria-controls="lp-navigation" aria-label={menu ? 'Đóng điều hướng' : 'Mở điều hướng'}>{menu ? <X /> : <Menu />}</button>
      </div>
    </header>
    <main id="lp-content">
      <section id="lp-top" className="lp-hero lp-section" aria-labelledby="lp-hero-title">
        <div className="lp-wrap lp-hero-grid">
          <div className="lp-hero-art" data-enter="photo">
            <div className="lp-orbit" aria-hidden="true"><span /><span /><span /></div>
            <div className="lp-hero-photo"><Photo name="hero" eager alt="Nhóm sinh viên cùng trao đổi bài học tại bàn học" /></div>
            <div className="lp-photo-bubble lp-photo-bubble-one"><Photo name="classroom" eager small /></div>
            <div className="lp-photo-bubble lp-photo-bubble-two"><Photo name="reading" eager small /></div>
            <div className="lp-float-note"><span><BookOpen size={23} /></span><div><strong>Học liệu trong tầm tay</strong><small>Học tiếp, ngay tại buổi học.</small></div><Check size={18} /></div>
            <div className="lp-dot-pattern" aria-hidden="true" />
          </div>
          <div className="lp-hero-copy" data-enter="copy">
            <span className="lp-eyebrow"><span className="lp-tiny-dot" />Không gian học tập OHAYO</span>
            <h1 id="lp-hero-title">Học tập mỗi ngày.<br />Có <span className="lp-circled">Ayo</span> đồng hành.</h1>
            <p>Khóa học, bài giảng và bài tập trong cùng một nơi. Khi cần hiểu thêm, hỏi Ayo và đối chiếu câu trả lời với học liệu.</p>
            <PublicCourseSearchBar
              variant="hero"
              label="Tìm khóa học công khai"
              placeholder="Bạn muốn học điều gì?"
              submitLabel="Tìm khóa học"
              onSubmit={query => navigateTo(publicCatalogUrl({ q: query }))}
              onSelectCourse={course => navigateTo(publicCourseUrl(course.id), { from: '/' })}
            />
            <div className="lp-hero-foot"><span><ShieldCheck size={17} />Học liệu theo quyền truy cập</span><a href="#giang-day">Tìm hiểu OHAYO<ArrowDown size={16} /></a></div>
          </div>
        </div>
        <div className="lp-hero-line" aria-hidden="true"><svg viewBox="0 0 240 180"><path d="M5 10C160 0 220 80 130 95S110 170 235 165" /><path d="m215 149 20 16-23 9" /></svg></div>
      </section>

      <section id="giang-day" className="lp-teaching lp-section" aria-labelledby="lp-teaching-title">
        <div className="lp-wrap">
          <div className="lp-section-heading"><div><span className="lp-eyebrow">Không gian giảng dạy</span><h2 id="lp-teaching-title">Từ bài giảng đến kết quả.</h2></div><p>Giáo viên tổ chức lớp học. <br />Học viên biết mình cần làm gì tiếp theo.</p></div>
          <div className="lp-workflows" data-reveal>{workflows.map(({ image, title, text, icon: Icon }, index) => <article className="lp-workflow" key={image}>
            <div className="lp-workflow-photo"><Photo name={image} alt="" /><span className="lp-workflow-number">0{index + 1}</span></div>
            <div className="lp-workflow-body"><h3>{title}</h3><p><Icon size={17} />{text}</p></div>
          </article>)}</div>
        </div>
      </section>

      <section id="gioi-thieu" className="lp-about lp-section" aria-labelledby="lp-about-title">
        <div className="lp-wrap lp-split">
          <div className="lp-about-art" data-reveal>
            <div className="lp-about-photo"><Photo name="study" alt="Sách, vở và máy tính cho một buổi tự học" /></div>
            <div className="lp-about-tag lp-tag-secure"><span><ShieldCheck size={23} /></span>Học đúng phạm vi</div>
            <div className="lp-about-tag lp-tag-material"><span><Layers3 size={23} /></span>Tài liệu & bài tập</div>
            <div className="lp-about-tag lp-tag-ayo"><img src="/landing/ayo.webp" alt="" width="43" height="43" loading="lazy" /><strong>Trợ lý Ayo</strong></div>
            <div className="lp-about-tag lp-tag-progress"><span><CheckCheck size={24} /></span>Theo dõi tiến độ</div>
            <div className="lp-dot-pattern" aria-hidden="true" />
          </div>
          <div className="lp-about-copy">
            <span className="lp-eyebrow">Một nơi để học và dạy</span><h2 id="lp-about-title">Bài học rõ ràng.<br />Việc học liền mạch.</h2>
            <p>OHAYO kết nối giáo viên và học viên trong từng lớp học. Từ đọc tài liệu, xem bài giảng đến luyện tập và nhận phản hồi.</p>
            <ul className="lp-checklist"><li><Check />Học liệu, video và bài tập theo từng buổi.</li><li><Check />Ayo hỗ trợ hỏi đáp, tóm tắt và gợi ý ôn tập.</li><li><Check />Lịch sử bài nộp và tiến độ học tập được lưu lại.</li></ul>
            <a className="lp-button" href="#cach-hoc">Xem cách học<ArrowRight size={18} /></a>
          </div>
        </div>
      </section>

      <section id="cach-hoc" className="lp-learning lp-section" aria-labelledby="lp-learning-title">
        <div className="lp-wrap">
          <div className="lp-section-heading"><div><span className="lp-eyebrow">Cách học với OHAYO</span><h2 id="lp-learning-title">Hiểu bài theo cách của bạn.</h2></div><span className="lp-ayo-mark"><img src="/landing/ayo.webp" alt="" width="44" height="44" loading="lazy" />Cùng trợ lý Ayo</span></div>
          <div className="lp-learning-grid">{learning.map(({ icon: Icon, title, label, text }, index) => <article className="lp-learning-card" key={title}>
            <div className="lp-learning-card-head"><span className="lp-learning-icon"><Icon size={28} /></span><div><h3>{title}</h3><span>{label}</span></div></div><p>{text}</p><span className="lp-step-number" aria-hidden="true">0{index + 1}<ArrowRight size={28} /></span>
          </article>)}</div>
          <p className="lp-learning-note"><ShieldCheck size={18} />Ayo có thể sai - Hãy đối chiếu với học liệu.</p>
        </div>
      </section>

      <section id="tham-gia" className="lp-join lp-section" aria-labelledby="lp-join-title">
        <div className="lp-wrap"><div className="lp-join-heading"><span className="lp-eyebrow">Giáo viên & học viên</span><h2 id="lp-join-title">Không gian dành cho bạn.</h2><p>Chọn vai trò để bắt đầu với OHAYO.</p></div>
          <div className="lp-join-grid">
            <article className="lp-join-card"><div className="lp-role-art"><GraduationCap strokeWidth={1.2} /><span><BookOpen size={24} /></span></div><h3>Bạn muốn giảng dạy?</h3><p>Tổ chức khóa học, quản lý lớp và theo dõi bài làm của học viên. Tài khoản giáo viên cần được duyệt trước khi tạo lớp.</p><a href="/register?role=TEACHER" className="lp-button lp-button-outline">Đăng ký giáo viên<ArrowRight size={18} /></a></article>
            <article className="lp-join-card"><div className="lp-role-art"><BookOpen strokeWidth={1.2} /><span><Sparkles size={24} /></span></div><h3>Bạn muốn học tập?</h3><p>Tham gia lớp, học theo từng buổi và luyện tập với sự hỗ trợ của Ayo. Theo dõi những việc đã hoàn thành ngay trong tài khoản.</p><a href="/register?role=STUDENT" className="lp-button">Đăng ký học viên<ArrowRight size={18} /></a></article>
          </div>
        </div>
      </section>
    </main>
    <footer className="lp-footer"><div className="lp-wrap lp-footer-grid">
      <div className="lp-footer-brand"><a href="#lp-top" className="lp-brand"><Sun size={31} />OHAYO<span>.</span></a><p>Không gian học tập kết nối<br />giáo viên, học viên và trợ lý Ayo.</p></div>
      <div><h2>Về OHAYO</h2><a href="/courses" onClick={event => handlePublicLink(event, '/courses')}>Khóa học công khai</a><a href="#gioi-thieu">Giới thiệu</a><a href="#giang-day">Không gian giảng dạy</a><a href="#cach-hoc">Cách học với Ayo</a></div>
      <div><h2>Tài khoản</h2><a href="/login">Đăng nhập</a><a href="/register">Tạo tài khoản</a><a href="/forgot-password">Quên mật khẩu</a></div>
    </div><div className="lp-wrap lp-footer-bottom"><span>© {new Date().getFullYear()} OHAYO</span></div></footer>
    {scrolled && <a href="#lp-top" className="lp-back-top" aria-label="Trở về đầu trang"><ArrowUp size={22} /></a>}
  </div>
}
