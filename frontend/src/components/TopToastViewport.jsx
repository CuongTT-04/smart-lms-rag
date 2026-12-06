import { useEffect, useId, useSyncExternalStore } from 'react'
import { createPortal } from 'react-dom'
import { AlertCircle, CheckCircle2, X } from 'lucide-react'
import {
  dismissTopToast,
  getTopToastsSnapshot,
  isPrimaryToastHost,
  registerToastHost,
  subscribeTopToasts,
} from '../utils/topToast'
import './top-toast.css'

export default function TopToastViewport() {
  const hostId = useId()
  const { visible } = useSyncExternalStore(subscribeTopToasts, getTopToastsSnapshot, getTopToastsSnapshot)

  useEffect(() => registerToastHost(hostId), [hostId])

  if (!isPrimaryToastHost(hostId) || visible.length === 0) return null

  return createPortal(
    <div className="top-toast-viewport" aria-label="Thông báo hệ thống">
      {visible.map((toast) => {
        const isError = toast.variant === 'error'
        return (
          <div
            key={toast.id}
            role={isError ? 'alert' : 'status'}
            aria-live={isError ? 'assertive' : 'polite'}
            className={`top-toast top-toast-${toast.variant}${toast.closing ? ' is-closing' : ''}`}
          >
            <span className="top-toast-icon" aria-hidden="true">
              {isError ? <AlertCircle size={18} /> : <CheckCircle2 size={18} />}
            </span>
            <span className="top-toast-message">{toast.message}</span>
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
    document.body,
  )
}
