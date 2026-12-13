import { useEffect, useRef } from 'react'

const DEFAULT_FOCUS_SELECTOR = 'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
const EXEMPT_OVERLAY_CLASSES = ['notification-toasts', 'top-toast-viewport', 'custom-select-popup']

let nextId = 1
const stack = []
let savedOverflow = null
const managedInert = new Map()
let keydownBound = false

function isExemptNode(node) {
  return EXEMPT_OVERLAY_CLASSES.some((name) => node.classList?.contains(name))
}

function getFocusable(root, selector = DEFAULT_FOCUS_SELECTOR, filterVisible = false) {
  if (!root) return []
  const nodes = [...root.querySelectorAll(selector)].filter((node) => !node.disabled && !node.hidden && node.getAttribute('aria-hidden') !== 'true')
  return filterVisible ? nodes.filter((node) => node.getClientRects().length > 0) : nodes
}

function syncScrollLock() {
  const locked = stack.some((entry) => entry.lockScroll)
  if (locked) {
    if (savedOverflow === null) savedOverflow = { value: document.body.style.overflow }
    document.body.style.overflow = 'hidden'
  } else if (savedOverflow !== null) {
    document.body.style.overflow = savedOverflow.value
    savedOverflow = null
  }
}

function syncInert() {
  const desired = new Set()
  const activeElements = stack.map((entry) => entry.getElement?.() || null)
  for (let i = 0; i < stack.length; i += 1) {
    const entry = stack[i]
    const upperElements = activeElements.slice(i).filter(Boolean)
    if (entry.inertMode === 'target') {
      const target = typeof entry.inertTarget === 'function' ? entry.inertTarget() : entry.inertTarget
      if (target && target instanceof Element && !upperElements.some((el) => el === target || target.contains(el))) {
        desired.add(target)
      }
    } else if (entry.inertMode === 'siblings') {
      const own = activeElements[i]
      const container = (typeof entry.getContainer === 'function' ? entry.getContainer() : null) || own?.parentElement || document.body
      if (!container) continue
      for (const child of container.children) {
        if (upperElements.some((el) => el === child || child.contains(el))) continue
        if (isExemptNode(child)) continue
        desired.add(child)
      }
    }
  }
  for (const [node, original] of [...managedInert.entries()]) {
    if (!desired.has(node)) {
      if (node.isConnected) node.inert = original
      else node.inert = original
      managedInert.delete(node)
    }
  }
  for (const node of desired) {
    if (!managedInert.has(node)) managedInert.set(node, Boolean(node.inert))
    node.inert = true
  }
}

function onDocumentKeyDown(event) {
  if (!stack.length) return
  if (event.key === 'Escape') {
    if (event.defaultPrevented || event.__ohayoEscapeHandled) return
    const top = stack.at(-1)
    if (!top?.onEscape) return
    event.preventDefault()
    if (!top.canEscape || top.canEscape()) top.onEscape()
    return
  }
  if (event.key === 'Tab') {
    for (let i = stack.length - 1; i >= 0; i -= 1) {
      const entry = stack[i]
      const trap = entry.getTrapElement?.()
      if (!trap) continue
      const notices = [...document.querySelectorAll('.top-toast-viewport')]
      const nodes = [...new Set([...getFocusable(trap, entry.focusSelector, entry.filterVisible),
        ...notices.flatMap(node => getFocusable(node, entry.focusSelector, entry.filterVisible))])]
      if (!nodes.length) {
        event.preventDefault()
        return
      }
      if (notices.some(node => node.querySelector('button, a[href]'))) {
        event.preventDefault()
        const index = nodes.indexOf(document.activeElement)
        nodes[(index + (event.shiftKey ? -1 : 1) + nodes.length) % nodes.length].focus()
        return
      }
      const first = nodes[0]
      const last = nodes.at(-1)
      if (!nodes.includes(document.activeElement)) {
        event.preventDefault()
        ;(event.shiftKey ? last : first).focus()
      } else if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
      return
    }
  }
}

function syncListeners() {
  if (stack.length > 0 && !keydownBound) {
    document.addEventListener('keydown', onDocumentKeyDown)
    keydownBound = true
  } else if (stack.length === 0 && keydownBound) {
    document.removeEventListener('keydown', onDocumentKeyDown)
    keydownBound = false
  }
}

export function registerOverlay(entry) {
  const record = { id: nextId++, ...entry }
  stack.push(record)
  syncScrollLock()
  syncInert()
  syncListeners()
  return () => {
    const index = stack.findIndex((item) => item.id === record.id)
    if (index >= 0) stack.splice(index, 1)
    syncScrollLock()
    syncInert()
    syncListeners()
  }
}

export function markEscapeHandled(event) {
  if (!event) return
  event.__ohayoEscapeHandled = true
  if (event.nativeEvent) event.nativeEvent.__ohayoEscapeHandled = true
}

export function useOverlayLayer({
  active = true,
  elementRef = null,
  container = null,
  lockScroll = false,
  inertMode = 'none',
  inertTarget = null,
  onEscape = null,
  canEscape = true,
  trapRef = null,
  focusSelector = DEFAULT_FOCUS_SELECTOR,
  filterVisible = false,
  initialFocusSelector = null,
  restoreFocus = true,
  restoreFocusRef = null,
} = {}) {
  const latest = useRef({})
  useEffect(() => {
    latest.current = {
      elementRef,
      container,
      inertTarget,
      onEscape,
      canEscape,
      trapRef,
      focusSelector,
      filterVisible,
      restoreFocus,
      restoreFocusRef,
    }
  })

  useEffect(() => {
    if (!active) return
    const previous = document.activeElement
    const unregister = registerOverlay({
      lockScroll,
      inertMode,
      getElement: () => latest.current.elementRef?.current || null,
      getContainer: () => (typeof latest.current.container === 'function' ? latest.current.container() : latest.current.container),
      inertTarget: () => (typeof latest.current.inertTarget === 'function' ? latest.current.inertTarget() : latest.current.inertTarget),
      onEscape: () => latest.current.onEscape?.(),
      canEscape: () => {
        const check = latest.current.canEscape
        return typeof check === 'function' ? Boolean(check()) : Boolean(check)
      },
      getTrapElement: () => latest.current.trapRef?.current || null,
      focusSelector,
      filterVisible,
    })
    if (initialFocusSelector) {
      const root = latest.current.trapRef?.current || latest.current.elementRef?.current
      root?.querySelector(initialFocusSelector)?.focus()
    }
    return () => {
      unregister()
      const shouldRestore = latest.current.restoreFocusRef
        ? Boolean(latest.current.restoreFocusRef.current)
        : Boolean(latest.current.restoreFocus)
      if (shouldRestore && previous?.isConnected && typeof previous.focus === 'function') {
        previous.focus()
      }
    }
  }, [active, lockScroll, inertMode, focusSelector, filterVisible, initialFocusSelector])
}
