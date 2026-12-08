import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import AssistantSelectors from './AssistantSelectors'
import { getAIModels } from '../../services/ai-models.service'

vi.mock('../../services/ai-models.service', () => ({ getAIModels: vi.fn() }))
afterEach(() => { vi.useRealTimers(); vi.clearAllMocks() })

const models = [
  { profile: 'tuned_rag', name: 'Ayo-Noob-1.0', available: true },
  { profile: 'base_rag', name: 'Qwen2.5 7B NF4', available: false },
]
const props = { sourceMode: 'qa', modelProfile: 'tuned_rag', onSourceChange: vi.fn(), onModelChange: vi.fn() }

it('renders database names and disables only unavailable profiles', async () => {
  getAIModels.mockResolvedValue({ models })
  render(<AssistantSelectors {...props} />)
  await waitFor(() => expect(screen.getByRole('combobox', { name: 'Mô hình AI' })).toHaveTextContent('Ayo-Noob-1.0'))
  await userEvent.click(screen.getByRole('combobox', { name: 'Mô hình AI' }))
  expect(screen.getByRole('option', { name: 'Qwen2.5 7B NF4' })).toHaveAttribute('aria-disabled', 'true')
  expect(screen.getByText('Đang hoạt động')).toBeVisible()
  expect(screen.getByText('Không khả dụng')).toBeVisible()
})

it('refreshes status after a disconnect without silently switching the selected model', async () => {
  vi.useFakeTimers()
  getAIModels.mockResolvedValueOnce({ models }).mockRejectedValueOnce(new Error('Disconnected'))
  const onModelChange = vi.fn()
  render(<AssistantSelectors {...props} onModelChange={onModelChange} />)
  await act(async () => {})
  expect(screen.getByRole('combobox', { name: 'Mô hình AI' })).toHaveTextContent('Ayo-Noob-1.0')
  await act(async () => { await vi.advanceTimersByTimeAsync(10000) })
  expect(getAIModels).toHaveBeenCalledTimes(2)
  onModelChange.mockClear()
  await act(async () => { screen.getByRole('combobox', { name: 'Mô hình AI' }).click() })
  expect(screen.getByRole('option', { name: 'Ayo-Noob-1.0' })).toHaveAttribute('aria-disabled', 'true')
  expect(onModelChange).not.toHaveBeenCalled()
})
