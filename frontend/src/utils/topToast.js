const MAX_VISIBLE_TOASTS = 3
const AUTO_DISMISS_MS = 3000
const EXIT_ANIMATION_MS = 220

let sequence = 0
let state = { visible: [], queue: [] }
const listeners = new Set()
const dismissTimers = new Map()
const removeTimers = new Map()
const hosts = []

function emit() {
  state = { visible: [...state.visible], queue: [...state.queue] }
  for (const listener of listeners) listener()
}

function clearToastTimers(id) {
  const dismissTimer = dismissTimers.get(id)
  if (dismissTimer) {
    clearTimeout(dismissTimer)
    dismissTimers.delete(id)
  }
  const removeTimer = removeTimers.get(id)
  if (removeTimer) {
    clearTimeout(removeTimer)
    removeTimers.delete(id)
  }
}

function scheduleDismiss(id, durationMs) {
  clearToastTimers(id)
  const timer = setTimeout(() => {
    dismissTimers.delete(id)
    dismissTopToast(id)
  }, durationMs)
  dismissTimers.set(id, timer)
}

function promoteFromQueue() {
  while (state.visible.length < MAX_VISIBLE_TOASTS && state.queue.length > 0) {
    const [next, ...rest] = state.queue
    state.queue = rest
    // Prepend so the newly entering toast appears at the top and pushes older ones down.
    state.visible = [next, ...state.visible]
    scheduleDismiss(next.id, next.durationMs)
  }
}

export function pushTopToast({ variant = 'success', message, content = null, durationMs = AUTO_DISMISS_MS }) {
  const text = String(message || '').trim()
  if (!text) return null
  const toast = {
    id: `top-toast-${++sequence}`,
    variant: ['success', 'error', 'warning', 'info'].includes(variant) ? variant : 'success',
    message: text,
    content,
    durationMs,
    closing: false,
  }
  if (state.visible.length < MAX_VISIBLE_TOASTS) {
    state.visible = [toast, ...state.visible]
    scheduleDismiss(toast.id, durationMs)
  } else {
    state.queue = [...state.queue, toast]
  }
  emit()
  return toast.id
}

export function dismissTopToast(id) {
  const target = state.visible.find((item) => item.id === id)
  if (!target || target.closing) return
  clearToastTimers(id)
  state.visible = state.visible.map((item) => (item.id === id ? { ...item, closing: true } : item))
  emit()
  const timer = setTimeout(() => {
    removeTimers.delete(id)
    state.visible = state.visible.filter((item) => item.id !== id)
    promoteFromQueue()
    emit()
  }, EXIT_ANIMATION_MS)
  removeTimers.set(id, timer)
}

export function clearTopToasts() {
  for (const id of [...dismissTimers.keys(), ...removeTimers.keys()]) clearToastTimers(id)
  state = { visible: [], queue: [] }
  emit()
}

export function subscribeTopToasts(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function getTopToastsSnapshot() {
  return state
}

export function registerToastHost(hostId) {
  if (!hosts.includes(hostId)) hosts.push(hostId)
  return () => {
    const idx = hosts.indexOf(hostId)
    if (idx >= 0) hosts.splice(idx, 1)
    emit()
  }
}

export function isPrimaryToastHost(hostId) {
  return hosts.length === 0 || hosts[0] === hostId
}
