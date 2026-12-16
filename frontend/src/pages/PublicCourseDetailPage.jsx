import StatusNotice from '../components/StatusNotice'
import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, BookOpen, CalendarDays, Check, CheckCircle2, ChevronDown, Clock3, FileText, GraduationCap, KeyRound, LoaderCircle, Lock, MessageCircle, RefreshCw, ShieldCheck, Sparkles, UserRound } from 'lucide-react'
import PublicLayout from '../components/PublicLayout'
import { courseErrorMessage, joinPublicClassroom, listMyEnrollments, listMyJoinRequests } from '../services/course.service'
import { describePublicCourseAccess, formatPublishedDate, getPublicCourse, shouldInterceptLink } from '../services/publicCourse.service'

const LEARNING_HIGHLIGHTS = [
  { icon: FileText, title: 'Học liệu theo từng buổi', text: 'Đọc tài liệu giảng dạy, video bài giảng và theo dõi tiến độ hoàn thành ngay trong lớp.' },
  { icon: MessageCircle, title: 'Trợ lý Ayo bám sát học liệu', text: 'Hỏi đáp, tóm tắt và nhận gợi ý ôn tập có dẫn nguồn trực tiếp từ tài liệu của khóa học.' },
  { icon: GraduationCap, title: 'Luyện tập & phản hồi rõ ràng', text: 'Làm bài tập, quiz và xem nhận xét từ giáo viên trong cùng một không gian học tập.' },
]

