import { useCallback, useEffect, useState } from 'react'
import { adminRequest } from '../services/admin.service'

export default function useAdminData(path, { keepDataOnError = false } = {}) {
  const [revision, setRevision] = useState(0)
  const [state, setState] = useState({ path: null, data: null, loading: true, error: null, refreshError: null })
  const refresh = useCallback(() => {
    setState(previous => (
      previous.path === path && (previous.error || previous.data === null)
        ? { ...previous, loading: true, error: null, refreshError: null }
        : previous
    ))
    setRevision(value => value + 1)
  }, [path])
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    adminRequest(path, { signal: controller.signal }).then(
      data => { if (!controller.signal.aborted) setState({ path, data, loading: false, error: null, refreshError: null }) },
      error => {
        if (controller.signal.aborted) return
        setState(previous => (
          keepDataOnError && previous.path === path && previous.data !== null
            ? { ...previous, loading: false, error: null, refreshError: error }
            : { path, data: null, loading: false, error, refreshError: null }
        ))
      },
    )
    return () => controller.abort()
  }, [path, revision, keepDataOnError])
  // A new query never displays rows from the previous filter or account.
  return { ...((state.path === path) ? state : { data: null, error: null, refreshError: null, loading: true }), refresh }
}
