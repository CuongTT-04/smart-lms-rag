import { useEffect, useRef, useState } from 'react'
import { useHistoryState } from '../hooks/useHistoryState'
import { useOverlayLayer } from '../utils/overlayManager'
import {
  AlertCircle, ArrowLeft, BookOpen, Check, ChevronRight, CircleUserRound,
  DoorOpen, GraduationCap, Home, LayoutGrid, LoaderCircle, LogOut, Menu, Sun, X,
} from 'lucide-react'
import { authErrorMessage } from '../services/auth.service'
import ProfileEditor from '../components/ProfileEditor'
import UserAvatar from '../components/UserAvatar'
import HeaderProfile from '../components/HeaderProfile'
import { StudentEnrollmentPanel } from '../components/EnrollmentPanels'
import StudentCourseClassrooms from '../components/StudentCourseClassrooms'
import StudentCoursesView from '../components/StudentCoursesView'
import ClassroomWorkspace from '../components/ClassroomWorkspace'
import { courseErrorMessage, getCourse, listAllCourses } from '../services/course.service'

function formatDate(value) {
  if (!value) return 'Chưa cập nhật'
  return new Intl.DateTimeFormat('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' }).format(new Date(value))
}


function PublishedBadge() {
  return <span className="course-status status-published"><span />Đã xuất bản</span>
}

function EmptyCourses() {
  return <div className="student-empty"><GraduationCap size={34} aria-hidden="true" /><h3>Chưa có khóa học</h3><p>Bạn chưa tham gia khóa học nào.</p></div>
}