export default function PublicCourseDetailPage({
  courseId,
  backHref = '/courses',
  onNavigate,
  authenticated = false,
  userRole = '',
  onOpenWorkspace,
}) {
  const [reloadToken, setReloadToken] = useState(0)
  const requestKey = `${courseId}::${reloadToken}`
  const [state, setState] = useState({ key: '', course: null, notFound: false, error: '' })
  const [membership, setMembership] = useState({ enrollments: [], requests: [] })
  const [busyRoomId, setBusyRoomId] = useState('')
  const [joinNotice, setJoinNotice] = useState('')
  const [joinError, setJoinError] = useState('')
  const [roomsExpanded, setRoomsExpanded] = useState(false)
  const busyRef = useRef(false)
  const loading = state.key !== requestKey
  const isStudent = authenticated && userRole === 'STUDENT'

  useEffect(() => {
    const controller = new AbortController()
    getPublicCourse(courseId, controller.signal)
      .then(course => {
        if (controller.signal.aborted) return
        setState({ key: requestKey, course, notFound: false, error: '' })
      })
      .catch(error => {
        if (controller.signal.aborted) return
        if (error?.status === 404) {
          setState({ key: requestKey, course: null, notFound: true, error: '' })
          return
        }
        setState({ key: requestKey, course: null, notFound: false, error: 'Chưa tải được thông tin khóa học. Vui lòng thử lại.' })
      })
    return () => controller.abort()
  }, [courseId, requestKey])

  useEffect(() => {
    if (!isStudent) return
    const controller = new AbortController()
    Promise.all([listMyEnrollments(controller.signal), listMyJoinRequests(controller.signal)])
      .then(([enrollments, requests]) => {
        if (!controller.signal.aborted) setMembership({ enrollments, requests })
      })
      .catch(() => {})
    return () => controller.abort()
  }, [isStudent, reloadToken])

  useEffect(() => {
    if (state.key === requestKey && state.course?.title) {
      document.title = `OHAYO | ${state.course.title}`
    }
  }, [state.key, state.course, requestKey])

  function navigateTo(href) {
    if (onNavigate) onNavigate(href)
    else window.location.assign(href)
  }

  async function handlePublicJoin(room) {
    if (busyRef.current || !isStudent) return
    busyRef.current = true
    setBusyRoomId(room.id)
    setJoinError('')
    setJoinNotice('')
    try {
      const result = await joinPublicClassroom(courseId, room.id, {})
      setJoinNotice(
        result.status === 'ENROLLED'
          ? `Bạn đã tham gia lớp "${room.name}" thành công. Bạn có thể vào không gian học tập ngay.`
          : `Đã gửi yêu cầu tham gia lớp "${room.name}", đang chờ giáo viên xét duyệt.`
      )
      const [enrollments, requests] = await Promise.all([listMyEnrollments(), listMyJoinRequests()])
      setMembership({ enrollments, requests })
    } catch (err) {
      setJoinError(courseErrorMessage(err))
    } finally {
      setBusyRoomId('')
      busyRef.current = false
    }
  }

  const course = state.key === requestKey ? state.course : null
  const access = course ? describePublicCourseAccess(course) : null
  const published = course ? formatPublishedDate(course.published_at) : ''
  const classrooms = Array.isArray(course?.public_classrooms) ? course.public_classrooms : []
  const nextParam = encodeURIComponent(`/courses/${courseId}`)
  const loginHref = `/login?next=${nextParam}`
  const registerHref = `/register?role=STUDENT&next=${nextParam}`

  const enrolledRooms = new Set(
    membership.enrollments
      .filter(item => item.status === 'ACTIVE' || item.status === 'COMPLETED')
      .map(item => item.classroom_id)
  )
  const pendingRooms = new Set(
    membership.requests
      .filter(item => item.status === 'PENDING')
      .map(item => item.classroom_id)
  )
  const primaryRooms = classrooms.slice(0, 4)
  const extraRooms = classrooms.slice(4)

  function renderDetailRoom(room, index) {
    const joined = enrolledRooms.has(room.id)
    const pending = pendingRooms.has(room.id)
    const busy = busyRoomId === room.id
    return (
      <li key={room.id || `${room.name}-${index}`} className="pc-room-item">
        <div>
          <strong>{room.name}</strong>
          <span>
            {room.require_approval
              ? 'Lớp công khai · Gửi yêu cầu để giáo viên xét duyệt'
              : 'Lớp công khai · Học viên tự tham gia vào học ngay'}
          </span>
        </div>
        <div className="discover-room-actions">
          {isStudent ? (
            joined ? (
              <button type="button" className="lp-button discover-btn" onClick={onOpenWorkspace}>
                Vào học ngay<ArrowRight size={15} />
              </button>
            ) : pending ? (
              <span className="pc-pill pc-pill-approval"><Clock3 size={13} /> Đang chờ duyệt</span>
            ) : (
              <button
                type="button"
                className={`lp-button discover-btn${room.require_approval ? ' lp-button-outline' : ''}`}
                disabled={Boolean(busyRoomId)}
                onClick={() => handlePublicJoin(room)}
              >
                {busy && <LoaderCircle size={15} className="spin" />}
                {room.require_approval ? 'Gửi yêu cầu tham gia' : 'Tham gia ngay'}
              </button>
            )
          ) : (
            <span className={`pc-pill ${room.require_approval ? 'pc-pill-approval' : 'pc-pill-open'}`}>
              {room.require_approval ? 'Cần duyệt' : 'Mở đăng ký'}
            </span>
          )}
        </div>
      </li>
    )
  }

  return (
    <PublicLayout
      activeNav="courses"
      onNavigate={onNavigate}
      authenticated={authenticated}
      onOpenWorkspace={onOpenWorkspace}
    >
      <section className="pc-detail-section">
        <div className="lp-wrap">
          <nav className="pc-breadcrumb" aria-label="Đường dẫn">
            <a
              href="/"
              onClick={event => {
                if (!onNavigate || !shouldInterceptLink(event)) return
                event.preventDefault()
                navigateTo('/')
              }}
            >
              Trang chủ
            </a>
            <span aria-hidden="true">/</span>
            <a
              href={backHref}
              onClick={event => {
                if (!onNavigate || !shouldInterceptLink(event)) return
                event.preventDefault()
                navigateTo(backHref)
              }}
            >
              Khóa học công khai
            </a>
            {course?.title && (
              <>
                <span aria-hidden="true">/</span>
                <span aria-current="page">{course.title}</span>
              </>
            )}
          </nav>

          {loading ? (
            <div className="pc-detail-grid" role="status" aria-label="Đang tải thông tin khóa học">
              <div className="pc-detail-main pc-detail-skeleton" aria-hidden="true">
                <div className="pc-skel pc-skel-pill" />
                <div className="pc-skel pc-skel-heading" />
                <div className="pc-skel pc-skel-line" />
                <div className="pc-skel pc-skel-line" />
                <div className="pc-skel pc-skel-line short" />
              </div>
              <div className="pc-join-panel pc-detail-skeleton" aria-hidden="true">
                <div className="pc-skel pc-skel-title" />
                <div className="pc-skel pc-skel-line" />
                <div className="pc-skel pc-skel-btn" />
              </div>
            </div>
          ) : state.notFound ? (
            <div className="pc-state-box">
              <span className="pc-state-icon" aria-hidden="true"><Lock size={26} /></span>
              <h1>Khóa học không tồn tại hoặc không còn công khai</h1>
              <p>Khóa học có thể đã chuyển sang chế độ riêng tư, đang ở trạng thái nháp hoặc đường dẫn không chính xác.</p>
              <div className="pc-state-actions">
                <a
                  href="/courses"
                  className="lp-button"
                  onClick={event => {
                    if (!onNavigate || !shouldInterceptLink(event)) return
                    event.preventDefault()
                    navigateTo('/courses')
                  }}
                >
                  <ArrowLeft size={17} aria-hidden="true" />
                  Quay lại danh mục khóa học
                </a>
              </div>
            </div>
          ) : state.error ? (
            <StatusNotice variant="error" className="pc-state-box pc-state-error" role="alert">
              <p>{state.error}</p>
              <button
                type="button"
                className="lp-button lp-button-outline"
                onClick={() => setReloadToken(value => value + 1)}
              >
                <RefreshCw size={16} aria-hidden="true" />
                Thử tải lại
              </button>
            </StatusNotice>
          ) : course ? (
            <>
              <a
                href={backHref}
                className="pc-back-link"
                onClick={event => {
                  if (!onNavigate || !shouldInterceptLink(event)) return
                  event.preventDefault()
                  navigateTo(backHref)
                }}
              >
                <ArrowLeft size={16} aria-hidden="true" />
                Quay lại danh sách khóa học
              </a>

              <div className="pc-detail-grid">
                <div className="pc-detail-main">
                  <div className="pc-detail-header">
                    <span className={`pc-pill pc-pill-${access.tone}`}>{access.badge}</span>
                    <h1>{course.title}</h1>
                    <div className="pc-detail-meta">
                      <span>
                        <UserRound size={16} aria-hidden="true" />
                        Giáo viên phụ trách: <strong>{course.teacher_name || 'Giáo viên OHAYO'}</strong>
                      </span>
                      {published && (
                        <span>
                          <CalendarDays size={16} aria-hidden="true" />
                          Công bố: {published}
                        </span>
                      )}
                      <span>
                        <BookOpen size={16} aria-hidden="true" />
                        {course.open_classroom_count > 0
                          ? `${course.open_classroom_count} lớp công khai đang mở`
                          : 'Chưa có lớp công khai đang mở'}
                      </span>
                    </div>
                  </div>

                  <section className="pc-detail-block" aria-labelledby="pc-intro-title">
                    <h2 id="pc-intro-title">Giới thiệu khóa học</h2>
                    <p className="pc-detail-description">
                      {course.description || 'Giáo viên chưa bổ sung mô tả chi tiết cho khóa học này.'}
                    </p>
                  </section>

                  <section className="pc-detail-block" aria-labelledby="pc-rooms-title">
                    <h2 id="pc-rooms-title">Các lớp công khai đang nhận đăng ký</h2>
                    {joinError && <StatusNotice variant="error" className="error-banner" role="alert" style={{ marginBottom: 14 }}>{joinError}</StatusNotice>}
                    {joinNotice && <StatusNotice className="success-banner" role="status" style={{ marginBottom: 14 }}><Check size={17} />{joinNotice}</StatusNotice>}
                    {classrooms.length > 0 ? (
                      <>
                        <ul className="pc-room-list">
                          {primaryRooms.map(renderDetailRoom)}
                        </ul>
                        {extraRooms.length > 0 && (
                          <>
                            <div
                              id="pc-extra-rooms"
                              className={`discover-rooms-collapse${roomsExpanded ? ' is-open' : ''}`}
                              aria-hidden={!roomsExpanded}
                            >
                              <div className="discover-rooms-collapse-inner">
                                <ul className="pc-room-list pc-room-list-extra">
                                  {extraRooms.map(renderDetailRoom)}
                                </ul>
                              </div>
                            </div>
                            <button
                              type="button"
                              className={`discover-toggle-rooms${roomsExpanded ? ' is-open' : ''}`}
                              aria-expanded={roomsExpanded}
                              aria-controls="pc-extra-rooms"
                              onClick={() => setRoomsExpanded(current => !current)}
                            >
                              <span>{roomsExpanded ? 'Thu gọn danh sách lớp' : `Xem thêm ${extraRooms.length} lớp khác`}</span>
                              <ChevronDown size={16} aria-hidden="true" />
                            </button>
                          </>
                        )}
                      </>
                    ) : (
                      <p className="pc-muted-copy">
                        Hiện chưa có lớp công khai nào đang bật đăng ký. Bạn vẫn có thể tạo tài khoản trước và tham gia khi giáo viên mở lớp.
                      </p>
                    )}
                  </section>

                  <section className="pc-detail-block" aria-labelledby="pc-experience-title">
                    <h2 id="pc-experience-title">Khi tham gia khóa học trên OHAYO</h2>
                    <div className="pc-highlights-grid">
                      {LEARNING_HIGHLIGHTS.map(({ icon: Icon, title, text }) => (
                        <div className="pc-highlight-item" key={title}>
                          <span className="pc-highlight-icon" aria-hidden="true"><Icon size={20} /></span>
                          <div>
                            <h3>{title}</h3>
                            <p>{text}</p>
                          </div>
                        </div>
                      ))}
                    </div>
                  </section>
                </div>

                <aside className="pc-join-panel" aria-label="Điều kiện tham gia khóa học">
                  <div className="pc-join-head">
                    <span className="pc-join-icon" aria-hidden="true"><KeyRound size={22} /></span>
                    <div>
                      <h2>Điều kiện tham gia</h2>
                      <span>Phạm vi truy cập theo lớp học</span>
                    </div>
                  </div>

                  <p className="pc-join-copy">{access.detail}</p>

                  <ul className="pc-join-points">
                    <li>
                      <CheckCircle2 size={16} aria-hidden="true" />
                      <span>Miễn phí cho tài khoản học viên hợp lệ</span>
                    </li>
                    <li>
                      <CheckCircle2 size={16} aria-hidden="true" />
                      <span>Học liệu và trợ lý Ayo mở ngay sau khi được ghi danh vào lớp</span>
                    </li>
                    <li>
                      <Sparkles size={16} aria-hidden="true" />
                      <span>Xem giới thiệu chưa tự cấp quyền đọc tài liệu nội bộ</span>
                    </li>
                  </ul>

                  <div className="pc-join-actions">
                    {authenticated && onOpenWorkspace ? (
                      <button type="button" className="lp-button" onClick={onOpenWorkspace}>
                        Vào không gian học tập<ArrowRight size={17} aria-hidden="true" />
                      </button>
                    ) : (
                      <>
                        <a href={loginHref} className="lp-button">
                          Đăng nhập để tham gia<ArrowRight size={17} aria-hidden="true" />
                        </a>
                        <a href={registerHref} className="lp-button lp-button-outline">
                          Chưa có tài khoản? Đăng ký học viên
                        </a>
                      </>
                    )}
                  </div>

                  <p className="pc-join-note">
                    <ShieldCheck size={15} aria-hidden="true" />
                    <span>Lớp công khai có thể tham gia trực tiếp sau khi đăng nhập; lớp riêng tư yêu cầu mã lớp từ giáo viên.</span>
                  </p>
                </aside>
              </div>
            </>
          ) : null}
        </div>
      </section>
    </PublicLayout>
  )
}
