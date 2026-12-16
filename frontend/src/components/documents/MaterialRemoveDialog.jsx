import StatusNotice from '../StatusNotice'
import { useId, useRef } from 'react'
import { createPortal } from 'react-dom'
import { Trash2 } from 'lucide-react'
import { useOverlayLayer } from '../../utils/overlayManager'

export default function MaterialRemoveDialog({ title, pending, error, onCancel, onConfirm, headingText = 'Gỡ học liệu?', descriptionText, confirmText = 'Xác nhận gỡ', pendingText = 'Đang gỡ…' }) {
  const heading = useId()
  const description = useId()
  const layer = useRef(null)
  const dialog = useRef(null)
  useOverlayLayer({
    elementRef: layer,
    trapRef: dialog,
    lockScroll: true,
    inertMode: 'siblings',
    onEscape: onCancel,
    canEscape: !pending,
    focusSelector: 'button:not(:disabled)',
    initialFocusSelector: 'button',
  })
  return createPortal(<div ref={layer} className="material-remove-layer" onClick={(event) => { if (event.target === event.currentTarget && !pending) onCancel() }}>
    <section ref={dialog} className="material-remove-dialog" role="dialog" aria-modal="true" aria-labelledby={heading} aria-describedby={description} aria-busy={pending}>
      <div className="material-remove-icon"><Trash2 size={26} /></div>
      <h2 id={heading}>{headingText}</h2>
      <p id={description}>{descriptionText || <>Bạn muốn gỡ học liệu <strong>{title}</strong>? Học viên sẽ không còn truy cập được học liệu này.</>}</p>
      {error && <StatusNotice variant="error" className="error-banner" role="alert">{error}</StatusNotice>}
      <div className="material-remove-actions">
        <button type="button" className="outline-button" disabled={pending} onClick={onCancel}>Hủy</button>
        <button type="button" className="material-danger-button" disabled={pending} onClick={onConfirm}>{pending ? pendingText : confirmText}</button>
      </div>
    </section>
  </div>, document.body)
}
