import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import TopToastViewport from './TopToastViewport'
import { clearTopToasts, pushTopToast } from '../utils/topToast'

beforeEach(() => {
  vi.useFakeTimers()
  clearTopToasts()
})

afterEach(() => {
  clearTopToasts()
  vi.useRealTimers()
})

it('shows green success and red error toasts, pushes older toasts down, limits to 3 visible with queue, and auto-dismisses after 3s', () => {
  render(<TopToastViewport />)

  act(() => {
    pushTopToast({ variant: 'success', message: 'Thông báo 1' })
    pushTopToast({ variant: 'error', message: 'Thông báo 2' })
    pushTopToast({ variant: 'success', message: 'Thông báo 3' })
    pushTopToast({ variant: 'success', message: 'Thông báo 4 (chờ hàng đợi)' })
  })

  // Only 3 visible at once; newest is on top pushing older down
  const visibleNodes = document.querySelectorAll('.top-toast')
  expect(visibleNodes).toHaveLength(3)
  expect([...visibleNodes].map((node) => node.textContent)).toEqual([
    'Thông báo 3',
    'Thông báo 2',
    'Thông báo 1',
  ])
  expect(visibleNodes[0]).toHaveClass('top-toast-success')
  expect(visibleNodes[1]).toHaveClass('top-toast-error')
  expect(screen.queryByText('Thông báo 4 (chờ hàng đợi)')).not.toBeInTheDocument()

  // Still visible right before 3000ms
  act(() => { vi.advanceTimersByTime(2900) })
  expect(document.querySelectorAll('.top-toast')).toHaveLength(3)

  // At 3000ms they enter closing animation; after 220ms exit animation, queued toast #4 is promoted
  act(() => { vi.advanceTimersByTime(100) })
  expect(document.querySelectorAll('.top-toast.is-closing')).toHaveLength(3)

  act(() => { vi.advanceTimersByTime(220) })
  expect(screen.getByText('Thông báo 4 (chờ hàng đợi)')).toBeVisible()
  expect(document.querySelectorAll('.top-toast')).toHaveLength(1)

  // Toast #4 also auto-dismisses after 3000ms + 220ms exit
  act(() => { vi.advanceTimersByTime(3220) })
  expect(document.querySelectorAll('.top-toast')).toHaveLength(0)
})
