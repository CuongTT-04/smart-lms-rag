import { expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import TeacherClassrooms from './TeacherClassrooms'
vi.mock('../services/course.service', async (original) => ({ ...await original(), listClassrooms: vi.fn(async () => [{ id: 'r1', name: 'Lớp sáng', class_code: 'ABCDEF123456', enrolled_count: 2, is_join_enabled: true }]) }))
it('opens the class when its footer is clicked and supports keyboard activation', async () => {
  const course = { id: 'c1', title: 'Python' }
  const open = vi.fn()
  render(<TeacherClassrooms courses={[course]} onOpen={open} />)
  await screen.findByRole('button', { name: 'Mở lớp Lớp sáng' })
  await userEvent.click(screen.getByText('ABCDEF123456'))
  expect(open).toHaveBeenCalledWith(course, expect.objectContaining({ id: 'r1' }))
  expect(screen.queryByRole('button', { name: 'Quản lý khóa học' })).not.toBeInTheDocument()
  open.mockClear()
  screen.getByRole('button', { name: 'Mở lớp Lớp sáng' }).focus()
  await userEvent.keyboard('{Enter}')
  expect(open).toHaveBeenCalledTimes(1)
  await userEvent.keyboard(' ')
  expect(open).toHaveBeenCalledTimes(2)
})

it('matches uppercase Vietnamese Đ when searching without accents', async () => {
  const { listClassrooms } = await import('../services/course.service')
  listClassrooms.mockResolvedValueOnce([{ id: 'r2', name: 'Đại số tuyến tính', class_code: 'DAI123456789', enrolled_count: 1, is_join_enabled: true }])
  render(<TeacherClassrooms courses={[{ id: 'c2', title: 'Toán' }]} onOpen={vi.fn()} />)
  await screen.findByRole('button', { name: 'Mở lớp Đại số tuyến tính' })
  await userEvent.type(screen.getByLabelText('Tìm lớp học'), 'dai so')
  expect(screen.getByRole('button', { name: 'Mở lớp Đại số tuyến tính' })).toBeVisible()
})
