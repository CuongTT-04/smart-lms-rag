import { Children, isValidElement, useEffect, useEffectEvent, useRef } from 'react'
import { pushTopToast } from '../utils/topToast'
import TopToastViewport from './TopToastViewport'

function textOf(children) {
  return Children.toArray(children).map(child => isValidElement(child)
    ? textOf(child.props.children)
    : typeof child === 'string' || typeof child === 'number' ? child : '').join('')
}

// Keep feedback state with its screen, but present it through the shared queue.
export default function StatusNotice({ children, variant = 'error', className = '', 'data-variant': tone }) {
  const resolved = tone || (className.includes('success') ? 'success'
    : className.includes('warning') ? 'warning' : className.includes('info') ? 'info' : variant)
  const message = textOf(children).trim()
  const last = useRef('')
  const content = Children.toArray(children).filter(child => !isValidElement(child)
    || (child.type === 'button' ? !/^Đóng thông báo/.test(child.props['aria-label'] || '')
      : typeof child.type === 'string' || child.type === Symbol.for('react.fragment')))
  const publish = useEffectEvent(() => pushTopToast({ variant: resolved, message, content }))
  useEffect(() => {
    const key = `${resolved}:${message}`
    if (message && last.current !== key) { last.current = key; publish() }
  }, [message, resolved])
  return <TopToastViewport />
}
