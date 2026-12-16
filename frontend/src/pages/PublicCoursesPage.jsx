import StatusNotice from '../components/StatusNotice'
import { useEffect, useState } from 'react'
import { ArrowRight, BookOpen, CalendarDays, ChevronLeft, ChevronRight, RefreshCw, SearchX, ShieldCheck, UserRound, X } from 'lucide-react'
import PublicCourseSearchBar from '../components/PublicCourseSearchBar'
import PublicLayout from '../components/PublicLayout'
import { describePublicCourseAccess, formatPublishedDate, publicCatalogUrl, publicCourseUrl, searchPublicCourses, shouldInterceptLink } from '../services/publicCourse.service'

const PAGE_SIZE = 12
const SKELETON_ITEMS = Array.from({ length: 6 }, (_, index) => index)

export default function PublicCoursesPage({
  query = '',
  page = 1,
  onNavigate,
  authenticated = false,
  onOpenWorkspace,
}) {
  const cleanQuery = String(query || '').trim()
  const safePage = Number.isInteger(page) && page > 0 ? page : 1
  const [reloadToken, setReloadToken] = useState(0)
  const requestKey = `${cleanQuery}::${safePage}::${reloadToken}`
  const [catalog, setCatalog] = useState({
    key: '',
    rows: [],
    count: 0,
    next: false,
    previous: false,
    error: '',
  })

  const loading = catalog.key !== requestKey
  const totalPages = Math.max(1, Math.ceil(catalog.count / PAGE_SIZE))

  useEffect(() => {
    const controller = new AbortController()
    searchPublicCourses({ q: cleanQuery, page: safePage, pageSize: PAGE_SIZE, signal: controller.signal })
      .then(data => {
        if (controller.signal.aborted) return
        setCatalog({
          key: requestKey,
          rows: data.results,
          count: data.count,
          next: data.next,
          previous: data.previous,
          error: '',
        })
      })
      .catch(() => {
        if (controller.signal.aborted) return
        setCatalog({
          key: requestKey,
          rows: [],
          count: 0,
          next: false,
          previous: false,
          error: 'Chưa tải được danh sách khóa học công khai. Bạn hãy thử lại sau.',
        })
      })
    return () => controller.abort()
  }, [cleanQuery, safePage, requestKey])

  function goToCatalog(nextQuery, nextPage = 1) {
    const url = publicCatalogUrl({ q: nextQuery, page: nextPage })
    if (onNavigate) onNavigate(url)
    else window.location.assign(url)
  }

  function goToCourse(course) {
    const url = publicCourseUrl(course.id)
    const from = publicCatalogUrl({ q: cleanQuery, page: safePage })
    if (onNavigate) onNavigate(url, { from })
    else window.location.assign(url)
  }

  return (
    <PublicLayout
      activeNav="courses"
      onNavigate={onNavigate}
      authenticated={authenticated}
      onOpenWorkspace={onOpenWorkspace}
    >
      <section className="pc-hero">
        <div className="lp-wrap pc-hero-inner">
          <nav className="pc-breadcrumb" aria-label="Đường dẫn">
            <a
              href="/"
              onClick={event => {
                if (!onNavigate || !shouldInterceptLink(event)) return
                event.preventDefault()
                onNavigate('/')
              }}
            >
              Trang chủ
            </a>
            <span aria-hidden="true">/</span>
            <span aria-current="page">Khóa học công khai</span>
          </nav>

          <div className="pc-hero-head">
            <span className="lp-eyebrow"><span className="lp-tiny-dot" />Danh mục giới thiệu công khai</span>
            <h1>Khám phá khóa học trên OHAYO</h1>
            <p>
              Tìm kiếm và xem trước thông tin giới thiệu, giáo viên phụ trách cùng điều kiện tham gia.
              Đăng nhập tài khoản học viên để vào lớp, đọc học liệu và học cùng trợ lý Ayo.
            </p>
          </div>

          <PublicCourseSearchBar
            key={cleanQuery}
            initialQuery={cleanQuery}
            variant="catalog"
            label="Tìm kiếm theo tên hoặc nội dung giới thiệu"
            placeholder="Nhập môn học, chủ đề hoặc từ khóa bạn quan tâm..."
            submitLabel="Tìm kiếm"
            onSubmit={nextQuery => goToCatalog(nextQuery, 1)}
            onSelectCourse={goToCourse}
            onClear={() => {
              if (cleanQuery) goToCatalog('', 1)
            }}
          />
        </div>
      </section>

      <section className="pc-catalog-section" aria-labelledby="pc-results-heading">
        <div className="lp-wrap">
          <div className="pc-toolbar">
            <div>
              <h2 id="pc-results-heading">
                {cleanQuery ? `Kết quả cho “${cleanQuery}”` : 'Tất cả khóa học công khai'}
              </h2>
              {!loading && !catalog.error && (
                <p className="pc-result-summary" role="status">
                  {catalog.count
                    ? `${catalog.count} khóa học công khai phù hợp`
                    : 'Chưa có khóa học phù hợp.'}
                </p>
              )}
            </div>
            {cleanQuery && (
              <button
                type="button"
                className="pc-chip-clear"
                onClick={() => goToCatalog('', 1)}
              >
                <X size={15} aria-hidden="true" />
                Xóa bộ lọc “{cleanQuery}”
              </button>
            )}
          </div>

          {loading ? (
            <div className="pc-grid" role="status" aria-label="Đang tải danh sách khóa học">
              {SKELETON_ITEMS.map(item => (
                <div className="pc-card pc-card-skeleton" key={item} aria-hidden="true">
                  <div className="pc-skel pc-skel-pill" />
                  <div className="pc-skel pc-skel-title" />
                  <div className="pc-skel pc-skel-line" />
                  <div className="pc-skel pc-skel-line short" />
                  <div className="pc-skel pc-skel-foot" />
                </div>
              ))}
            </div>
          ) : catalog.error ? (
            <StatusNotice variant="error" className="pc-state-box pc-state-error" role="alert">
              <p>{catalog.error}</p>
              <button
                type="button"
                className="lp-button lp-button-outline"
                onClick={() => setReloadToken(value => value + 1)}
              >
                <RefreshCw size={16} aria-hidden="true" />
                Thử tải lại
              </button>
            </StatusNotice>
          ) : catalog.rows.length === 0 ? (
            <div className="pc-state-box">
              <span className="pc-state-icon" aria-hidden="true"><SearchX size={28} /></span>
              <h3>{cleanQuery ? `Không tìm thấy khóa học cho “${cleanQuery}”` : 'Hiện chưa có khóa học công khai'}</h3>
              <p>
                {cleanQuery
                  ? 'Hãy thử từ khóa ngắn hơn, kiểm tra chính tả hoặc xem toàn bộ danh sách khóa học công khai.'
                  : 'Khi giáo viên xuất bản khóa học ở chế độ công khai, thông tin giới thiệu sẽ hiển thị tại đây.'}
              </p>
              <div className="pc-state-actions">
                {cleanQuery && (
                  <button type="button" className="lp-button" onClick={() => goToCatalog('', 1)}>
                    Xem tất cả khóa học công khai<ArrowRight size={17} aria-hidden="true" />
                  </button>
                )}
                <a href="/register?role=STUDENT" className="lp-button lp-button-outline">
                  Đăng ký tài khoản học viên
                </a>
              </div>
            </div>
          ) : (
            <>
              <div className="pc-grid">
                {catalog.rows.map(course => {
                  const access = describePublicCourseAccess(course)
                  const published = formatPublishedDate(course.published_at)
                  const href = publicCourseUrl(course.id)
                  return (
                    <article className="pc-card" key={course.id}>
                      <div className="pc-card-top">
                        <span className="pc-card-icon" aria-hidden="true"><BookOpen size={20} /></span>
                        <span className={`pc-pill pc-pill-${access.tone}`}>{access.badge}</span>
                      </div>

                      <h3 className="pc-card-title">
                        <a
                          href={href}
                          onClick={event => {
                            if (!shouldInterceptLink(event)) return
                            event.preventDefault()
                            goToCourse(course)
                          }}
                        >
                          {course.title}
                        </a>
                      </h3>

                      <p className="pc-card-desc">
                        {course.description || 'Khóa học chưa bổ sung nội dung giới thiệu.'}
                      </p>

                      <div className="pc-card-meta">
                        <span>
                          <UserRound size={15} aria-hidden="true" />
                          {course.teacher_name || 'Giáo viên OHAYO'}
                        </span>
                        {published && (
                          <span>
                            <CalendarDays size={15} aria-hidden="true" />
                            {published}
                          </span>
                        )}
                      </div>

                      <div className="pc-card-foot">
                        <a
                          href={href}
                          className="pc-card-link"
                          onClick={event => {
                            if (!shouldInterceptLink(event)) return
                            event.preventDefault()
                            goToCourse(course)
                          }}
                        >
                          Xem giới thiệu<ArrowRight size={16} aria-hidden="true" />
                        </a>
                      </div>
                    </article>
                  )
                })}
              </div>

              {(safePage > 1 || catalog.next) && (
                <nav className="pc-pagination" aria-label="Phân trang khóa học công khai">
                  <button
                    type="button"
                    disabled={safePage <= 1}
                    onClick={() => goToCatalog(cleanQuery, safePage - 1)}
                    aria-label="Trang trước"
                  >
                    <ChevronLeft size={18} aria-hidden="true" />
                    <span>Trang trước</span>
                  </button>
                  <span className="pc-page-indicator">Trang {safePage} / {totalPages}</span>
                  <button
                    type="button"
                    disabled={!catalog.next}
                    onClick={() => goToCatalog(cleanQuery, safePage + 1)}
                    aria-label="Trang sau"
                  >
                    <span>Trang sau</span>
                    <ChevronRight size={18} aria-hidden="true" />
                  </button>
                </nav>
              )}
            </>
          )}

          <p className="pc-access-footnote">
            <ShieldCheck size={17} aria-hidden="true" />
            <span>Trang công khai chỉ hiển thị thông tin giới thiệu. Học liệu, bài tập và trợ lý Ayo được bảo vệ theo quyền thành viên của từng lớp.</span>
          </p>
        </div>
      </section>
    </PublicLayout>
  )
}
