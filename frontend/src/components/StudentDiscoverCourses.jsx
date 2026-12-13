import StatusNotice from './StatusNotice'
import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft, ArrowRight, BookOpen, CalendarDays, Check, ChevronDown, Clock3, Compass,
  DoorOpen, GraduationCap, LoaderCircle, RefreshCw, Search, Send, UserRound, X,
} from 'lucide-react'
import {
  courseErrorMessage, joinPublicClassroom, listMyEnrollments, listMyJoinRequests,
} from '../services/course.service'
import {
  describePublicCourseAccess, formatPublishedDate, searchPublicCourses,
} from '../services/publicCourse.service'
import '../pages/public-courses.css'

const PAGE_SIZE = 8
const DEBOUNCE_MS = 250
const DEFAULT_VISIBLE_ROOMS = 2

export default function StudentDiscoverCourses({ onCoursesChanged, onOpenClass, onJoinByCode }) {
  const [searchInput, setSearchInput] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [onlyOpen, setOnlyOpen] = useState(false)
  const [page, setPage] = useState(1)
  const [reloadToken, setReloadToken] = useState(0)
  const [expandedCourses, setExpandedCourses] = useState({})

  const requestKey = `${debouncedQuery}::${page}::${reloadToken}`
  const [catalog, setCatalog] = useState({ key: '', rows: [], count: 0, next: false, error: '' })
  const [membership, setMembership] = useState({ loaded: false, enrollments: [], requests: [] })
  const [busyRoomId, setBusyRoomId] = useState('')
  const [requestDraft, setRequestDraft] = useState(null)
  const [notice, setNotice] = useState('')
  const [actionError, setActionError] = useState('')
  const busyRef = useRef(false)

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(searchInput.trim())
      setPage(1)
    }, DEBOUNCE_MS)
    return () => window.clearTimeout(timer)
  }, [searchInput])

  useEffect(() => {
    const controller = new AbortController()
    searchPublicCourses({ q: debouncedQuery, page, pageSize: PAGE_SIZE, signal: controller.signal })
      .then((data) => {
        if (controller.signal.aborted) return
        setCatalog({ key: requestKey, rows: data.results, count: data.count, next: data.next, error: '' })
      })
      .catch(() => {
        if (controller.signal.aborted) return
        setCatalog({
          key: requestKey,
          rows: [],
          count: 0,
          next: false,
          error: 'Chưa tải được danh sách khóa học công khai. Vui lòng thử lại.',
        })
      })
    return () => controller.abort()
  }, [debouncedQuery, page, requestKey])

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([listMyEnrollments(controller.signal), listMyJoinRequests(controller.signal)])
      .then(([enrollments, requests]) => {
        if (controller.signal.aborted) return
        setMembership({ loaded: true, enrollments, requests })
      })
      .catch(() => {
        if (controller.signal.aborted) return
        setMembership((current) => ({ ...current, loaded: true }))
      })
    return () => controller.abort()
  }, [reloadToken])

  const loading = catalog.key !== requestKey
  const totalPages = Math.max(1, Math.ceil(catalog.count / PAGE_SIZE))

  const activeEnrollmentByRoom = new Map()
  for (const item of membership.enrollments) {
    if (item.status === 'ACTIVE' || item.status === 'COMPLETED') {
      activeEnrollmentByRoom.set(item.classroom_id, item)
    }
  }
  const pendingRequestByRoom = new Map()
  for (const item of membership.requests) {
    if (item.status === 'PENDING') {
      pendingRequestByRoom.set(item.classroom_id, item)
    }
  }

  const visibleRows = onlyOpen
    ? catalog.rows.filter((course) => Number(course.open_classroom_count || 0) > 0)
    : catalog.rows

  function toggleCourseRooms(courseId) {
    setExpandedCourses((current) => ({ ...current, [courseId]: !current[courseId] }))
  }

  function prioritizeRooms(rooms) {
    const needle = debouncedQuery.toLocaleLowerCase('vi')
    return rooms
      .map((room, index) => {
        const rank = activeEnrollmentByRoom.has(room.id)
          ? 0
          : pendingRequestByRoom.has(room.id)
            ? 1
            : needle && room.name.toLocaleLowerCase('vi').includes(needle)
              ? 2
              : 3
        return { room, rank, index }
      })
      .sort((a, b) => (a.rank - b.rank) || (a.index - b.index))
      .map((entry) => entry.room)
  }

  async function refreshAll() {
    setActionError('')
    setNotice('')
    setReloadToken((value) => value + 1)
  }

  async function submitJoin(course, room, message = '') {
    if (busyRef.current) return
    busyRef.current = true
    setBusyRoomId(room.id)
    setActionError('')
    setNotice('')
    try {
      const result = await joinPublicClassroom(course.id, room.id, message ? { message } : {})
      setRequestDraft(null)
      if (result.status === 'ENROLLED') {
        setNotice(`Bạn đã tham gia lớp "${room.name}" thành công.`)
      } else {
        setNotice(`Đã gửi yêu cầu tham gia lớp "${room.name}", đang chờ giáo viên xét duyệt.`)
      }
      const [enrollments, requests] = await Promise.all([listMyEnrollments(), listMyJoinRequests()])
      setMembership({ loaded: true, enrollments, requests })
      await onCoursesChanged?.()
    } catch (err) {
      setActionError(courseErrorMessage(err))
    } finally {
      setBusyRoomId('')
      busyRef.current = false
    }
  }

  function renderRoomItem(course, room) {
    const enrollment = activeEnrollmentByRoom.get(room.id)
    const pending = pendingRequestByRoom.get(room.id)
    const isBusy = busyRoomId === room.id
    const isDrafting = requestDraft?.roomId === room.id
    return (
      <li key={room.id} className="discover-room-row">
        <div className="discover-room-main">
          <div className="discover-room-text">
            <strong>{room.name}</strong>
            <small>
              {room.require_approval
                ? 'Lớp công khai · Cần giáo viên duyệt trước khi vào học'
                : 'Lớp công khai · Tự tham gia vào học ngay'}
            </small>
          </div>
          <div className="discover-room-actions">
            {enrollment ? (
              <>
                <span className="request-state enrollment-active">
                  <Check size={14} /> Đã tham gia
                </span>
                <button
                  type="button"
                  className="solid-button discover-btn"
                  onClick={() => onOpenClass(enrollment)}
                >
                  Mở lớp học <ArrowRight size={16} />
                </button>
              </>
            ) : pending ? (
              <>
                <span className="request-state request-pending">
                  <Clock3 size={14} /> Chờ duyệt
                </span>
                <button
                  type="button"
                  className="outline-button discover-btn"
                  onClick={onJoinByCode}
                >
                  Xem yêu cầu
                </button>
              </>
            ) : room.require_approval ? (
              <button
                type="button"
                className="outline-button discover-btn"
                disabled={Boolean(busyRoomId)}
                onClick={() => setRequestDraft(isDrafting ? null : { courseId: course.id, roomId: room.id, message: '' })}
              >
                {isDrafting ? 'Đóng' : 'Gửi yêu cầu tham gia'}
              </button>
            ) : (
              <button
                type="button"
                className="solid-button discover-btn"
                disabled={Boolean(busyRoomId)}
                onClick={() => submitJoin(course, room)}
              >
                {isBusy ? <LoaderCircle size={16} className="spin" /> : <ArrowRight size={16} />}
                Tham gia ngay
              </button>
            )}
          </div>
        </div>

        {isDrafting && (
          <form
            className="discover-request-form"
            onSubmit={(event) => {
              event.preventDefault()
              submitJoin(course, room, requestDraft.message.trim())
            }}
          >
            <label>
              <span>Lời nhắn gửi giáo viên (tùy chọn)</span>
              <textarea
                rows={2}
                maxLength={2000}
                value={requestDraft.message}
                onChange={(event) => setRequestDraft((current) => ({ ...current, message: event.target.value }))}
                placeholder="Ví dụ: Em là sinh viên lớp CNTT K68, xin phép tham gia lớp học..."
              />
            </label>
            <div className="discover-request-actions">
              <button type="button" className="outline-button discover-btn" disabled={isBusy} onClick={() => setRequestDraft(null)}>
                Hủy
              </button>
              <button type="submit" className="solid-button discover-btn" disabled={isBusy}>
                {isBusy ? <LoaderCircle size={16} className="spin" /> : <Send size={15} />}
                Xác nhận gửi yêu cầu
              </button>
            </div>
          </form>
        )}
      </li>
    )
  }

  return (
    <section className="my-courses-workspace discover-workspace" aria-labelledby="student-discover-title">
      <header className="join-heading">
        <div className="join-title">
          <Compass size={25} aria-hidden="true" />
          <h1 id="student-discover-title">Tìm khóa học</h1>
        </div>
        <div className="my-courses-actions">
          <button
            className="outline-button join-refresh"
            type="button"
            disabled={loading}
            onClick={refreshAll}
            aria-label="Làm mới khóa học công khai"
          >
            {loading ? <LoaderCircle size={17} className="spin" /> : <RefreshCw size={17} />}
            Làm mới
          </button>
          <button className="solid-button" type="button" onClick={onJoinByCode}>
            <DoorOpen size={18} /> Nhập mã lớp
          </button>
        </div>
      </header>

      <p className="discover-intro">
        Tìm kiếm khóa học và lớp học công khai đang mở trên OHAYO. Bạn có thể tham gia trực tiếp lớp công khai hoặc gửi yêu cầu xét duyệt mà không cần mã lớp.
      </p>

      {actionError && <StatusNotice variant="error" className="error-banner join-feedback" role="alert">{actionError}</StatusNotice>}
      {notice && <StatusNotice className="success-banner join-feedback" role="status"><Check size={18} />{notice}</StatusNotice>}

      <div className="join-tabs" role="tablist" aria-label="Bộ lọc khóa học công khai">
        <button
          type="button"
          role="tab"
          aria-selected={!onlyOpen}
          onClick={() => setOnlyOpen(false)}
        >
          <span>Tất cả khóa công khai</span>
          <span className="join-count">{catalog.count}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={onlyOpen}
          onClick={() => setOnlyOpen(true)}
        >
          <span>Đang mở lớp</span>
        </button>
      </div>

      <div className="join-list-toolbar">
        <label className="join-search discover-search-field">
          <Search size={18} aria-hidden="true" />
          <span className="sr-only">Tìm khóa học hoặc lớp công khai</span>
          <input
            type="search"
            value={searchInput}
            maxLength={120}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="Tìm theo tên khóa học, mô tả hoặc tên lớp công khai..."
          />
          {searchInput && (
            <button
              type="button"
              className="discover-clear-input"
              aria-label="Xóa từ khóa"
              onClick={() => { setSearchInput(''); setDebouncedQuery(''); setPage(1) }}
            >
              <X size={15} aria-hidden="true" />
            </button>
          )}
        </label>
        <span className="join-result-count" role="status">
          {loading ? 'Đang tìm...' : `${onlyOpen ? visibleRows.length : catalog.count} khóa học công khai`}
        </span>
      </div>

      {loading ? (
        <div className="dashboard-loading" role="status">
          <LoaderCircle className="spin" size={22} /> Đang tải danh sách khóa học công khai...
        </div>
      ) : catalog.error ? (
        <StatusNotice variant="error" className="join-empty" role="alert">
          <h2>Không tải được danh sách</h2>
          <p>{catalog.error}</p>
          <button type="button" className="outline-button" onClick={refreshAll}>
            <RefreshCw size={16} /> Thử tải lại
          </button>
        </StatusNotice>
      ) : visibleRows.length === 0 ? (
        <div className="join-empty">
          <Search size={30} aria-hidden="true" />
          <h2>{debouncedQuery ? `Không tìm thấy khóa học cho “${debouncedQuery}”` : 'Chưa có khóa học công khai phù hợp'}</h2>
          <p>
            {debouncedQuery
              ? 'Thử nhập từ khóa ngắn hơn hoặc xóa bộ lọc để xem toàn bộ khóa học công khai.'
              : 'Nếu giáo viên đã cấp mã lớp riêng tư, bạn có thể chuyển sang mục Nhập mã lớp.'}
          </p>
          <div className="discover-empty-actions">
            {(debouncedQuery || onlyOpen) && (
              <button
                type="button"
                className="outline-button"
                onClick={() => { setSearchInput(''); setDebouncedQuery(''); setOnlyOpen(false); setPage(1) }}
              >
                Xem tất cả khóa công khai
              </button>
            )}
            <button type="button" className="solid-button" onClick={onJoinByCode}>
              <DoorOpen size={17} /> Nhập mã lớp riêng
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className="discover-list">
            {visibleRows.map((course) => {
              const access = describePublicCourseAccess(course)
              const published = formatPublishedDate(course.published_at)
              const orderedRooms = prioritizeRooms(Array.isArray(course.public_classrooms) ? course.public_classrooms : [])
              const primaryRooms = orderedRooms.slice(0, DEFAULT_VISIBLE_ROOMS)
              const extraRooms = orderedRooms.slice(DEFAULT_VISIBLE_ROOMS)
              const expanded = Boolean(expandedCourses[course.id])
              const collapseId = `discover-extra-rooms-${course.id}`
              return (
                <article className="discover-course-card" key={course.id}>
                  <div className="discover-course-head">
                    <span className="my-course-symbol" aria-hidden="true"><BookOpen size={22} /></span>
                    <div className="discover-course-info">
                      <div className="discover-course-title-row">
                        <h2>{course.title}</h2>
                        <span className={`pc-pill pc-pill-${access.tone}`}>{access.badge}</span>
                      </div>
                      <p className="discover-course-desc">
                        {course.description || 'Khóa học chưa bổ sung nội dung giới thiệu.'}
                      </p>
                      <div className="discover-course-meta">
                        <span><UserRound size={14} aria-hidden="true" />{course.teacher_name || 'Giáo viên OHAYO'}</span>
                        {published && <span><CalendarDays size={14} aria-hidden="true" />Công bố {published}</span>}
                      </div>
                    </div>
                  </div>

                  <div className="discover-rooms-box">
                    <div className="discover-rooms-label">
                      <GraduationCap size={15} aria-hidden="true" />
                      <span>Lớp học công khai đang mở ({orderedRooms.length})</span>
                    </div>
                    {orderedRooms.length === 0 ? (
                      <p className="discover-no-rooms">
                        Khóa học hiện chưa mở lớp công khai nhận đăng ký.
                      </p>
                    ) : (
                      <>
                        <ul className="discover-room-list">
                          {primaryRooms.map((room) => renderRoomItem(course, room))}
                        </ul>
                        {extraRooms.length > 0 && (
                          <>
                            <div
                              id={collapseId}
                              className={`discover-rooms-collapse${expanded ? ' is-open' : ''}`}
                              aria-hidden={!expanded}
                            >
                              <div className="discover-rooms-collapse-inner">
                                <ul className="discover-room-list discover-room-list-extra">
                                  {extraRooms.map((room) => renderRoomItem(course, room))}
                                </ul>
                              </div>
                            </div>
                            <button
                              type="button"
                              className={`discover-toggle-rooms${expanded ? ' is-open' : ''}`}
                              aria-expanded={expanded}
                              aria-controls={collapseId}
                              onClick={() => toggleCourseRooms(course.id)}
                            >
                              <span>{expanded ? 'Thu gọn danh sách lớp' : `Xem thêm ${extraRooms.length} lớp khác`}</span>
                              <ChevronDown size={16} aria-hidden="true" />
                            </button>
                          </>
                        )}
                      </>
                    )}
                  </div>
                </article>
              )
            })}
          </div>

          {(page > 1 || catalog.next) && (
            <footer className="join-pagination">
              <span>Tổng {catalog.count} khóa học công khai</span>
              <div>
                <button
                  className="icon-button"
                  type="button"
                  title="Trang trước"
                  aria-label="Trang trước"
                  disabled={page <= 1}
                  onClick={() => setPage((value) => Math.max(1, value - 1))}
                >
                  <ArrowLeft size={18} />
                </button>
                <span>Trang {page}/{totalPages}</span>
                <button
                  className="icon-button"
                  type="button"
                  title="Trang sau"
                  aria-label="Trang sau"
                  disabled={!catalog.next}
                  onClick={() => setPage((value) => value + 1)}
                >
                  <ArrowRight size={18} />
                </button>
              </div>
            </footer>
          )}
        </>
      )}
    </section>
  )
}
