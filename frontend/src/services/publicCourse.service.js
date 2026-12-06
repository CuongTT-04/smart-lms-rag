function apiBase() {
  return (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '')
}

export function shouldInterceptLink(event) {
  return !event.defaultPrevented && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey
}

export function publicCatalogUrl({ q = '', page = 1 } = {}) {
  const params = new URLSearchParams()
  const trimmed = String(q || '').trim()
  if (trimmed) params.set('q', trimmed)
  const safePage = Number.isInteger(page) && page > 1 ? page : 1
  if (safePage > 1) params.set('page', String(safePage))
  const search = params.toString()
  return search ? `/courses?${search}` : '/courses'
}

export function publicCourseUrl(courseId) {
  return `/courses/${encodeURIComponent(courseId)}`
}

export async function searchPublicCourses({ q = '', page = 1, pageSize = 12, signal } = {}) {
  const params = new URLSearchParams()
  const trimmed = String(q || '').trim()
  if (trimmed) params.set('q', trimmed)
  if (page > 1) params.set('page', String(page))
  if (pageSize) params.set('page_size', String(pageSize))
  const query = params.toString()
  const response = await fetch(`${apiBase()}/courses/public/${query ? `?${query}` : ''}`, {
    signal,
    credentials: 'omit',
    cache: 'no-store',
    headers: { Accept: 'application/json' },
  })
  if (!response.ok) {
    const error = new Error('catalog')
    error.status = response.status
    throw error
  }
  const data = await response.json()
  return {
    count: Number(data?.count || 0),
    next: Boolean(data?.next),
    previous: Boolean(data?.previous),
    results: Array.isArray(data?.results) ? data.results : [],
  }
}

export async function getPublicCourse(courseId, signal) {
  const response = await fetch(`${apiBase()}/courses/public/${encodeURIComponent(courseId)}/`, {
    signal,
    credentials: 'omit',
    cache: 'no-store',
    headers: { Accept: 'application/json' },
  })
  if (!response.ok) {
    const error = new Error('course_detail')
    error.status = response.status
    throw error
  }
  return response.json()
}

export function formatPublishedDate(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('vi-VN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  }).format(date)
}

export function describePublicCourseAccess(course) {
  const openCount = Number(course?.open_classroom_count || 0)
  const hasApproval = Boolean(course?.has_approval_classroom)
  if (openCount > 0 && hasApproval) {
    return {
      badge: `${openCount} lớp đang mở · Có lớp duyệt`,
      shortBadge: `${openCount} lớp đang mở`,
      detail: 'Đăng nhập tài khoản học viên để tham gia lớp công khai đang mở hoặc gửi yêu cầu xét duyệt đối với lớp có duyệt.',
      tone: 'approval',
    }
  }
  if (openCount > 0) {
    return {
      badge: `${openCount} lớp công khai đang mở`,
      shortBadge: `${openCount} lớp đang mở`,
      detail: 'Đăng nhập tài khoản học viên để tự tham gia ngay các lớp công khai đang mở đăng ký của khóa học này.',
      tone: 'open',
    }
  }
  return {
    badge: 'Giới thiệu công khai',
    shortBadge: 'Chưa mở lớp công khai',
    detail: 'Khóa học hiện hiển thị thông tin giới thiệu. Liên hệ giáo viên phụ trách hoặc đăng nhập để tham gia khi lớp mở.',
    tone: 'muted',
  }
}

export function safePublicNext(value) {
  if (typeof value !== 'string') return ''
  const trimmed = value.trim()
  if (!trimmed.startsWith('/courses') || trimmed.startsWith('//')) return ''
  return trimmed
}
