import { beforeEach, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import AIUsageButton from './AIUsageButton'
import { apiRequest } from '../../services/api'
vi.mock('../../services/api', () => ({ apiRequest: vi.fn() }))
beforeEach(() => {
  vi.clearAllMocks()
  apiRequest.mockResolvedValue({used:12,limit:100,remaining:88,next_release_at:null})
})
it('loads personal usage only on opening and explains shared generation steps', async () => {
  render(<AIUsageButton />)
  expect(apiRequest).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button',{name:'Xem hạn mức AI'}))
  expect(await screen.findByText('88')).toBeVisible()
  expect(screen.getByText(/dùng chung cho tất cả phiên chat/)).toBeVisible()
  expect(screen.getByRole('progressbar')).toHaveValue(12)
  await userEvent.click(screen.getByRole('button',{name:'Đóng hạn mức AI'}))
  expect(screen.queryByRole('region',{name:'Hạn mức sử dụng AI'})).not.toBeInTheDocument()
})
it('shows a retry when usage cannot be loaded', async () => {
  apiRequest.mockRejectedValueOnce(new Error('offline'))
  render(<AIUsageButton />)
  await userEvent.click(screen.getByRole('button',{name:'Xem hạn mức AI'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('Chưa lấy được hạn mức')
  await waitFor(() => expect(screen.getByRole('button',{name:'Cập nhật'})).toBeEnabled())
  await userEvent.click(screen.getByRole('button',{name:'Cập nhật'}))
  expect(await screen.findByText('88')).toBeVisible()
})
