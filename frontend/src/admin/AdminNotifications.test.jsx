import { beforeEach, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import AdminPage from './AdminPage'
import InstitutionsPage from './pages/InstitutionsPage'
import AdminToastProvider from './components/AdminToastProvider'
import { NavigationProvider } from '../hooks/useHistoryState'
import { adminRequest } from './services/admin.service'
import { updateProfile } from '../services/profile.service'

vi.mock('./services/admin.service', async original => ({ ...await original(), adminRequest: vi.fn() }))
vi.mock('../services/profile.service', async original => ({ ...await original(), updateProfile: vi.fn() }))
vi.mock('../components/HeaderProfile', () => ({ default: () => null }))
const user = { id: 'admin', role: 'ADMIN', username: 'admin', full_name: 'Admin', email: 'admin@example.com', status: 'ACTIVE' }
beforeEach(() => {
  vi.resetAllMocks()
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  adminRequest.mockResolvedValue({ user_id: user.id, capabilities: {} })
})
const notices = () => within(screen.getByRole('region', { name: 'Thông báo quản trị' }))
async function profile() {
  render(<NavigationProvider owner={user.id}><AdminPage user={user} /></NavigationProvider>)
  await userEvent.click(screen.getByRole('button', { name: 'Hồ sơ cá nhân' }))
}
it('routes Admin profile notices into the shared toast viewport', async () => {
  await profile()
  await userEvent.click(screen.getByRole('button', { name: 'Lưu thay đổi' }))
  expect(notices().getByRole('status')).toHaveTextContent('Chưa có thay đổi để lưu.')
  expect(document.querySelector('.profile-notice')).toBeNull()
})
it('keeps profile field validation beside its input and shows server failures in red toasts', async () => {
  await profile()
  fireEvent.change(screen.getByLabelText('Họ và tên'), { target: { value: '' } })
  await userEvent.click(screen.getByRole('button', { name: 'Lưu thay đổi' }))
  expect(screen.getByText('Vui lòng nhập họ và tên.')).toBeVisible()
  expect(notices().queryByRole('alert')).not.toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Họ và tên'), { target: { value: 'Admin mới' } })
  updateProfile.mockRejectedValue({ status: 500 })
  await userEvent.click(screen.getByRole('button', { name: 'Lưu thay đổi' }))
  expect(await notices().findByRole('alert')).toHaveClass('error')
  expect(document.querySelector('.profile-editor .error-banner')).toBeNull()
})
it('toasts import success and request errors while retaining the useful preview report', async () => {
  adminRequest.mockImplementation(async path => path.includes('import') ? { valid: true, created: 1, updated: 0, unchanged: 0, errors: [] } : { results: [], has_more: false })
  render(<AdminToastProvider><InstitutionsPage capabilities={{ import_institutions: true }} /></AdminToastProvider>)
  await userEvent.click(screen.getByRole('button', { name: 'Nhập CSV / XLSX' }))
  await userEvent.upload(screen.getByLabelText('File danh mục'), new File(['code,name'], 'schools.csv', { type: 'text/csv' }))
  await userEvent.click(screen.getByRole('button', { name: 'Kiểm tra và xem trước' }))
  expect(await notices().findByRole('status')).toHaveTextContent('Bản xem trước hợp lệ')
  expect(within(screen.getByRole('dialog')).getByText('Bản xem trước hợp lệ')).toBeVisible()
  adminRequest.mockRejectedValue({ status: 500 })
  await userEvent.click(screen.getByRole('button', { name: 'Xác nhận nhập' }))
  expect(await notices().findByRole('alert')).toHaveClass('error')
  expect(document.querySelector('.adm-modal .error-banner')).toBeNull()
})
