import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import StudentHomePage from './StudentHomePage'
import { getCourse, getStudentDashboard, joinPublicClassroom, listAllCourses, listMyCourseClassrooms, listMyEnrollments, listMyJoinRequests, listClassroomSessions, listClassroomAnnouncements } from '../services/course.service'

vi.mock('../services/course.service', async (importOriginal) => ({
  ...await importOriginal(), getCourse: vi.fn(), getStudentDashboard: vi.fn(), joinPublicClassroom: vi.fn(), listAllCourses: vi.fn(), listMyCourseClassrooms: vi.fn(), listMyEnrollments: vi.fn(), listMyJoinRequests: vi.fn(), listClassroomSessions: vi.fn(), listClassroomAnnouncements: vi.fn(),
}))

const student = { id: 'student-1', username: 'student_a', full_name: 'Nguyễn Minh Anh', email: 'student@example.com', role: 'STUDENT', status: 'ACTIVE' }
const course = { id: 'course-1', title: 'Lập trình Python căn bản', description: 'Nền tảng cho người mới bắt đầu', status: 'PUBLISHED', published_at: '2026-10-01T10:00:00Z', updated_at: '2026-10-07T10:00:00Z' }

describe('student home', () => {
  it('restores course navigation with browser Back and Forward', async () => {
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    await screen.findByText(course.title)
    await userEvent.click(screen.getByRole('button', { name: 'Khóa học của tôi', exact: true }))
    await userEvent.click(screen.getByRole('button', { name: 'Xem khóa học', exact: true }))
    expect(await screen.findByRole('heading', { name: course.title, level: 1 })).toBeVisible()
    act(() => window.history.back())
    expect(await screen.findByRole('heading', { name: 'Khóa học của tôi', level: 1 })).toBeVisible()
    act(() => window.history.forward())
    expect(await screen.findByRole('heading', { name: course.title, level: 1 })).toBeVisible()
  })
  it('opens the selected joined classroom directly and returns to joined classes', async () => {
    listMyJoinRequests.mockResolvedValue([])
    listMyEnrollments.mockResolvedValue([{ id:'e1', course_id:'course-1', course_title:course.title, classroom_id:'room-2', classroom_name:'Lớp thứ hai', status:'ACTIVE', enrolled_at:'2026-10-10T10:00:00Z' }])
    listClassroomSessions.mockResolvedValue([])
    listClassroomAnnouncements.mockResolvedValue([])
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    await screen.findByText(course.title)
    await userEvent.click(screen.getByRole('button', { name:'Tham gia lớp', exact:true }))
    await userEvent.click(await screen.findByRole('button', { name:'Mở lớp học' }))
    expect(await screen.findByRole('heading', { name:'Lớp thứ hai' })).toBeVisible()
    expect(listClassroomSessions).toHaveBeenCalledWith('course-1', 'room-2', expect.any(AbortSignal))
    expect(screen.queryByRole('heading', { name:'Lớp học của tôi' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name:'Lớp đã tham gia', exact:true }))
    expect(screen.getByRole('button', { name:'Mở lớp học' })).toBeVisible()
  })
  beforeEach(() => {
    vi.clearAllMocks()
    vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    listAllCourses.mockResolvedValue([course])
    getCourse.mockResolvedValue(course)
    getStudentDashboard.mockResolvedValue({ stats: { active_classes: 1, tasks: 0, due_soon: 0, new_results: 0 }, classrooms: [], tasks: [], results: [], study_options: [], continue_learning: null })
  })

  it('shows enrolled courses in the student overview', async () => {
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    expect(await screen.findByRole('heading', { name: 'Chào Nguyễn Minh Anh!' })).toBeVisible()
    expect(screen.getByText('Lập trình Python căn bản')).toBeVisible()
    await waitFor(() => expect(screen.getByText('Lớp đang học', { selector: '.student-stat-card span' }).previousSibling).toHaveTextContent('1'))
  })

  it('opens account management from the header dropdown', async () => {
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    await screen.findByText('Lập trình Python căn bản')
    await userEvent.hover(screen.getByRole('button', { name: 'Xem hồ sơ của bạn' }))
    await userEvent.click(screen.getByRole('button', { name: 'Quản lý tài khoản' }))
    expect(screen.getByRole('heading', { name: 'Tài khoản của bạn' })).toBeVisible()
    expect(screen.queryByRole('region', { name: 'Hồ sơ học viên' })).not.toBeInTheDocument()
  })

  it('filters courses in the course library', async () => {
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    await screen.findByText('Lập trình Python căn bản')
    await userEvent.click(screen.getByRole('button', { name: 'Khóa học của tôi' }))
    await userEvent.type(screen.getByLabelText('Tìm khóa học'), 'Cơ sở dữ liệu')
    expect(screen.getByText('Không tìm thấy khóa học')).toBeVisible()
  })

  it('discovers public courses and joins an open public classroom from the discover tab', async () => {
    listMyEnrollments.mockResolvedValueOnce([]).mockResolvedValueOnce([{
      id: 'enr-new', course_id: 'pub-1', course_title: 'Cơ sở dữ liệu SQL', classroom_id: 'room-open', classroom_name: 'Lớp SQL K68', status: 'ACTIVE',
    }])
    listMyJoinRequests.mockResolvedValue([])
    joinPublicClassroom.mockResolvedValue({
      status: 'ENROLLED',
      enrollment: { id: 'enr-new', course_id: 'pub-1', classroom_id: 'room-open', classroom_name: 'Lớp SQL K68', status: 'ACTIVE' },
      join_request: null,
    })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        count: 1,
        next: null,
        previous: null,
        results: [{
          id: 'pub-1',
          title: 'Cơ sở dữ liệu SQL',
          description: 'Tối ưu truy vấn PostgreSQL',
          teacher_name: 'Giáo viên Demo 2',
          open_classroom_count: 1,
          has_approval_classroom: false,
          public_classrooms: [{ id: 'room-open', name: 'Lớp SQL K68', require_approval: false, is_join_enabled: true }],
        }],
      }),
    }))
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    await screen.findByText('Lập trình Python căn bản')
    await userEvent.click(screen.getByRole('button', { name: 'Tìm khóa học', exact: true }))
    expect(await screen.findByRole('heading', { name: 'Cơ sở dữ liệu SQL' })).toBeVisible()
    expect(screen.getByText('Lớp SQL K68')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Tham gia ngay' }))
    expect(joinPublicClassroom).toHaveBeenCalledWith('pub-1', 'room-open', {})
    expect(await screen.findByText(/Bạn đã tham gia lớp "Lớp SQL K68" thành công/)).toBeVisible()
    expect(await screen.findByRole('button', { name: /Mở lớp học/ })).toBeVisible()
    vi.unstubAllGlobals()
  })

  it('collapses extra public classrooms and toggles expand/collapse smoothly', async () => {
    listMyEnrollments.mockResolvedValue([])
    listMyJoinRequests.mockResolvedValue([])
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        count: 1,
        next: null,
        previous: null,
        results: [{
          id: 'pub-many',
          title: 'Giải tích ứng dụng',
          description: 'Khóa có nhiều lớp công khai',
          teacher_name: 'Giáo viên Demo 1',
          open_classroom_count: 4,
          has_approval_classroom: false,
          public_classrooms: [
            { id: 'r1', name: 'Lớp GT Nhóm 1', require_approval: false, is_join_enabled: true },
            { id: 'r2', name: 'Lớp GT Nhóm 2', require_approval: false, is_join_enabled: true },
            { id: 'r3', name: 'Lớp GT Nhóm 3', require_approval: false, is_join_enabled: true },
            { id: 'r4', name: 'Lớp GT Nhóm 4', require_approval: false, is_join_enabled: true },
          ],
        }],
      }),
    }))
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    await screen.findByText('Lập trình Python căn bản')
    await userEvent.click(screen.getByRole('button', { name: 'Tìm khóa học', exact: true }))
    expect(await screen.findByText('Lớp GT Nhóm 1')).toBeVisible()
    const toggle = screen.getByRole('button', { name: 'Xem thêm 2 lớp khác' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(toggle)
    expect(screen.getByRole('button', { name: 'Thu gọn danh sách lớp' })).toHaveAttribute('aria-expanded', 'true')
    await userEvent.click(screen.getByRole('button', { name: 'Thu gọn danh sách lớp' }))
    expect(screen.getByRole('button', { name: 'Xem thêm 2 lớp khác' })).toHaveAttribute('aria-expanded', 'false')
    vi.unstubAllGlobals()
  })

  it('opens course information through the detail endpoint', async () => {
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    await screen.findByText('Lập trình Python căn bản')
    await userEvent.click(screen.getByRole('button', { name: 'Khóa học của tôi' }))
    await userEvent.click(screen.getByRole('button', { name: 'Xem khóa học' }))
    expect(await screen.findByRole('heading', { name: 'Lập trình Python căn bản' })).toBeVisible()
    expect(getCourse).toHaveBeenCalledWith('course-1', expect.any(AbortSignal))
    await userEvent.click(screen.getByRole('button', { name: 'Quay lại danh sách' }))
    expect(await screen.findByRole('heading', { name: 'Khóa học của tôi' })).toBeVisible()
  })

  it('opens the account and logs out', async () => {
    const onLogout = vi.fn().mockResolvedValue(undefined)
    render(<StudentHomePage user={student} onLogout={onLogout} />)
    await screen.findByText('Lập trình Python căn bản')
    await userEvent.click(screen.getByRole('button', { name: 'Tài khoản', exact: true }))
    expect(await screen.findByRole('heading', { name: 'Tài khoản của bạn' })).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Đăng xuất khỏi OHAYO' }))
    expect(onLogout).toHaveBeenCalledTimes(1)
  })

  it('shows a recoverable API error', async () => {
    listAllCourses.mockRejectedValueOnce({ status: 0 })
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Không thể kết nối')
    await waitFor(() => expect(screen.getByText('Chưa có khóa học')).toBeVisible())
  })
  it('shows all enrolled classroom names on course cards and details', async () => {
    const my_classrooms = [
      { id: 'e1', classroom_name: 'Lớp buổi sáng', status: 'ACTIVE', progress_percent: 20, enrolled_at: '2026-10-08T10:00:00Z' },
      { id: 'e2', classroom_name: 'Lớp buổi tối', status: 'COMPLETED', progress_percent: 100, enrolled_at: '2026-10-08T10:00:00Z' },
    ]
    listAllCourses.mockResolvedValue([{ ...course, my_classrooms }])
    getCourse.mockResolvedValue({ ...course, my_classrooms })
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    expect(await screen.findByText('Lớp buổi sáng')).toBeVisible()
    expect(screen.getByText('Lớp buổi tối')).toBeVisible()
    await userEvent.click(within(screen.getByText('Lớp buổi sáng').closest('article')).getByRole('button', { name: 'Xem khóa học', exact: true }))
    expect(await screen.findByRole('heading', { name: 'Lớp học của tôi' })).toBeVisible()
    const classrooms = screen.getByRole('region', { name: 'Lớp học của tôi' })
    expect(within(classrooms).getByText('Đang học')).toBeVisible()
    expect(within(classrooms).getByText('Đã hoàn thành')).toBeVisible()
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()
  })
  it('returns to the course list when refreshing detects revoked access', async () => {
    listMyCourseClassrooms.mockRejectedValue({ status: 403 })
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    await screen.findByText('Lập trình Python căn bản')
    await userEvent.click(screen.getByRole('button', { name: 'Khóa học của tôi' }))
    await userEvent.click(screen.getByRole('button', { name: 'Xem khóa học' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Làm mới lớp học của tôi' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('không có quyền')
    expect(screen.getByRole('heading', { name: 'Khóa học của tôi' })).toBeVisible()
    expect(screen.queryByText('Lập trình Python căn bản')).not.toBeInTheDocument()
  })
  it('preserves search and ignores a late detail response after going back', async () => {
    let resolveDetail
    getCourse.mockReturnValueOnce(new Promise((resolve) => { resolveDetail = resolve }))
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    await screen.findByText(course.title)
    await userEvent.click(screen.getByRole('button', { name: 'Khóa học của tôi' }))
    await userEvent.type(screen.getByLabelText('Tìm khóa học'), 'Python')
    await userEvent.click(screen.getByRole('button', { name: 'Xem khóa học' }))
    await userEvent.click(screen.getByRole('button', { name: 'Quay lại danh sách' }))
    expect(screen.getByLabelText('Tìm khóa học')).toHaveValue('Python')
    resolveDetail(course)
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Lớp học của tôi' })).not.toBeInTheDocument())
    expect(screen.getByRole('heading', { name: 'Khóa học của tôi' })).toBeVisible()
  })
  it('cancels a pending dashboard deep link when the student switches to their account', async () => {
    let finish
    getStudentDashboard.mockResolvedValue({ stats: {}, classrooms: [], tasks: [], results: [], study_options: [],
      continue_learning: { title: 'CPU', last_opened_at: '2026-12-05T00:00:00Z', target: { course_id: 'course-1', classroom_id: 'room-1', session_id: 's1' } } })
    getCourse.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
    render(<StudentHomePage user={student} onLogout={vi.fn()} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Tiếp tục học', exact: true }))
    const signal = getCourse.mock.calls[0][1]
    await userEvent.click(screen.getByRole('button', { name: 'Tài khoản', exact: true }))
    expect(signal.aborted).toBe(true)
    await act(async () => finish(course))
    expect(screen.getByRole('heading', { name: 'Tài khoản của bạn' })).toBeVisible()
  })
})
