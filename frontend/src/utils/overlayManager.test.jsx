import { useRef } from 'react'
import { createPortal } from 'react-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render } from '@testing-library/react'
import { markEscapeHandled, useOverlayLayer } from './overlayManager'

function ParentWorkspace({ children }) {
  const layer = useRef(null)
  useOverlayLayer({
    elementRef: layer,
    lockScroll: true,
    inertMode: 'target',
    inertTarget: () => document.getElementById('app-root-fixture'),
  })
  return createPortal(<section ref={layer} className="workspace-fixture">{children}</section>, document.body)
}

function ChildDialog({ onClose, busy = false, label = 'child' }) {
  const layer = useRef(null)
  const box = useRef(null)
  useOverlayLayer({
    elementRef: layer,
    trapRef: box,
    lockScroll: true,
    inertMode: 'siblings',
    onEscape: onClose,
    canEscape: !busy,
    initialFocusSelector: 'button',
  })
  return createPortal(
    <div ref={layer} data-testid={label}>
      <section ref={box} role="dialog" aria-label={label}>
        <button type="button" disabled={busy}>OK</button>
      </section>
    </div>,
    document.body,
  )
}

describe('overlayManager', () => {
  afterEach(() => {
    document.body.style.overflow = ''
    document.getElementById('app-root-fixture')?.remove()
  })

  it('restores root inert and original body overflow even when parent workspace unmounts before child dialog', () => {
    const root = document.createElement('div')
    root.id = 'app-root-fixture'
    document.body.appendChild(root)
    document.body.style.overflow = 'auto'

    const { rerender } = render(
      <ParentWorkspace>
        <ChildDialog onClose={vi.fn()} />
      </ParentWorkspace>,
    )

    expect(root.inert).toBe(true)
    expect(document.body.style.overflow).toBe('hidden')

    rerender(null)

    expect(root.inert).toBe(false)
    expect(document.body.style.overflow).toBe('auto')
  })

  it('closes only the topmost dialog on Escape and respects busy top dialog and handled select Escape', () => {
    const firstClose = vi.fn()
    const secondClose = vi.fn()

    const { rerender } = render(
      <>
        <ChildDialog label="first" onClose={firstClose} />
        <ChildDialog label="second" onClose={secondClose} busy />
      </>,
    )

    fireEvent.keyDown(document, { key: 'Escape' })
    expect(secondClose).not.toHaveBeenCalled()
    expect(firstClose).not.toHaveBeenCalled()

    rerender(
      <>
        <ChildDialog label="first" onClose={firstClose} />
        <ChildDialog label="second" onClose={secondClose} busy={false} />
      </>,
    )

    const handled = new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true })
    markEscapeHandled(handled)
    document.dispatchEvent(handled)
    expect(secondClose).not.toHaveBeenCalled()

    fireEvent.keyDown(document, { key: 'Escape' })
    expect(secondClose).toHaveBeenCalledTimes(1)
    expect(firstClose).not.toHaveBeenCalled()
  })
})
