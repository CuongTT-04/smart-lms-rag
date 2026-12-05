import { beforeEach, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import StudentOverview from './StudentOverview'
import NotificationContext from './notifications/NotificationContext'
import { getStudentDashboard } from '../services/course.service'

vi.mock('../services/course.service', async original => ({ ...await original(), getStudentDashboard: vi.fn() }))
const target = { course_id: 'c1', classroom_id: 'r1', classroom_name: 'Lớp CPU', session_id: 's1' }
const course = { id: 'c1', title: 'Kiến trúc máy tính', my_classrooms: [] }
const payload = {
  stats: { active_classes: 1, tasks: 1, due_soon: 1, new_results: 1 },
  continue_learning: { title: 'ALU', classroom_name: 'Lớp CPU', last_opened_at: '2026-12-05T01:00:00Z', target },
  classrooms: [{ classroom_id: 'r1', course_id: 'c1', classroom_name: 'Lớp CPU', teacher_name: 'Cô Lan',
    progress: { has_activities: true, percent: 50, completed_activities: 2, total_activities: 4 }, target: { ...target, session_id: undefined } }],
  tasks: [{ assessment_id: 'a1', title: 'Quiz CPU', classroom_name: 'Lớp CPU', status: 'DRAFT',
    due_at: '2026-12-06T23:00:00Z', is_overdue: false, due_soon: true, target: { ...target, assessment_id: 'a1' } }],
  results: [{ attempt_id: 'p1', title: 'Bài ALU', score: 8, feedback: 'Làm tốt', number: 1, unread: true,
    notification_ids: ['n1'], target: { ...target, assessment_id: 'a2', attempt_id: 'p1' } }],
  study_options: [{ document_id: 'd1', title: 'Chương 2.1 CPU', classroom_name: 'Lớp CPU', target: { ...target, document_id: 'd1', assistant: true } }],
}
beforeEach(() => { vi.clearAllMocks(); getStudentDashboard.mockResolvedValue(payload) })
const mount = (props = {}, notices = null) => render(<NotificationContext.Provider value={notices}><StudentOverview user={{ id: 'u1', full_name: 'Minh Anh' }} courses={[course]} onCourses={vi.fn()} onOpen={vi.fn()} onOpenTarget={vi.fn()} {...props} /></NotificationContext.Provider>)

it('keeps compact course progress and direct study links without the dashboard Ayo block', async () => {
  const onOpenTarget = vi.fn()
  mount({ onOpenTarget })
  await userEvent.click(await screen.findByRole('button', { name: 'Tiếp tục học', exact: true }))
  expect(onOpenTarget).toHaveBeenLastCalledWith(target)
  await userEvent.click(within(screen.getByRole('region', { name: 'Việc cần làm' })).getByRole('button', { name: 'Tiếp tục bài' }))
  expect(onOpenTarget).toHaveBeenLastCalledWith(payload.tasks[0].target)
  expect(screen.queryByRole('region', { name: 'Ôn tập cùng Ayo' })).not.toBeInTheDocument()
  expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '50')
  expect(screen.getByText('2/4')).toBeVisible()
  expect(screen.getByText('Giáo viên: Cô Lan')).toBeVisible()
  expect(screen.queryByRole('button', { name: /Vào lớp/ })).not.toBeInTheDocument()
  expect(screen.getByText('Các khóa học đã tham gia')).toBeVisible()
  expect(screen.queryByText('Đã xuất bản')).not.toBeInTheDocument()
})
it('reads result notifications before opening the published attempt', async () => {
  const onOpenTarget = vi.fn(), read = vi.fn().mockResolvedValue(undefined)
  mount({ onOpenTarget }, { inbox: { results: [] }, read })
  await userEvent.click(await screen.findByRole('button', { name: 'Xem kết quả: Bài ALU' }))
  expect(read).toHaveBeenCalledWith('n1')
  expect(onOpenTarget).toHaveBeenCalledWith(payload.results[0].target)
  expect(screen.getByText('8/10')).toBeVisible()
})
it('keeps each classroom progress distinct when a course has multiple classrooms', async () => {
  getStudentDashboard.mockResolvedValue({ ...payload, classrooms: [...payload.classrooms, {
    ...payload.classrooms[0], classroom_id: 'r2', classroom_name: 'Lớp buổi tối',
    progress: { has_activities: true, percent: 60, completed_activities: 3, total_activities: 5 },
  }] })
  mount()
  expect(await screen.findByRole('progressbar', { name: 'Tiến độ Lớp CPU' })).toHaveAttribute('aria-valuenow', '50')
  expect(screen.getByRole('progressbar', { name: 'Tiến độ Lớp buổi tối' })).toHaveAttribute('aria-valuenow', '60')
  expect(screen.getByText('3/5')).toBeVisible()
  expect(screen.getAllByText('Giáo viên: Cô Lan')).toHaveLength(1)
})
it('shows an honest recoverable error without inventing zero totals and keeps enrolled courses accessible', async () => {
  getStudentDashboard.mockRejectedValue({ status: 0 })
  const onOpen = vi.fn()
  mount({ onOpen })
  expect(await screen.findByRole('alert')).toHaveTextContent('Không tải được tổng quan học tập')
  await userEvent.click(within(screen.getByRole('region', { name: 'Khóa học của tôi' })).getByRole('button', { name: 'Xem khóa học', exact: true }))
  expect(onOpen).toHaveBeenCalledWith(course)
  expect(screen.queryByRole('button', { name: 'Ôn tập cùng Ayo' })).not.toBeInTheDocument()
})
it('opens notifications through the existing live permission check', async () => {
  const notice = { id: 'n2', title: 'Thông báo của lớp', body: 'Học liệu mới', created_at: '2026-12-05T01:00:00Z' }
  const open = vi.fn()
  mount({}, { inbox: { results: [notice] }, open })
  await userEvent.click(await screen.findByRole('button', { name: /Thông báo của lớp/ }))
  expect(open).toHaveBeenCalledWith(notice)
})
it('does not navigate after leaving while a result notice is being marked read', async () => {
  let finish
  const read = vi.fn(() => new Promise(resolve => { finish = resolve }))
  const onOpenTarget = vi.fn()
  const view = mount({ onOpenTarget }, { inbox: { results: [] }, read })
  await userEvent.click(await screen.findByRole('button', { name: 'Xem kết quả: Bài ALU' }))
  view.unmount()
  finish()
  await Promise.resolve()
  expect(onOpenTarget).not.toHaveBeenCalled()
})
