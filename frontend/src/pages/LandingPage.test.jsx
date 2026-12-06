import { beforeEach, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import LandingPage from './LandingPage'

beforeEach(() => { vi.stubGlobal('fetch', vi.fn()) })

it('offers both registration roles and login without claiming testimonials', () => {
  render(<LandingPage />)
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Học tập')
  expect(screen.getAllByRole('link', { name: /Đăng nhập/ })[0]).toHaveAttribute('href', '/login')
  expect(screen.getByRole('link', { name: /Đăng ký giáo viên/ })).toHaveAttribute('href', '/register?role=TEACHER')
  expect(screen.getByRole('link', { name: /Đăng ký học viên/ })).toHaveAttribute('href', '/register?role=STUDENT')
  expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
  expect(fetch).not.toHaveBeenCalled()
})

it('keeps a three-column footer without the removed copy or controls', () => {
  render(<LandingPage />)
  expect(screen.queryByText('Ảnh học tập từ Unsplash')).not.toBeInTheDocument()
  expect(screen.queryByText('Về đầu trang')).not.toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Học tập có kiểm soát' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Tạm dừng chuyển động/ })).not.toBeInTheDocument()
  expect(screen.getByText(/© .*OHAYO/)).toBeVisible()
})

it('places teaching before the overview and keeps the Ayo badge concise', () => {
  const { container } = render(<LandingPage />)
  expect([...container.querySelectorAll('main > section')].map(section => section.id))
    .toEqual(['lp-top', 'giang-day', 'gioi-thieu', 'cach-hoc', 'tham-gia'])
  expect(container.querySelector('.lp-tag-ayo')).toHaveTextContent(/^Trợ lý Ayo$/)
})

it('shows debounced quick suggestions while typing and navigates to course detail or catalog', async () => {
  fetch.mockResolvedValue({
    ok: true,
    json: async () => ({
      count: 3,
      next: null,
      results: [{
        id: 'cpu-1',
        title: 'Kiến trúc CPU',
        description: 'Nội dung giới thiệu công khai',
        teacher_name: 'TS. Nguyễn Minh Khoa',
        open_classroom_count: 2,
        has_approval_classroom: false,
      }],
    }),
  })
  const onNavigate = vi.fn()
  const user = userEvent.setup()
  render(<LandingPage onNavigate={onNavigate} />)

  const input = screen.getByRole('searchbox')
  await user.type(input, 'CPU')

  const listbox = await screen.findByRole('listbox')
  expect(listbox).toBeVisible()
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1))
  expect(fetch.mock.calls[0][0]).toContain('/api/courses/public/?q=CPU&page_size=5')
  expect(screen.getByText('TS. Nguyễn Minh Khoa')).toBeVisible()
  expect(screen.getByText('Xem tất cả 3 kết quả cho “CPU”')).toBeVisible()

  await user.keyboard('{Escape}')
  expect(screen.queryByRole('listbox')).not.toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Tìm khóa học' }))
  expect(onNavigate).toHaveBeenCalledWith('/courses?q=CPU', null)
})

it('selects a quick suggestion via keyboard arrows and Enter', async () => {
  fetch.mockResolvedValue({
    ok: true,
    json: async () => ({
      count: 1,
      next: null,
      results: [{
        id: 'cpu-1',
        title: 'Kiến trúc CPU',
        description: 'Giới thiệu',
        teacher_name: 'TS. Khoa',
        open_classroom_count: 1,
        has_approval_classroom: false,
      }],
    }),
  })
  const onNavigate = vi.fn()
  const user = userEvent.setup()
  render(<LandingPage onNavigate={onNavigate} />)

  await user.type(screen.getByRole('searchbox'), 'CPU')
  await screen.findByRole('option', { name: /Kiến trúc CPU/ })
  await user.keyboard('{ArrowDown}{Enter}')
  expect(onNavigate).toHaveBeenCalledWith('/courses/cpu-1', { from: '/' })
})

it('navigates to all public courses when submitting an empty query', async () => {
  const onNavigate = vi.fn()
  render(<LandingPage onNavigate={onNavigate} />)
  await userEvent.click(screen.getByRole('button', { name: 'Tìm khóa học' }))
  expect(onNavigate).toHaveBeenCalledWith('/courses', null)
})
