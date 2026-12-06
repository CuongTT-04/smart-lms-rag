import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import PublicCoursesPage from './PublicCoursesPage'
import PublicCourseDetailPage from './PublicCourseDetailPage'

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})

describe('PublicCoursesPage', () => {
  it('renders public courses with teacher metadata, pagination, and in-page search', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        count: 14,
        next: '/api/courses/public/?q=CPU&page=2&page_size=12',
        previous: null,
        results: [{
          id: '11111111-1111-1111-1111-111111111111',
          title: 'Kiến trúc CPU',
          description: 'Tìm hiểu pipeline và bộ nhớ đệm.',
          teacher_name: 'TS. Nguyễn Minh Khoa',
          published_at: '2026-10-12T08:00:00Z',
          open_classroom_count: 2,
          has_approval_classroom: true,
        }],
      }),
    })
    const onNavigate = vi.fn()
    const user = userEvent.setup()
    render(<PublicCoursesPage query="CPU" page={1} onNavigate={onNavigate} />)

    expect(await screen.findByRole('heading', { name: 'Kiến trúc CPU' })).toBeVisible()
    expect(screen.getByText('TS. Nguyễn Minh Khoa')).toBeVisible()
    expect(screen.getByText(/2 lớp đang mở · Có lớp duyệt/)).toBeVisible()
    expect(screen.getByText('14 khóa học công khai phù hợp')).toBeVisible()
    expect(fetch.mock.calls[0][0]).toContain('/api/courses/public/?q=CPU&page_size=12')

    await user.click(screen.getByRole('button', { name: 'Trang sau' }))
    expect(onNavigate).toHaveBeenCalledWith('/courses?q=CPU&page=2')

    await user.click(screen.getByRole('link', { name: /Xem giới thiệu/ }))
    expect(onNavigate).toHaveBeenCalledWith('/courses/11111111-1111-1111-1111-111111111111', { from: '/courses?q=CPU' })
  })

  it('shows empty state with a reset action when no courses match', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({ count: 0, next: null, previous: null, results: [] }),
    })
    const onNavigate = vi.fn()
    render(<PublicCoursesPage query="không-tồn-tại" page={1} onNavigate={onNavigate} />)

    expect(await screen.findByText(/Không tìm thấy khóa học cho “không-tồn-tại”/)).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: /Xem tất cả khóa học công khai/ }))
    expect(onNavigate).toHaveBeenCalledWith('/courses')
  })

  it('shows an error alert and allows retrying', async () => {
    fetch
      .mockRejectedValueOnce(new TypeError('offline'))
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          count: 1,
          next: null,
          previous: null,
          results: [{ id: 'c1', title: 'Toán rời rạc', description: 'Mở đầu', teacher_name: 'ThS. Lan', open_classroom_count: 1, has_approval_classroom: false }],
        }),
      })
    render(<PublicCoursesPage query="" page={1} onNavigate={vi.fn()} />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Chưa tải được danh sách khóa học công khai')
    await userEvent.click(screen.getByRole('button', { name: /Thử tải lại/ }))
    expect(await screen.findByRole('heading', { name: 'Toán rời rạc' })).toBeVisible()
  })
})

describe('PublicCourseDetailPage', () => {
  it('renders full course introduction, open public classrooms without class codes, and auth CTAs', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        id: '11111111-1111-1111-1111-111111111111',
        title: 'Kiến trúc CPU',
        description: 'Nội dung chi tiết môn kiến trúc máy tính.',
        teacher_name: 'TS. Nguyễn Minh Khoa',
        published_at: '2026-10-12T08:00:00Z',
        open_classroom_count: 2,
        has_approval_classroom: true,
        public_classrooms: [
          { name: 'Lớp CPU K68', require_approval: false, is_join_enabled: true },
          { name: 'Lớp CPU nâng cao', require_approval: true, is_join_enabled: true },
        ],
      }),
    })
    render(<PublicCourseDetailPage courseId="11111111-1111-1111-1111-111111111111" backHref="/courses?q=CPU" onNavigate={vi.fn()} />)

    expect(await screen.findByRole('heading', { level: 1, name: 'Kiến trúc CPU' })).toBeVisible()
    expect(screen.getByText('Nội dung chi tiết môn kiến trúc máy tính.')).toBeVisible()
    expect(screen.getByText('Lớp CPU K68')).toBeVisible()
    expect(screen.getByText('Lớp CPU nâng cao')).toBeVisible()
    expect(screen.getByRole('link', { name: /Đăng nhập để tham gia/ })).toHaveAttribute('href', '/login?next=%2Fcourses%2F11111111-1111-1111-1111-111111111111')
    expect(screen.getByRole('link', { name: /Chưa có tài khoản\? Đăng ký học viên/ })).toHaveAttribute('href', '/register?role=STUDENT&next=%2Fcourses%2F11111111-1111-1111-1111-111111111111')
    await waitFor(() => expect(document.title).toBe('OHAYO | Kiến trúc CPU'))
  })

  it('shows a clean not-found screen when a course is private or missing', async () => {
    fetch.mockResolvedValue({ ok: false, status: 404, json: async () => ({ detail: 'Not found.' }) })
    render(<PublicCourseDetailPage courseId="missing-id" onNavigate={vi.fn()} />)
    expect(await screen.findByRole('heading', { level: 1, name: /Khóa học không tồn tại hoặc không còn công khai/ })).toBeVisible()
  })
})
