import { useEffect, useId, useState, useSyncExternalStore } from 'react'
import { createPortal } from 'react-dom'
import { AlertCircle, CheckCircle2, Info, TriangleAlert, X } from 'lucide-react'
import {
  dismissTopToast,
  getTopToastsSnapshot,
  isPrimaryToastHost,
  registerToastHost,
  subscribeTopToasts,
} from '../utils/topToast'
import './top-toast.css'

export default function TopToastViewport({ label = 'Thông báo hệ thống' }) {
  const hostId = useId()
  const [target, setTarget] = useState(() => document.fullscreenElement || document.body)
  const { visible } = useSyncExternalStore(subscribeTopToasts, getTopToastsSnapshot, getTopToastsSnapshot)

  useEffect(() => registerToastHost(hostId), [hostId])
  useEffect(() => {
    const changed = () => setTarget(document.fullscreenElement || document.body)
    document.addEventListener('fullscreenchange', changed)
    return () => document.removeEventListener('fullscreenchange', changed)
  }, [])

  if (!isPrimaryToastHost(hostId)) return null

  return createPortal(
    <div className="top-toast-viewport" role="region" aria-label={label}>
      {visible.map((toast) => {
        const isError = toast.variant === 'error'
        const Icon = isError ? AlertCircle : toast.variant === 'warning' ? TriangleAlert : toast.variant === 'info' ? Info : CheckCircle2
        return (
          <div
            key={toast.id}
            role={isError ? 'alert' : 'status'}
            data-variant={toast.variant}
            aria-live={isError ? 'assertive' : 'polite'}
            className={`top-toast top-toast-${toast.variant} ${toast.variant}${toast.closing ? ' is-closing' : ''}`}
          >
            <span className="top-toast-icon" aria-hidden="true">
              <Icon size={18} />
            </span>
            <div className="top-toast-message" data-variant={toast.variant}>{toast.content || toast.message}</div>
            <button
              type="button"
              className="top-toast-close"
              aria-label="Đóng thông báo"
              onClick={() => dismissTopToast(toast.id)}
            >
              <X size={15} aria-hidden="true" />
            </button>
          </div>
        )
      })}
    </div>,
    target,
  )
}
