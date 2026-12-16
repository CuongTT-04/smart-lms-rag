import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import StatusNotice from './StatusNotice'
import TopToastViewport from './TopToastViewport'
import { StrictMode } from 'react'
import MaterialRemoveDialog from './documents/MaterialRemoveDialog'
import { clearTopToasts } from '../utils/topToast'

beforeEach(() => { vi.useFakeTimers(); clearTopToasts() })
afterEach(() => { clearTopToasts(); vi.useRealTimers() })

it('presents screen feedback only at the top, preserves retry actions, and expires after 3 seconds', () => {
  const retry = vi.fn()
  const view = render(<main><StatusNotice data-variant="warning">Chưa lưu được.<button onClick={retry}>Thử lại</button></StatusNotice></main>)
  expect(view.container.querySelector('[role=status]')).toBeNull()
  expect(screen.getByRole('status')).toHaveClass('top-toast-warning')
  fireEvent.click(screen.getByRole('button', { name: 'Thử lại' }))
  expect(retry).toHaveBeenCalledOnce()
  view.rerender(<main><StatusNotice data-variant="warning">Chưa lưu được.<button onClick={retry}>Thử lại</button></StatusNotice></main>)
  expect(document.querySelectorAll('.top-toast')).toHaveLength(1)
  act(() => vi.advanceTimersByTime(3220))
  expect(screen.queryByText('Chưa lưu được.')).not.toBeInTheDocument()
})

it('uses one queue across screens and retains success feedback after the source screen closes', () => {
  const view = render(<><TopToastViewport /><StatusNotice variant="success">Đã lưu</StatusNotice></>)
  expect(screen.getAllByText('Đã lưu')).toHaveLength(1)
  view.rerender(<TopToastViewport />)
  expect(screen.getByText('Đã lưu')).toBeVisible()
})

it('does not announce twice in StrictMode and can announce a later distinct error', () => {
  const view = render(<StrictMode><StatusNotice>Không lưu được.</StatusNotice></StrictMode>)
  expect(screen.getAllByRole('alert')).toHaveLength(1)
  view.rerender(<StrictMode><StatusNotice>Không kết nối được.</StatusNotice></StrictMode>)
  expect(screen.getAllByRole('alert')).toHaveLength(2)
})

it('keeps modal errors outside the dialog and allows keyboard access to the toast', () => {
  render(<MaterialRemoveDialog title="PDF" error="Không thể gỡ học liệu." onCancel={vi.fn()} onConfirm={vi.fn()} />)
  const toast = screen.getByRole('alert')
  expect(screen.getByRole('dialog')).not.toContainElement(toast)
  expect(toast.parentElement.inert).not.toBe(true)
  const confirm = screen.getByRole('button', { name: 'Xác nhận gỡ' })
  confirm.focus()
  fireEvent.keyDown(document, { key: 'Tab' })
  expect(screen.getByRole('button', { name: 'Đóng thông báo' })).toHaveFocus()
})

it('keeps notices visible in fullscreen and moves them back after fullscreen exit', () => {
  const view = render(<main><section data-testid="fullscreen" /><StatusNotice>Không lưu được.</StatusNotice></main>)
  const root = screen.getByTestId('fullscreen')
  const previous = Object.getOwnPropertyDescriptor(document, 'fullscreenElement')
  try {
    Object.defineProperty(document, 'fullscreenElement', { configurable: true, value: root })
    fireEvent(document, new Event('fullscreenchange'))
    expect(root).toContainElement(screen.getByRole('alert'))
    Object.defineProperty(document, 'fullscreenElement', { configurable: true, value: null })
    fireEvent(document, new Event('fullscreenchange'))
    expect(root).not.toContainElement(screen.getByRole('alert'))
    view.unmount()
  } finally {
    if (previous) Object.defineProperty(document, 'fullscreenElement', previous)
    else delete document.fullscreenElement
  }
})
