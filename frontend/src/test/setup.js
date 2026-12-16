import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach } from 'vitest'
import { clearTopToasts } from '../utils/topToast'

beforeEach(() => {
  window.history.replaceState(null, '', '/')
  window.sessionStorage.clear()
})
afterEach(() => { cleanup(); clearTopToasts() })
