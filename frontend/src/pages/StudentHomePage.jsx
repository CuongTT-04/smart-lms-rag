import StatusNotice from '../components/StatusNotice'
import { useEffect, useRef, useState } from 'react'
import { useHistoryState } from '../hooks/useHistoryState'
import { useOverlayLayer } from '../utils/overlayManager'
import {
  AlertCircle, ArrowLeft, BookOpen, CircleUserRound, Compass,
  DoorOpen, Home, LoaderCircle, LogOut, Menu, Sun, X,
} from 'lucide-react'
import { authErrorMessage } from '../services/auth.service'
import ProfileEditor from '../components/ProfileEditor'
import UserAvatar from '../components/UserAvatar'
import HeaderProfile from '../components/HeaderProfile'
import { StudentEnrollmentPanel } from '../components/EnrollmentPanels'
import StudentCourseClassrooms from '../components/StudentCourseClassrooms'
import StudentCoursesView from '../components/StudentCoursesView'
import StudentDiscoverCourses from '../components/StudentDiscoverCourses'
import ClassroomWorkspace from '../components/ClassroomWorkspace'
import StudentOverview from '../components/StudentOverview'
import { openNotificationTarget } from '../components/notifications/notificationNavigation'
import { courseErrorMessage, getCourse, listAllCourses } from '../services/course.service'

function formatDate(value) {
  if (!value) return 'Chưa cập nhật'
  return new Intl.DateTimeFormat('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' }).format(new Date(value))
}


function PublishedBadge() {
  return <span className="course-status status-published"><span />Đã xuất bản</span>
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
  const dashboardNavigation = useRef(null)
  useEffect(() => () => dashboardNavigation.current?.abort(), [user.id])
  useEffect(() => {
    if (view !== 'overview') dashboardNavigation.current?.abort()
  }, [view])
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

  async function openDashboardTarget(target) {
    dashboardNavigation.current?.abort()
    const controller = new AbortController()
    dashboardNavigation.current = controller
    await openNotificationTarget(target, user, controller.signal)
  }

  function navigate(nextView) {
    dashboardNavigation.current?.abort()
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
    dashboardNavigation.current?.abort()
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
          <button className={view === 'discover' ? 'active' : ''} type="button" onClick={() => navigate('discover')}><Compass size={19} /> Tìm khóa học</button>
          <button className={view === 'join' ? 'active' : ''} type="button" onClick={() => navigate('join')}><DoorOpen size={19} /> Tham gia lớp</button>
          <button className={view === 'account' ? 'active' : ''} type="button" onClick={() => navigate('account')}><CircleUserRound size={19} /> Tài khoản</button>
        </nav>
        <div className="sidebar-profile"><UserAvatar user={user} /><span><strong>{user.full_name || user.username}</strong><small>Học viên</small></span><button className="icon-button" type="button" title="Đăng xuất" aria-label="Đăng xuất" disabled={pendingLogout} onClick={handleLogout}>{pendingLogout ? <LoaderCircle className="spin" size={18} /> : <LogOut size={18} />}</button></div>
      </aside>
      {mobileNav && <button className="nav-backdrop" type="button" aria-label="Đóng menu" onClick={() => setMobileNav(false)} />}

      <div ref={mainRef} className="student-main">
        <header className="student-topbar">
          <button className="icon-button mobile-menu" type="button" aria-label="Mở menu" aria-expanded={mobileNav} onClick={openMobileNav}><Menu size={22} /></button>
          <div><span className="topbar-eyebrow">KHÔNG GIAN HỌC TẬP</span><strong>{view === 'overview' ? 'Tổng quan' : view === 'courses' ? 'Khóa học của tôi' : view === 'discover' ? 'Tìm khóa học' : view === 'join' ? 'Tham gia lớp' : 'Tài khoản'}</strong></div>
          <HeaderProfile user={user} onAccount={() => navigate('account')} />
        </header>

        <div className="student-content">
          {error && <StatusNotice variant="error" className="error-banner page-message" role="alert"><AlertCircle size={19} />{error}<button className="icon-button" aria-label="Đóng thông báo" onClick={() => setError('')}><X size={17} /></button></StatusNotice>}
          {loading ? <div className="dashboard-loading"><LoaderCircle className="spin" size={24} /> Đang tải không gian học tập...</div> : (
            <>
              {view === 'overview' && <StudentOverview user={user} courses={courses} onCourses={() => navigate('courses')} onOpen={openCourse} onOpenTarget={openDashboardTarget} />}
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
              {view === 'discover' && <>
                <div hidden={!!joinedRoom}>
                  <StudentDiscoverCourses
                    onCoursesChanged={async () => setCourses(await listAllCourses())}
                    onOpenClass={openJoinedClass}
                    onJoinByCode={() => navigate('join')}
                  />
                </div>
                {joinedRoom && detailLoading && <p role="status">Đang mở lớp học...</p>}
                {joinedRoom && selectedCourse?.id === joinedRoom.course_id && <ClassroomWorkspace key={`${joinedRoom.classroom_id}:${notificationNavigation}`} canManage={false} course={selectedCourse} initialRoom={{ id: joinedRoom.classroom_id, name: joinedRoom.classroom_name }} backLabel="Tìm khóa học" onBack={backToJoinedClasses} onCourse={() => openCourse({ id: joinedRoom.course_id })} />}
              </>}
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
