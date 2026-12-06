import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App'
import { currentUser, logout } from './services/auth.service'
import { updateProfile } from './services/profile.service'

vi.mock('./services/auth.service', async (importOriginal) => ({ ...await importOriginal(), currentUser: vi.fn(), logout: vi.fn() }))
vi.mock('./services/profile.service', async (original) => ({ ...await original(), updateProfile: vi.fn() }))
vi.mock('./admin/services/admin.service', async original => ({ ...await original(), adminRequest: vi.fn(async () => ({ user_id: 'admin-id', capabilities: {} })) }))
const user = { id: 'admin-id', username: 'admin', full_name: 'Nguyễn Minh Anh', email: '', role: 'ADMIN', status: 'ACTIVE' }

describe('authentication lifecycle', () => {
  beforeEach(() => { currentUser.mockReset(); logout.mockReset(); updateProfile.mockReset(); window.sessionStorage.clear(); window.history.replaceState(null, '', '/') })

  it.each([
    ['/register', 'Tạo tài khoản OHAYO'], ['/forgot-password', 'Quên mật khẩu?'],
    ['/reset-password?uid=test&token=test', 'Đặt mật khẩu mới'],
  ])('opens public route %s directly without session lookup', (path, heading) => {
    window.history.replaceState(null, '', path)
    render(<App />)
    expect(screen.getByRole('heading', { name: heading })).toBeVisible()
    expect(currentUser).not.toHaveBeenCalled()
  })

  it('shows the public landing page for an anonymous session without an error', async () => {
    currentUser.mockResolvedValueOnce(null)
    render(<App />)
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('Học tập mỗi ngày')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('keeps the login form available on its own route', async () => {
    window.history.replaceState(null, '', '/login')
    currentUser.mockResolvedValueOnce(null)
    render(<App />)
    expect(await screen.findByLabelText('Tên đăng nhập')).toBeVisible()
  })

  it('opens the public course catalog route directly and displays results', async () => {
    window.history.replaceState(null, '', '/courses?q=CPU')
    currentUser.mockResolvedValueOnce(null)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        count: 1,
        next: null,
        previous: null,
        results: [{ id: 'cpu-1', title: 'Kiến trúc CPU', description: 'Giới thiệu', teacher_name: 'TS. Khoa', open_classroom_count: 1, has_approval_classroom: false }],
      }),
    }))
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Kiến trúc CPU' })).toBeVisible()
    vi.unstubAllGlobals()
  })

  it('restores authenticated user and logs out', async () => {
    currentUser.mockResolvedValueOnce(user)
    logout.mockResolvedValueOnce(undefined)
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Chưa có quyền truy cập' })).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Đăng xuất' }))
    expect(await screen.findByLabelText('Tên đăng nhập')).toBeVisible()
    expect(logout).toHaveBeenCalledTimes(1)
  })

  it('does not silently clear a valid session on authorization failure', async () => {
    currentUser.mockResolvedValue(user)
    logout.mockRejectedValueOnce({ status: 403 })
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Đăng xuất' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('quyền')
    expect(screen.getByRole('button', { name: 'Hồ sơ cá nhân' })).toBeVisible()
  })

  it('returns to login when the session really expired', async () => {
    currentUser.mockResolvedValueOnce(user).mockRejectedValueOnce({ status: 401 })
    logout.mockRejectedValueOnce({ status: 401 })
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Đăng xuất' }))
    await waitFor(() => expect(screen.getByLabelText('Tên đăng nhập')).toBeVisible())
  })

  it('returns to login on logout when currentUser resolves null after session expiry', async () => {
    currentUser.mockResolvedValueOnce(user).mockResolvedValueOnce(null)
    logout.mockRejectedValueOnce({ status: 401 })
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Đăng xuất' }))
    await waitFor(() => expect(screen.getByLabelText('Tên đăng nhập')).toBeVisible())
  })

  it('shows accurate notice from session-expired custom event detail', async () => {
    currentUser.mockResolvedValueOnce(user)
    render(<App />)
    await screen.findByRole('button', { name: 'Hồ sơ cá nhân' })
    window.dispatchEvent(new CustomEvent('ohayo:session-expired', {
      detail: { notice: 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.' },
    }))
    expect(await screen.findByText('Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.')).toBeVisible()
  })

  it('shows a connection error when session lookup is unavailable', async () => {
    currentUser.mockRejectedValueOnce({ status: 0 })
    render(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Không thể kết nối')
  })

  it('updates the authenticated account after saving profile changes', async () => {
    currentUser.mockResolvedValueOnce({ ...user, id: 'admin-id' })
    updateProfile.mockResolvedValueOnce({ user: { ...user, id: 'admin-id', full_name: 'Tên mới' }, requires_login: false })
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Hồ sơ cá nhân' }))
    fireEvent.change(await screen.findByLabelText('Họ và tên'), { target: { value: 'Tên mới' } })
    await userEvent.click(screen.getByRole('button', { name: 'Lưu thay đổi' }))
    await waitFor(() => expect(screen.getByLabelText('Họ và tên')).toHaveValue('Tên mới'))
  })

  it('returns to login with a success notice after changing password', async () => {
    currentUser.mockResolvedValueOnce(user)
    updateProfile.mockResolvedValueOnce({ user, requires_login: true })
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Hồ sơ cá nhân' }))
    await userEvent.click(await screen.findByRole('tab', { name: 'Bảo mật' }))
    for (const [label, value] of [['Mật khẩu hiện tại', 'Old-Ohayo-839!'], ['Mật khẩu mới', 'New-Ohayo-849!'], ['Xác nhận mật khẩu', 'New-Ohayo-849!']]) {
      fireEvent.change(screen.getByLabelText(label, { exact: true }), { target: { value } })
    }
    await userEvent.click(screen.getByRole('button', { name: 'Đổi mật khẩu' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Đổi mật khẩu thành công. Vui lòng đăng nhập lại.')
    expect(screen.getByRole('button', { name: 'Đăng nhập', exact: true })).toBeVisible()
  })

})
