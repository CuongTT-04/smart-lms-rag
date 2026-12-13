import StatusNotice from './StatusNotice'
import { useContext, useEffect, useRef, useState } from 'react'
import { ArrowRight, Bell, BookOpen, CalendarClock, CheckCheck, ChevronRight, ClipboardList, GraduationCap, RefreshCw } from 'lucide-react'
import { getStudentDashboard, courseErrorMessage } from '../services/course.service'
import NotificationContext from './notifications/NotificationContext'
import './student-overview.css'

const dateText = value => value ? new Date(value).toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : ''
const smoothScroll = node => node?.scrollIntoView?.({ behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' })

export default function StudentOverview({ user, courses, onCourses, onOpen, onOpenTarget }) {
  const notices = useContext(NotificationContext)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [actionError, setActionError] = useState('')
  const [revision, setRevision] = useState(0)
  const [opening, setOpening] = useState('')
  const [allTasks, setAllTasks] = useState(false)
  const [dueOnly, setDueOnly] = useState(false)
  const tasksPanel = useRef(null), resultsPanel = useRef(null), coursesPanel = useRef(null)
  const actionLock = useRef(false)
  const actionController = useRef(null)
  useEffect(() => () => actionController.current?.abort(), [user.id])
  useEffect(() => {
    const controller = new AbortController()
    getStudentDashboard(controller.signal).then(value => {
      if (!controller.signal.aborted) { setData(value); setError(''); setLoading(false) }
    }).catch(() => { if (!controller.signal.aborted) { setError('Không tải được tổng quan học tập. Bạn vẫn có thể mở các khóa học bên dưới.'); setLoading(false) } })
    return () => controller.abort()
  }, [user.id, revision, notices?.inbox])
  useEffect(() => {
    function refresh() { if (document.visibilityState !== 'hidden') setRevision(value => value + 1) }
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', refresh)
    return () => { window.removeEventListener('focus', refresh); document.removeEventListener('visibilitychange', refresh) }
  }, [])
  async function open(item, key, notificationIds = []) {
    if (actionLock.current) return
    const controller = new AbortController()
    actionController.current = controller
    actionLock.current = true; setOpening(key); setActionError('')
    try {
      // Opening uses the same authenticated course/session navigation as the inbox.
      for (const id of notificationIds) {
        if (controller.signal.aborted) return
        await notices?.read?.(id)
      }
      if (controller.signal.aborted) return
      await onOpenTarget(item)
    } catch (failure) { setActionError(failure.message || courseErrorMessage(failure)) }
    finally { actionLock.current = false; setOpening('') }
  }
  const recent = data?.continue_learning
  const tasks = (data?.tasks || []).filter(item => !dueOnly || item.due_soon)
  function selectStat(event) {
    const key = event.currentTarget.dataset.stat
    if (key === 'active_classes') smoothScroll(coursesPanel.current)
    else if (key === 'new_results') smoothScroll(resultsPanel.current)
    else { setDueOnly(key === 'due_soon'); smoothScroll(tasksPanel.current) }
  }
  const stats = [
    { key: 'active_classes', label: 'Lớp đang học', icon: GraduationCap },
    { key: 'tasks', label: 'Bài cần làm', icon: ClipboardList },
    { key: 'due_soon', label: 'Sắp đến hạn · 7 ngày', icon: CalendarClock },
    { key: 'new_results', label: 'Kết quả mới', icon: CheckCheck, title: 'Số bài có thông báo điểm hoặc nhận xét chưa đọc' },
  ]
  return <section className="student-view student-overview" aria-labelledby="student-welcome">
    <div className="student-welcome"><div><span className="welcome-note"><span className="note-line" /> CHÀO MỪNG TRỞ LẠI</span><h1 id="student-welcome">Chào {user.full_name || user.username}!</h1><p>Tiếp nối buổi học, theo dõi hạn nộp và xem phản hồi của giáo viên.</p></div><button className="outline-button overview-refresh" type="button" onClick={() => setRevision(value => value + 1)}><RefreshCw size={16} />Cập nhật</button></div>
    {error && <StatusNotice variant="error" className="overview-error" role="alert">{error}<button type="button" className="text-button" onClick={() => setRevision(value => value + 1)}>Thử lại</button></StatusNotice>}
    {actionError && <StatusNotice variant="error" className="overview-error" role="alert">{actionError}</StatusNotice>}
    <div className="student-stats-grid overview-stats">{stats.map(({ key, label, icon: Icon, title }) => <button className="student-stat-card overview-stat" type="button" key={key} data-stat={key} onClick={selectStat} disabled={!data} title={title}><span className="stat-icon green"><Icon size={20} /></span><span><strong>{data?.stats[key] ?? '—'}</strong><span>{label}</span></span></button>)}</div>
    {loading && <p className="overview-muted" role="status">Đang tải tiến độ và công việc của bạn…</p>}
    <div className="overview-columns"><div className="overview-main-column">
      <section className="overview-panel overview-resume" aria-labelledby="overview-resume-title"><div className="overview-panel-heading"><span className="overview-kicker"><BookOpen size={16} /> BUỔI HỌC CỦA BẠN</span><span className="overview-soft-tag">{recent?.last_opened_at ? 'Đã mở gần đây' : 'Sẵn sàng bắt đầu'}</span></div><h2 id="overview-resume-title">Tiếp tục học</h2>{recent ? <><h3>{recent.title}</h3><p>{recent.course_title} · {recent.classroom_name}</p>{recent.last_opened_at && <small>Mở gần nhất {dateText(recent.last_opened_at)}</small>}<button className="solid-button" type="button" disabled={!!opening} onClick={() => open(recent.target, 'resume')}>{opening === 'resume' ? 'Đang mở…' : recent.last_opened_at ? 'Tiếp tục học' : 'Bắt đầu học'}<ArrowRight size={17} /></button></> : <><p>{data ? 'Mở một buổi học để lần sau quay lại ngay tại đây.' : 'Buổi học gần nhất sẽ hiển thị khi tải xong dữ liệu.'}</p><button className="outline-button" type="button" onClick={onCourses}>Xem khóa học<ChevronRight size={16} /></button></>}</section>
      <section className="student-section overview-courses" ref={coursesPanel} aria-labelledby="overview-courses-title"><div className="section-heading"><div><h2 id="overview-courses-title">Khóa học của tôi</h2><p>Các khóa học đã tham gia</p></div>{courses.length > 0 && <button className="text-button" type="button" onClick={onCourses}>Xem tất cả<ChevronRight size={16} /></button>}</div>{courses.length ? <div className="overview-course-list">{courses.slice(0, 5).map(course => <CourseCard key={course.id} course={course} classrooms={data?.classrooms.filter(room => room.course_id === course.id)} onOpen={() => onOpen(course)} />)}</div> : <div className="student-empty"><GraduationCap size={30} aria-hidden="true" /><h3>Chưa có khóa học</h3><p>Bạn chưa tham gia khóa học nào.</p><button className="outline-button" type="button" onClick={onCourses}>Xem khóa học</button></div>}</section>
    </div><aside className="overview-side-column" aria-label="Công việc và cập nhật học tập">
      <section className="overview-panel" ref={tasksPanel} aria-labelledby="overview-tasks-title"><div className="overview-panel-heading"><h2 id="overview-tasks-title">Việc cần làm</h2><ClipboardList size={18} aria-hidden="true" /></div>{!!data?.tasks.length && <div className="overview-filters" aria-label="Lọc việc cần làm"><button className={!dueOnly ? 'active' : ''} type="button" aria-pressed={!dueOnly} onClick={() => setDueOnly(false)}>Tất cả</button><button className={dueOnly ? 'active' : ''} type="button" aria-pressed={dueOnly} onClick={() => setDueOnly(true)}>Trong 7 ngày</button></div>}{!tasks.length ? <p className="overview-muted">{data ? dueOnly ? 'Không có bài chưa nộp đến hạn trong 7 ngày tới.' : 'Bạn đã xử lý hết các bài cần làm.' : 'Đang chờ dữ liệu bài tập.'}</p> : <><ul className="overview-feed">{tasks.slice(0, allTasks ? undefined : 5).map(item => <li key={item.assessment_id}><span className={`overview-soft-tag${item.is_overdue ? ' overdue' : ''}`}>{item.is_overdue ? 'Đã hết hạn' : item.status === 'DRAFT' ? 'Đang làm' : 'Chưa nộp'}</span><h3>{item.title}</h3><p>{item.classroom_name}</p><time dateTime={item.due_at}>Hạn {dateText(item.due_at)}</time><button className="text-button" type="button" disabled={!!opening} onClick={() => open(item.target, item.assessment_id)}>{item.is_overdue ? 'Xem bài' : item.status === 'DRAFT' ? 'Tiếp tục bài' : 'Làm bài'}<ChevronRight size={15} /></button></li>)}</ul>{tasks.length > 5 && <button className="text-button" type="button" onClick={() => setAllTasks(value => !value)}>{allTasks ? 'Thu gọn' : `Xem thêm ${tasks.length - 5} bài`}</button>}</>}</section>
      <section className="overview-panel" ref={resultsPanel} aria-labelledby="overview-results-title"><div className="overview-panel-heading"><h2 id="overview-results-title">Điểm & nhận xét mới</h2><CheckCheck size={18} aria-hidden="true" /></div><p className="overview-caption">Kết quả đã được công bố cho bạn.</p>{data?.results.length ? <ul className="overview-feed">{data.results.map(item => <li key={item.attempt_id}><div className="overview-result-heading"><h3>{item.title}</h3>{item.score !== null && <strong className="overview-score">{item.score}/10</strong>}</div><p>{item.classroom_name} · Lượt {item.number}{item.unread && <span className="overview-unread">Chưa đọc</span>}</p>{item.feedback && <p className="overview-feedback">{item.feedback}</p>}<button className="text-button" type="button" aria-label={`Xem kết quả: ${item.title}`} disabled={!!opening} onClick={() => open(item.target, item.attempt_id, item.notification_ids)}>Xem kết quả<ChevronRight size={15} /></button></li>)}</ul> : <p className="overview-muted">{data ? 'Chưa có điểm hoặc nhận xét được công bố.' : 'Đang chờ dữ liệu kết quả.'}</p>}</section>
      <section className="overview-panel" aria-labelledby="overview-notices-title"><div className="overview-panel-heading"><h2 id="overview-notices-title">Thông báo gần đây</h2><Bell size={18} aria-hidden="true" /></div>{notices?.inbox?.results?.length ? <ul className="overview-notices">{notices.inbox.results.slice(0, 5).map(item => <li key={item.id}><button type="button" className={item.read_at ? '' : 'unread'} onClick={() => notices.open(item)}><strong>{item.title}</strong>{item.body && <span>{item.body}</span>}<time dateTime={item.created_at}>{dateText(item.created_at)}</time></button></li>)}</ul> : <p className="overview-muted">{notices?.error ? 'Chưa tải được thông báo. Bạn có thể thử lại từ biểu tượng chuông.' : 'Chưa có thông báo mới.'}</p>}</section>
    </aside></div>
  </section>
}

function CourseCard({ course, classrooms, onOpen }) {
  const teachers = [...new Set((classrooms || []).map(room => room.teacher_name).filter(Boolean))]
  return <article className="overview-course-card">
    <div className="overview-course-heading"><span className="student-course-icon"><BookOpen size={22} aria-hidden="true" /></span><div><h3>{course.title}</h3><p>{course.description || 'Giáo viên chưa thêm mô tả cho khóa học này.'}</p>{!classrooms?.length && <ul className="course-class-tags" aria-label="Lớp đang tham gia">{(course.my_classrooms || []).map(item => <li key={item.id}>{item.classroom_name}</li>)}</ul>}</div></div>
    <div className="overview-course-meta">
      {!!teachers.length && <p className="overview-course-teacher">Giáo viên: {teachers.join(', ')}</p>}
      {!!classrooms?.length && <ul className="overview-course-progress">{classrooms.map(room => <li key={room.classroom_id}>
        {classrooms.length > 1 && <span className="overview-progress-class" title={room.classroom_name}>{room.classroom_name}</span>}
        <div className="overview-progress-summary">
          {room.progress.has_activities ? <><span className="overview-progress-ring" role="progressbar" aria-label={`Tiến độ ${room.classroom_name}`} aria-valuenow={room.progress.percent} aria-valuemin={0} aria-valuemax={100} aria-valuetext={`${room.progress.completed_activities}/${room.progress.total_activities} hoạt động hoàn thành`}><svg viewBox="0 0 32 32" aria-hidden="true"><circle className="overview-ring-track" cx="16" cy="16" r="13" /><circle className="overview-ring-value" cx="16" cy="16" r="13" pathLength="100" strokeDasharray={`${room.progress.percent} 100`} opacity={room.progress.percent > 0 ? 1 : 0} /></svg></span><span title="Hoạt động đã hoàn thành / tổng số hoạt động">{room.progress.completed_activities}/{room.progress.total_activities}</span><span>{room.completed ? 'Đã hoàn thành' : 'Đang học'}</span></> : <span className="overview-muted">Chưa có hoạt động</span>}
        </div>
      </li>)}</ul>}
      <button className="outline-button" type="button" onClick={onOpen}>Xem khóa học<ChevronRight size={16} /></button>
    </div>
  </article>
}