export default function StudentHomePage({ user, onLogout, onUserUpdated, onSessionExpired }) {
  const [view, setView] = useHistoryState('student.view', 'overview')
  const [notificationNavigation] = useHistoryState('notifications.navigation', '')
  const [courses, setCourses] = useState([])
  const [selectedCourse, setSelectedCourse] = useState(null)
  const [joinedRoom, setJoinedRoom] = useHistoryState('student.classroom', null)
  const [selectedId, setSelectedId] = useHistoryState('student.course', null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [mobileNav, setMobileNav] = useState(false)
  const [pendingLogout, setPendingLogout] = useState(false)
  const detailRequest = useRef(0)
  const listScroll = useRef(0)
  const detailId = joinedRoom?.course_id || selectedId
  const detailLoading = Boolean(detailId && selectedCourse?.id !== detailId && !error)

  useEffect(() => {
    if (!detailId) return
    const controller = new AbortController()
    const request = ++detailRequest.current
    getCourse(detailId, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted && request === detailRequest.current) setSelectedCourse(result)
      })
      .catch((err) => {
        if (!controller.signal.aborted && request === detailRequest.current) setError(courseErrorMessage(err))
      })
    return () => controller.abort()
  }, [detailId])

  useEffect(() => {
    const controller = new AbortController()
    listAllCourses(controller.signal)
      .then((courseList) => {
        if (!controller.signal.aborted) setCourses(courseList)
      })
      .catch((requestError) => {
        if (!controller.signal.aborted) setError(courseErrorMessage(requestError))
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [])

  function navigate(nextView) {
    detailRequest.current += 1
    setJoinedRoom(null)
    setView(nextView)
    setSelectedId(null)
    setSelectedCourse(null)
    setMobileNav(false)
    setError('')
    window.scrollTo({ top: 0, behavior: 'instant' })
  }

  function openCourse(course) {
    listScroll.current = view === 'courses' && !selectedId ? window.scrollY : 0
    setJoinedRoom(null)
    setView('courses')
    setSelectedId(course.id)
    if (selectedCourse?.id !== course.id) setSelectedCourse(null)
    setMobileNav(false)
    setError('')
    window.scrollTo({ top: 0, behavior: 'instant' })
  }

  function openJoinedClass(item) {
    setSelectedId(null)
    setJoinedRoom(item); setSelectedCourse(null); setError('')
    window.scrollTo({ top: 0, behavior: 'instant' })
  }

  function backToJoinedClasses() {
    detailRequest.current += 1
    setJoinedRoom(null); setSelectedCourse(null); setError('')
  }

  function backToCourses() {
    detailRequest.current += 1
    setSelectedId(null); setSelectedCourse(null); setError('')
    requestAnimationFrame(() => window.scrollTo({ top: listScroll.current, behavior: 'instant' }))
  }

  async function handleLogout() {
    if (pendingLogout) return
    setPendingLogout(true)
    try { await onLogout() } catch (requestError) { setError(authErrorMessage(requestError)) } finally { setPendingLogout(false) }
  }

  const sidebarRef = useRef(null)
  const mainRef = useRef(null)
  const restoreNavFocusRef = useRef(true)
  useOverlayLayer({
    active: mobileNav,
    elementRef: sidebarRef,
    trapRef: sidebarRef,
    lockScroll: true,
    inertMode: 'target',
    inertTarget: () => mainRef.current,
    onEscape: () => setMobileNav(false),
    focusSelector: 'a[href], button:not(:disabled)',
    initialFocusSelector: 'button',
    restoreFocusRef: restoreNavFocusRef,
  })
  useEffect(() => {
    if (!mobileNav) return
    restoreNavFocusRef.current = true
    const media = typeof window.matchMedia === 'function' ? window.matchMedia('(max-width: 760px)') : null
    function onChange(event) {
      if (!event.matches) { restoreNavFocusRef.current = false; setMobileNav(false) }
    }
    if (media?.addEventListener) media.addEventListener('change', onChange)
    else media?.addListener?.(onChange)
    return () => {
      if (media?.removeEventListener) media.removeEventListener('change', onChange)
      else media?.removeListener?.(onChange)
    }
  }, [mobileNav])

  function openMobileNav() {
    if (typeof window.matchMedia === 'function' && !window.matchMedia('(max-width: 760px)').matches) return
    setMobileNav(true)
  }

  return (
    <main className="student-app">
      <aside ref={sidebarRef} className={`student-sidebar ${mobileNav ? 'sidebar-open' : ''}`}>
        <div className="sidebar-brand"><Sun size={31} className="brand-sun" aria-hidden="true" />OHAYO<span className="brand-period">.</span></div>
        <nav aria-label="Điều hướng học viên">
          <button className={view === 'overview' ? 'active' : ''} type="button" onClick={() => navigate('overview')}><Home size={19} /> Tổng quan</button>
          <button className={view === 'courses' ? 'active' : ''} type="button" onClick={() => navigate('courses')}><BookOpen size={19} /> Khóa học của tôi</button>
          <button className={view === 'join' ? 'active' : ''} type="button" onClick={() => navigate('join')}><DoorOpen size={19} /> Tham gia lớp</button>
          <button className={view === 'account' ? 'active' : ''} type="button" onClick={() => navigate('account')}><CircleUserRound size={19} /> Tài khoản</button>
        </nav>
        <div className="sidebar-profile"><UserAvatar user={user} /><span><strong>{user.full_name || user.username}</strong><small>Học viên</small></span><button className="icon-button" type="button" title="Đăng xuất" aria-label="Đăng xuất" disabled={pendingLogout} onClick={handleLogout}>{pendingLogout ? <LoaderCircle className="spin" size={18} /> : <LogOut size={18} />}</button></div>
      </aside>
      {mobileNav && <button className="nav-backdrop" type="button" aria-label="Đóng menu" onClick={() => setMobileNav(false)} />}

      <div ref={mainRef} className="student-main">
        <header className="student-topbar">
          <button className="icon-button mobile-menu" type="button" aria-label="Mở menu" aria-expanded={mobileNav} onClick={openMobileNav}><Menu size={22} /></button>
          <div><span className="topbar-eyebrow">KHÔNG GIAN HỌC TẬP</span><strong>{view === 'overview' ? 'Tổng quan' : view === 'courses' ? 'Khóa học của tôi' : view === 'join' ? 'Tham gia lớp' : 'Tài khoản'}</strong></div>
          <HeaderProfile user={user} onAccount={() => navigate('account')} />
        </header>

        <div className="student-content">
          {error && <div className="error-banner page-message" role="alert"><AlertCircle size={19} />{error}<button className="icon-button" aria-label="Đóng thông báo" onClick={() => setError('')}><X size={17} /></button></div>}
          {loading ? <div className="dashboard-loading"><LoaderCircle className="spin" size={24} /> Đang tải không gian học tập...</div> : (
            <>
              {view === 'overview' && <Overview user={user} courses={courses} onCourses={() => navigate('courses')} onOpen={openCourse} />}
              {view === 'courses' && <div hidden={!!selectedId}><StudentCoursesView courses={courses} search={search} setSearch={setSearch} onOpen={openCourse} onRefresh={async () => setCourses(await listAllCourses())} onJoin={() => navigate('join')} /></div>}
              {view === 'courses' && selectedId && <CourseDetail key={selectedId} courseId={selectedId} course={selectedCourse?.id === selectedId ? selectedCourse : null} loading={detailLoading} onBack={backToCourses} onClassroomsUpdated={(items) => {
                setSelectedCourse((current) => current?.id === selectedId ? { ...current, my_classrooms: items } : current)
                setCourses((current) => current.map((item) => item.id === selectedId ? { ...item, my_classrooms: items } : item))
              }} onUnavailable={(err) => {
                setCourses((current) => current.filter((item) => item.id !== selectedId))
                setSelectedId((current) => current === selectedId ? null : current)
                setSelectedCourse((current) => current?.id === selectedId ? null : current)
                setError(courseErrorMessage(err))
              }} />}
              {view === 'account' && <ProfileEditor user={user} onUserUpdated={onUserUpdated} onSessionExpired={onSessionExpired} logoutPending={pendingLogout} onLogout={handleLogout} />}
              {view === 'join' && <>
                <div hidden={!!joinedRoom}><StudentEnrollmentPanel onCoursesChanged={async () => setCourses(await listAllCourses())} onOpenClass={openJoinedClass} /></div>
                {joinedRoom && detailLoading && <p role="status">Đang mở lớp học...</p>}
                {joinedRoom && selectedCourse?.id === joinedRoom.course_id && <ClassroomWorkspace key={`${joinedRoom.classroom_id}:${notificationNavigation}`} canManage={false} course={selectedCourse} initialRoom={{ id: joinedRoom.classroom_id, name: joinedRoom.classroom_name }} backLabel="Lớp đã tham gia" onBack={backToJoinedClasses} onCourse={() => openCourse({ id: joinedRoom.course_id })} />}
              </>}
            </>
          )}
        </div>
      </div>
    </main>
  )
}

function Overview({ user, courses, onCourses, onOpen }) {
  const statItems = [
    { label: 'Khóa học của tôi', value: courses.length, icon: LayoutGrid, tone: 'green' },
    { label: 'Sẵn sàng học', value: courses.length, icon: BookOpen, tone: 'coral' },
    { label: 'Đã xuất bản', value: courses.length, icon: Check, tone: 'blue' },
  ]
  return <section className="student-view" aria-labelledby="student-welcome">
    <div className="student-welcome"><div><span className="welcome-note"><span className="note-line" /> CHÀO MỪNG TRỞ LẠI</span><h1 id="student-welcome">Chào {(user.full_name || user.username)}!</h1><p>{courses.length > 0 ? `Bạn đang có ${courses.length} khóa học sẵn sàng để khám phá.` : 'Không gian học tập của bạn đang chờ khóa học đầu tiên.'}</p></div><button className="solid-button" type="button" onClick={onCourses}><BookOpen size={18} /> Xem khóa học</button></div>
    <div className="student-stats-grid">{statItems.map(({ label, value, icon: Icon, tone }) => <article className="student-stat-card" key={label}><span className={`stat-icon ${tone}`}><Icon size={20} /></span><div><strong>{value}</strong><span>{label}</span></div></article>)}</div>
    <section className="student-section"><div className="section-heading"><div><h2>Tiếp tục với khóa học</h2><p>Các khóa học giáo viên đã cấp quyền cho bạn.</p></div>{courses.length > 0 && <button className="text-button" type="button" onClick={onCourses}>Xem tất cả <ChevronRight size={17} /></button>}</div>
      {courses.length === 0 ? <EmptyCourses /> : <div className="student-course-grid">{courses.slice(0, 3).map((course) => <CourseCard course={course} key={course.id} onOpen={() => onOpen(course)} />)}</div>}
    </section>
  </section>
}


function CourseCard({ course, onOpen }) {
  return <article className="student-course-card"><div className="student-course-icon"><BookOpen size={23} /></div><div className="student-course-card-content"><PublishedBadge /><h3>{course.title}</h3><p>{course.description || 'Giáo viên chưa thêm mô tả cho khóa học này.'}</p><ul className="course-class-tags" aria-label="Lớp đang tham gia">{(course.my_classrooms || []).map((item) => <li key={item.id}><GraduationCap size={14} aria-hidden="true" />{item.classroom_name}</li>)}</ul></div><div className="student-course-card-footer"><span>Cập nhật {formatDate(course.updated_at)}</span><button className="outline-button" type="button" onClick={onOpen}>Xem khóa học <ChevronRight size={17} /></button></div></article>
}

function CourseDetail({ course, courseId, loading, onBack, onClassroomsUpdated, onUnavailable }) {
  const [selectedRoom, setSelectedRoom] = useHistoryState(`student.course.${courseId}.classroom`, null)
  if (selectedRoom && course) return <ClassroomWorkspace key={selectedRoom.classroom_id} canManage={false} course={course} initialRoom={{ id: selectedRoom.classroom_id, name: selectedRoom.classroom_name }} onBack={() => setSelectedRoom(null)} onCourse={() => setSelectedRoom(null)} />
  return <section className="student-detail student-course-detail" aria-labelledby={course ? 'student-course-detail-title' : undefined}>
    <button className="back-button" type="button" onClick={onBack}><ArrowLeft size={18} /> Quay lại danh sách</button>
    {loading ? <div className="dashboard-loading"><LoaderCircle className="spin" size={24} /> Đang mở khóa học...</div> : course && <>
      <header className="student-detail-hero"><div className="student-detail-icon"><BookOpen size={27} /></div><div><PublishedBadge /><h1 id="student-course-detail-title">{course.title}</h1></div></header>
      {course.description && <details className="course-description-details" open><summary>Mô tả khóa học</summary><p>{course.description}</p></details>}
      <StudentCourseClassrooms key={course.id} course={course} onOpen={setSelectedRoom} onUpdated={onClassroomsUpdated} onUnavailable={onUnavailable} />
      <details className="course-metadata"><summary>Thông tin khóa học</summary><dl><div><dt>Trạng thái</dt><dd><PublishedBadge /></dd></div><div><dt>Ngày xuất bản</dt><dd>{formatDate(course.published_at)}</dd></div><div><dt>Cập nhật gần nhất</dt><dd>{formatDate(course.updated_at)}</dd></div></dl></details>
    </>}
  </section>
}
