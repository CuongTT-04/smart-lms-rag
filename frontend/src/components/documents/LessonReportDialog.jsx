import StatusNotice from '../StatusNotice'
import { useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Flag } from 'lucide-react'
import { useOverlayLayer } from '../../utils/overlayManager'

export default function LessonReportDialog({ onCancel, onSubmit }) {
  const heading = useId()
  const dialog = useRef(null), layer = useRef(null), lock = useRef(false)
  const [reason, setReason] = useState(''), [opinion, setOpinion] = useState('')
  const [pending, setPending] = useState(false), [error, setError] = useState('')
  useOverlayLayer({
    elementRef: layer,
    trapRef: dialog,
    lockScroll: true,
    inertMode: 'siblings',
    onEscape: onCancel,
    canEscape: () => !lock.current,
    focusSelector: 'input:not(:disabled), textarea:not(:disabled), button:not(:disabled)',
    initialFocusSelector: 'input',
  })
  async function send(event) {
    event.preventDefault()
    if (lock.current || !reason.trim()) return
    lock.current = true; setPending(true); setError('')
    try { await onSubmit({ reason: reason.trim(), opinion: opinion.trim() }) }
    catch { setError('Không thể gửi báo cáo. Vui lòng thử lại.'); lock.current = false; setPending(false) }
  }
  return createPortal(<div ref={layer} className="material-remove-layer" onClick={(event) => { if (event.target === event.currentTarget && !lock.current) onCancel() }}>
    <section ref={dialog} className="material-remove-dialog lesson-report-dialog" role="dialog" aria-modal="true" aria-labelledby={heading} aria-busy={pending}>
      <div className="lesson-report-icon"><Flag size={26} /></div><h2 id={heading}>Báo cáo bài học</h2>
      <form onSubmit={send}>
        <label>Lý do<input value={reason} maxLength={300} required disabled={pending} onChange={(event) => setReason(event.target.value)} /></label>
        <label>Ý kiến của bạn<textarea value={opinion} maxLength={3000} disabled={pending} onChange={(event) => setOpinion(event.target.value)} /></label>
        {error && <StatusNotice variant="error" className="error-banner" role="alert">{error}</StatusNotice>}
        <div className="material-remove-actions"><button type="submit" className="solid-button" disabled={pending || !reason.trim()}>{pending ? 'Đang gửi…' : 'Gửi'}</button><button type="button" className="outline-button" disabled={pending} onClick={onCancel}>Hủy</button></div>
      </form>
    </section>
  </div>, document.body)
}
