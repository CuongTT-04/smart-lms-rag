import { createContext, useContext } from 'react'

export const AdminToastContext = createContext(() => {})
export const useAdminToast = () => useContext(AdminToastContext)
