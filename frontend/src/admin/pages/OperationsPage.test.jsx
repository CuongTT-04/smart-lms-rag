import { beforeEach, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import OperationsPage from './OperationsPage'
import AdminToastProvider from '../components/AdminToastProvider'
import { adminRequest, writeAdmin } from '../services/admin.service'

vi.mock('../services/admin.service', async original => ({ ...await original(), adminRequest: vi.fn(), writeAdmin: vi.fn() }))
const policy = { hourly_student: 20, hourly_teacher: 60, revision: 3, updated_at: null, updated_by: null }
const health = { ai: { gateway: {}, queue: {}, generation: {}, limits: { hourly_student: 20, concurrent: 2, waiting: 4, queue_seconds: 120 }, outcomes: {}, errors: {} }, ingestion: null }
beforeEach(() => {
  vi.resetAllMocks()
  adminRequest.mockImplementation(async path => path === 'ai-limits/' ? policy : health)
})
const mount = (capabilities = { operations: true, edit_ai_limits: true }) => render(<AdminToastProvider><OperationsPage capabilities={capabilities} /></AdminToastProvider>)
const open = async () => userEvent.click(await screen.findByRole('button', { name: 'Chỉnh sửa hạn mức AI' }))

it('shows teacher quota and hides the pencil without edit permission', async () => {
  mount({ operations: true })
  expect(await screen.findByText('Lượt / giờ / giáo viên')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Chỉnh sửa hạn mức AI' })).not.toBeInTheDocument()
})
it('saves numeric quotas using the displayed revision and renders confirmed server values', async () => {
  writeAdmin.mockResolvedValue({ ...policy, hourly_student: 31, hourly_teacher: 81, revision: 4 })
  mount()
  await open()
  fireEvent.change(screen.getByLabelText('Lượt / giờ / học viên'), { target: { value: '30' } })
  fireEvent.change(screen.getByLabelText('Lượt / giờ / giáo viên'), { target: { value: '80' } })
  await userEvent.click(screen.getByRole('button', { name: 'Lưu hạn mức' }))
  expect(writeAdmin).toHaveBeenCalledWith('ai-limits/', { hourly_student: 30, hourly_teacher: 80, expected_revision: 3 }, 'PATCH')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(screen.getByText('31')).toBeVisible()
  expect(screen.getByText('81')).toBeVisible()
  expect(screen.getByText('Sinh đồng thời').nextElementSibling).toHaveTextContent('2')
  expect(screen.getByRole('status')).toHaveTextContent('Đã cập nhật hạn mức AI.')
})
it.each(['', '0', '10001', '2.5'])('keeps invalid quota %s adjacent to its field without a request', async value => {
  mount()
  await open()
  const input = screen.getByLabelText('Lượt / giờ / học viên')
  fireEvent.change(input, { target: { value } })
  await userEvent.click(screen.getByRole('button', { name: 'Lưu hạn mức' }))
  expect(input).toHaveAttribute('aria-invalid', 'true')
  expect(document.getElementById(input.getAttribute('aria-describedby'))).toBeVisible()
  expect(writeAdmin).not.toHaveBeenCalled()
})
it('keeps draft on conflict and requires explicit reload before retrying with a fresh revision', async () => {
  writeAdmin.mockRejectedValueOnce({ status: 409 }).mockResolvedValueOnce({ ...policy, hourly_student: 35, revision: 6 })
  mount()
  await open()
  fireEvent.change(screen.getByLabelText('Lượt / giờ / học viên'), { target: { value: '35' } })
  await userEvent.click(screen.getByRole('button', { name: 'Lưu hạn mức' }))
  const reload = await screen.findByRole('button', { name: 'Tải lại hạn mức' })
  expect(screen.getByRole('alert')).toHaveClass('error')
  expect(screen.getByLabelText('Lượt / giờ / học viên')).toHaveValue(35)
  expect(screen.getByRole('button', { name: 'Lưu hạn mức' })).toBeDisabled()
  adminRequest.mockImplementation(async path => path === 'ai-limits/' ? { ...policy, hourly_student: 25, revision: 5 } : health)
  await userEvent.click(reload)
  expect(screen.getByLabelText('Lượt / giờ / học viên')).toHaveValue(35)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Lưu hạn mức' })).toBeEnabled())
  expect(within(screen.getByRole('dialog')).getByText(/Hiện tại:.*25.*60/)).toBeVisible()
  expect(screen.getByText('25')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Lưu hạn mức' }))
  expect(writeAdmin).toHaveBeenLastCalledWith('ai-limits/', { hourly_student: 35, hourly_teacher: 60, expected_revision: 5 }, 'PATCH')
})
it('closes the draft when write permission is revoked', async () => {
  const view = mount()
  await open()
  view.rerender(<AdminToastProvider><OperationsPage capabilities={{ operations: true }} /></AdminToastProvider>)
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(writeAdmin).not.toHaveBeenCalled()
})

it('retains the draft and confirmed card values when saving fails', async () => {
  writeAdmin.mockRejectedValue({ status: 500 })
  mount()
  await open()
  fireEvent.change(screen.getByLabelText('Lượt / giờ / học viên'), { target: { value: '35' } })
  await userEvent.click(screen.getByRole('button', { name: 'Lưu hạn mức' }))
  expect(await screen.findByRole('alert')).toHaveClass('error')
  expect(screen.getByLabelText('Lượt / giờ / học viên')).toHaveValue(35)
  expect(screen.getByText('20')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Lưu hạn mức' })).toBeEnabled()
  expect(screen.queryByText('Đã cập nhật hạn mức AI.')).not.toBeInTheDocument()
})
it('associates server quota validation errors with the relevant input', async () => {
  writeAdmin.mockRejectedValue({ status: 400, data: { hourly_teacher: ['Hạn mức không hợp lệ.'] } })
  mount()
  await open()
  await userEvent.click(screen.getByRole('button', { name: 'Lưu hạn mức' }))
  const input = screen.getByLabelText('Lượt / giờ / giáo viên')
  await waitFor(() => expect(input).toHaveAttribute('aria-invalid', 'true'))
  expect(document.getElementById(input.getAttribute('aria-describedby'))).toHaveTextContent('Hạn mức không hợp lệ.')
})

it('refreshes externally changed quotas with operations status and opens the latest revision', async () => {
  mount()
  expect(await screen.findByText('20')).toBeVisible()
  adminRequest.mockImplementation(async path => path === 'ai-limits/' ? { ...policy, hourly_student: 45, hourly_teacher: 90, revision: 4 } : health)
  await userEvent.click(screen.getByRole('button', { name: 'Cập nhật trạng thái' }))
  expect(await screen.findByText('45')).toBeVisible()
  expect(screen.getByText('90')).toBeVisible()
  await open()
  expect(screen.getByLabelText('Lượt / giờ / học viên')).toHaveValue(45)
  writeAdmin.mockResolvedValue({ ...policy, hourly_student: 45, hourly_teacher: 90, revision: 4 })
  await userEvent.click(screen.getByRole('button', { name: 'Lưu hạn mức' }))
  expect(writeAdmin).toHaveBeenCalledWith('ai-limits/', { hourly_student: 45, hourly_teacher: 90, expected_revision: 4 }, 'PATCH')
})
