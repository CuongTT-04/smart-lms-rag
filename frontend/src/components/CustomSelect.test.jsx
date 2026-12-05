import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import CustomSelect from './CustomSelect'

function Harness({ disabled = false, onChange = () => {} }) {
  const [value, setValue] = useState('PRIVATE')
  return <><label>Mức hiển thị<CustomSelect aria-label="Mức hiển thị" value={value} disabled={disabled} onChange={(event) => { setValue(event.target.value); onChange(event) }}><option value="PRIVATE">Riêng tư</option><option value="PUBLIC">Công khai</option><option value="LOCKED" disabled>Không khả dụng</option></CustomSelect></label><button type="button">Bên ngoài</button></>
}
describe('custom select', () => {
  it('shows descriptions in options and keeps only the selected title in the control', async () => {
    render(<CustomSelect aria-label="Nguồn" value="qa" onChange={() => {}}>
      <option value="qa" description="Trả lời theo tài liệu.">Theo học liệu</option>
      <option value="general" description="Kiến thức nền.">Kiến thức tổng quát</option>
    </CustomSelect>)
    const control = screen.getByRole('combobox', { name: 'Nguồn' })
    expect(control).toHaveTextContent('Theo học liệu')
    expect(control).not.toHaveTextContent('Trả lời theo tài liệu.')
    await userEvent.click(control)
    expect(screen.getByRole('option', { name: 'Theo học liệu', exact: true })).toHaveAccessibleDescription('Trả lời theo tài liệu.')
    expect(screen.getByText('Kiến thức nền.')).toBeVisible()
    await userEvent.keyboard('{Escape}')
    expect(control).toHaveAttribute('aria-expanded', 'false')
    expect(control).toHaveFocus()
  })
  it('renders custom options in a portal and updates the selected value', async () => {
    const change = vi.fn()
    const { container } = render(<Harness onChange={change} />)
    const control = screen.getByRole('combobox', { name: 'Mức hiển thị' })
    expect(control).toHaveTextContent('Riêng tư')
    expect(container.querySelector('select')).toBeNull()
    await userEvent.click(control)
    expect(control).toHaveAttribute('aria-expanded', 'true')
    expect(container.querySelector('[role=listbox]')).toBeNull()
    expect(screen.getByRole('option', { name: 'Riêng tư' })).toHaveAttribute('aria-selected', 'true')
    await userEvent.click(screen.getByRole('option', { name: 'Công khai' }))
    expect(change).toHaveBeenCalledWith({ target: { value: 'PUBLIC', name: undefined } })
    expect(control).toHaveTextContent('Công khai')
    expect(control).toHaveFocus()
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  })
  it('supports keyboard selection, skips disabled options and closes with Escape', async () => {
    render(<Harness />)
    const control = screen.getByRole('combobox')
    control.focus()
    await userEvent.keyboard('{ArrowDown}{End}{Enter}')
    expect(control).toHaveTextContent('Công khai')
    await userEvent.keyboard('{Enter}{Home}{Escape}')
    expect(control).toHaveTextContent('Công khai')
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
    expect(control).toHaveFocus()
  })
  it('supports type-ahead and Tab without committing a highlighted option', async () => {
    render(<Harness />)
    const control = screen.getByRole('combobox')
    control.focus()
    await userEvent.keyboard('c{Enter}')
    expect(control).toHaveTextContent('Công khai')
    await userEvent.keyboard('{Enter}{Home}{Tab}')
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
    expect(control).toHaveTextContent('Công khai')
    expect(screen.getByRole('button', { name: 'Bên ngoài' })).toHaveFocus()
  })
  it('closes on outside clicks and never selects disabled options', async () => {
    const change = vi.fn()
    render(<Harness onChange={change} />)
    await userEvent.click(screen.getByRole('combobox'))
    await userEvent.click(screen.getByRole('option', { name: 'Không khả dụng' }))
    expect(change).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Bên ngoài' }))
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  })
  it('does not open a disabled control', async () => {
    render(<Harness disabled />)
    await userEvent.click(screen.getByRole('combobox'))
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  })
  it('positions the menu above a trigger near the bottom of the viewport', async () => {
    render(<Harness />)
    const control = screen.getByRole('combobox')
    vi.spyOn(control, 'getBoundingClientRect').mockReturnValue({ top: 720, bottom: 764, left: 900, width: 200 })
    await userEvent.click(control)
    const popup = screen.getByRole('listbox').parentElement
    expect(Number.parseFloat(popup.style.top)).toBeLessThan(720)
    expect(Number.parseFloat(popup.style.left) + Number.parseFloat(popup.style.width)).toBeLessThanOrEqual(window.innerWidth - 12)
    fireEvent.resize(window)
    expect(screen.getByRole('listbox')).toBeVisible()
  })
  it('opens upward with left/right flexible width bounded to its container row', async () => {
    function RowHarness() {
      const boundaryRef = { current: { getBoundingClientRect: () => ({ left: 620, right: 980, width: 360 }) } }
      return <>
        <CustomSelect aria-label="Mô hình AI" value="tuned_rag" onChange={() => {}}
          placement="top" align="left" fitContent boundaryRef={boundaryRef}>
          <option value="tuned_rag" description="Đã tinh chỉnh.">Noob 1.0</option>
          <option value="base_rag" description="Qwen nguyên bản.">Base RAG</option>
        </CustomSelect>
        <CustomSelect aria-label="Chế độ" value="summary" onChange={() => {}}
          placement="top" align="right" fitContent boundaryRef={boundaryRef}>
          <option value="qa" description="Trả lời theo tài liệu, kèm nguồn.">Theo học liệu</option>
          <option value="summary" description="Tổng hợp nội dung theo trang PDF.">Tóm tắt học liệu</option>
        </CustomSelect>
      </>
    }
    vi.stubGlobal('innerWidth', 1024)
    vi.stubGlobal('innerHeight', 768)
    render(<RowHarness />)
    const leftControl = screen.getByRole('combobox', { name: 'Mô hình AI' })
    const rightControl = screen.getByRole('combobox', { name: 'Chế độ' })
    vi.spyOn(leftControl, 'getBoundingClientRect').mockReturnValue({ top: 520, bottom: 558, left: 620, right: 724, width: 104 })
    vi.spyOn(rightControl, 'getBoundingClientRect').mockReturnValue({ top: 520, bottom: 558, left: 820, right: 980, width: 160 })

    await userEvent.click(leftControl)
    const leftPopup = screen.getByRole('listbox', { name: 'Mô hình AI' }).parentElement
    expect(leftPopup).toHaveClass('is-flexible')
    expect(leftPopup.style.width).toBe('max-content')
    expect(leftPopup.style.left).toBe('620px')
    expect(leftPopup.style.minWidth).toBe('104px')
    expect(leftPopup.style.maxWidth).toBe('360px')
    expect(leftPopup.style.bottom).toBe(`${768 - 520 + 6}px`)
    expect(leftPopup.style.top).toBe('')

    await userEvent.click(rightControl)
    const rightPopup = screen.getByRole('listbox', { name: 'Chế độ' }).parentElement
    expect(rightPopup).toHaveClass('is-flexible')
    expect(rightPopup.style.width).toBe('max-content')
    expect(rightPopup.style.right).toBe(`${1024 - 980}px`)
    expect(rightPopup.style.left).toBe('')
    expect(rightPopup.style.minWidth).toBe('160px')
    expect(rightPopup.style.maxWidth).toBe('360px')
    expect(rightPopup.style.bottom).toBe(`${768 - 520 + 6}px`)
    vi.unstubAllGlobals()
  })
})
