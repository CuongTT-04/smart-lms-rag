import { useCallback } from 'react'
import { AdminToastContext } from '../hooks/admin-toast'
import { pushTopToast } from '../../utils/topToast'
import TopToastViewport from '../../components/TopToastViewport'

export default function AdminToastProvider({ children }) {
  const notify = useCallback((message, variant = 'success') => {
    pushTopToast({ message, variant })
  }, [])
  return <AdminToastContext.Provider value={notify}>{children}<TopToastViewport label="Thông báo quản trị" /></AdminToastContext.Provider>
}
