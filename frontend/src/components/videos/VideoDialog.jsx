import { useId, useRef } from 'react'
import { createPortal } from 'react-dom'
import { X } from 'lucide-react'
import { useOverlayLayer } from '../../utils/overlayManager'

export default function VideoDialog({ title, pending, onClose, children, className = '' }) {
  const label = useId()
  const layer = useRef(null)
  const box = useRef(null)
  const portalTarget = document.fullscreenElement || document.body
  useOverlayLayer({
    elementRef: layer,
    trapRef: box,
    container: () => document.fullscreenElement || document.body,
    lockScroll: true,
    inertMode: 'siblings',
    onEscape: onClose,
    canEscape: !pending,
    focusSelector: 'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]',
    initialFocusSelector: 'input, textarea, select, button',
  })
  return createPortal(<div ref={layer} className="video-dialog-layer" onClick={(event) => { if (event.target === event.currentTarget && !pending) onClose() }}><section className={`video-dialog ${className}`} role="dialog" aria-modal="true" aria-labelledby={label} ref={box}><header><h2 id={label}>{title}</h2><button type="button" className="icon-button" aria-label="Đóng hộp thoại" disabled={pending} onClick={onClose}><X size={20} /></button></header>{children}</section></div>, portalTarget)
}
