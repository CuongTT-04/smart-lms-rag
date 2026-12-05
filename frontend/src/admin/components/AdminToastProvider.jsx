import { useCallback, useEffect, useReducer, useRef } from 'react'
import { createPortal } from 'react-dom'
import { AlertCircle, CheckCircle2, X } from 'lucide-react'
import { AdminToastContext } from '../hooks/admin-toast'

function reducer(state, action) {
  if (action.type === 'add') return state.visible.length < 3
    ? { ...state, visible: [action.toast, ...state.visible] }
    : { ...state, queued: [...state.queued, action.toast] }
  if (action.type === 'leave') return { ...state, visible: state.visible.map(toast => toast.id === action.id ? { ...toast, leaving: true } : toast) }
  const visible = state.visible.filter(toast => toast.id !== action.id)
  return state.queued.length
    ? { visible: [state.queued[0], ...visible], queued: state.queued.slice(1) }
    : { ...state, visible }
}

function Toast({ toast, dismiss, remove }) {
  useEffect(() => {
    const timer = setTimeout(() => dismiss(toast.id), 3000)
    return () => clearTimeout(timer)
  }, [toast.id, dismiss])
  useEffect(() => {
    if (!toast.leaving) return
    const timer = setTimeout(() => remove(toast.id), 180)
    return () => clearTimeout(timer)
  }, [toast.leaving, toast.id, remove])
  const Icon = toast.tone === 'error' ? AlertCircle : CheckCircle2
  return <div className={`adm-toast-item${toast.leaving ? ' is-leaving' : ''}`}><div className="adm-toast-clip"><div className={`adm-toast ${toast.tone}`} role={toast.tone === 'error' ? 'alert' : 'status'} aria-atomic="true"><Icon size={19} aria-hidden="true" /><span>{toast.message}</span><button type="button" aria-label="Đóng thông báo quản trị" onClick={() => dismiss(toast.id)}><X size={16} aria-hidden="true" /></button></div></div></div>
}

export default function AdminToastProvider({ children }) {
  const [state, dispatch] = useReducer(reducer, { visible: [], queued: [] })
  const nextId = useRef(0)
  const notify = useCallback((message, tone = 'success') => {
    if (message) dispatch({ type: 'add', toast: { id: ++nextId.current, message, tone: tone === 'error' ? 'error' : 'success' } })
  }, [])
  const dismiss = useCallback(id => dispatch({ type: 'leave', id }), [])
  const remove = useCallback(id => dispatch({ type: 'remove', id }), [])
  return <AdminToastContext.Provider value={notify}>{children}{createPortal(<div className="notification-toasts adm-toast-viewport" role="region" aria-label="Thông báo quản trị">{state.visible.map(toast => <Toast key={toast.id} toast={toast} dismiss={dismiss} remove={remove} />)}</div>, document.body)}</AdminToastContext.Provider>
}
