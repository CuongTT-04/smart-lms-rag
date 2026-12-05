import { Children, isValidElement, useEffect, useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Check, ChevronDown } from 'lucide-react'
import { markEscapeHandled } from '../utils/overlayManager'

export default function CustomSelect({
  children, value, onChange, disabled = false, id, name, 'aria-label': label,
  placement = 'auto', align = 'left', fitContent = false, boundaryRef = null,
}) {
  const generatedId = useId()
  const controlId = id || `select-${generatedId}`
  const listId = `${controlId}-options`
  const options = Children.toArray(children).filter(isValidElement).map((child) => ({ value: child.props.value, label: child.props.children, description: child.props.description, disabled: !!child.props.disabled }))
  const hasDescriptions = options.some((option) => option.description)
  const selected = options.findIndex((option) => option.value === value)
  const [open, setOpen] = useState(false)
  const [visible, setVisible] = useState(false)
  const [active, setActive] = useState(0)
  const [position, setPosition] = useState({})
  const trigger = useRef(null)
  const popup = useRef(null)
  const typed = useRef({ text: '', time: 0 })
  const expanded = open && !disabled

  useEffect(() => {
    if (expanded) return
    const timer = setTimeout(() => setVisible(false), 150)
    return () => clearTimeout(timer)
  }, [expanded])

  function measure() {
    const rect = trigger.current.getBoundingClientRect()
    const below = window.innerHeight - rect.bottom - 16
    const above = rect.top - 16
    const desired = Math.min(320, options.reduce((height, option) => height + (option.description ? 64 : 44), 12))
    const openUpward = placement === 'top' || (placement === 'auto' && below < desired && above > below)
    const maxHeight = Math.max(44, Math.min(320, openUpward ? above : below))
    const fontSize = getComputedStyle(trigger.current).fontSize
    if (fitContent || placement === 'top' || align === 'right') {
      const boundary = boundaryRef?.current?.getBoundingClientRect?.()
      const hasBoundary = boundary && boundary.width > 0
      const rightAnchor = rect.right || (rect.left + rect.width)
      const horizontal = align === 'right'
        ? (() => {
            const minLeft = hasBoundary ? Math.max(12, boundary.left) : 12
            const maxWidth = Math.min(Math.max(rect.width, rightAnchor - minLeft), window.innerWidth - 24)
            const minWidth = Math.min(rect.width, maxWidth)
            return {
              width: fitContent ? 'max-content' : minWidth,
              minWidth,
              maxWidth,
              right: Math.max(12, window.innerWidth - rightAnchor),
            }
          })()
        : (() => {
            const maxRight = hasBoundary ? Math.min(window.innerWidth - 12, boundary.right) : window.innerWidth - 12
            const maxWidth = Math.min(Math.max(rect.width, maxRight - rect.left), window.innerWidth - 24)
            const minWidth = Math.min(rect.width, maxWidth)
            return {
              width: fitContent ? 'max-content' : minWidth,
              minWidth,
              maxWidth,
              left: Math.max(12, Math.min(rect.left, window.innerWidth - minWidth - 12)),
            }
          })()
      const vertical = openUpward
        ? { bottom: Math.max(12, window.innerHeight - rect.top + 6) }
        : { top: rect.bottom + 6 }
      const originX = align === 'right' ? 'right' : 'left'
      setPosition({
        fontSize,
        transformOrigin: `${openUpward ? 'bottom' : 'top'} ${originX}`,
        ...horizontal,
        ...vertical,
        maxHeight,
      })
      return
    }
    const width = Math.min(rect.width, window.innerWidth - 24)
    setPosition({ fontSize, transformOrigin: openUpward ? 'bottom center' : 'top center', width, left: Math.max(12, Math.min(rect.left, window.innerWidth - width - 12)), top: openUpward ? Math.max(12, rect.top - Math.min(desired, maxHeight) - 6) : rect.bottom + 6, maxHeight })
  }
  function show(index = selected) {
    if (disabled) return
    const next = index >= 0 && !options[index]?.disabled ? index : options.findIndex((option) => !option.disabled)
    setActive(next); measure(); setVisible(true); setOpen(true); typed.current = { text: '', time: 0 }
  }
  function choose(index) {
    const option = options[index]
    if (!option || option.disabled) return
    onChange?.({ target: { value: option.value, name } })
    setOpen(false); trigger.current?.focus()
  }
  useEffect(() => {
    if (!expanded) return
    const outside = (event) => {
      if (!trigger.current?.contains(event.target) && !popup.current?.contains(event.target)) setOpen(false)
    }
    // Portalling keeps menus clear of scrolling panels and clipped containers.
    const reposition = (event) => {
      if (!(event.target instanceof Node) || !popup.current?.contains(event.target)) measure()
    }
    document.addEventListener('pointerdown', outside)
    window.addEventListener('resize', reposition)
    window.addEventListener('scroll', reposition, true)
    return () => {
      document.removeEventListener('pointerdown', outside)
      window.removeEventListener('resize', reposition)
      window.removeEventListener('scroll', reposition, true)
    }
  })
  useEffect(() => {
    if (expanded && active >= 0) document.getElementById(`${listId}-${active}`)?.scrollIntoView?.({ block: 'nearest' })
  }, [expanded, active, listId])

  function keyDown(event) {
    if (event.key === 'Tab') { setOpen(false); return }
    if (event.key === 'Escape') { if (expanded) { event.preventDefault(); event.stopPropagation(); markEscapeHandled(event); setOpen(false) } return }
    if (['Enter', ' '].includes(event.key)) {
      event.preventDefault()
      if (expanded) choose(active)
      else show()
      return
    }
    const enabled = options.map((option, index) => !option.disabled ? index : -1).filter((index) => index >= 0)
    if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
      event.preventDefault()
      if (!expanded) { show(event.key === 'Home' ? enabled[0] : event.key === 'End' ? enabled.at(-1) : selected); return }
      const cursor = enabled.indexOf(active)
      const next = event.key === 'Home' ? enabled[0] : event.key === 'End' ? enabled.at(-1) : enabled[Math.max(0, Math.min(enabled.length - 1, cursor + (event.key === 'ArrowDown' ? 1 : -1)))]
      setActive(next ?? -1); return
    }
    if (event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault()
      const now = Date.now()
      const text = (now - typed.current.time < 700 ? typed.current.text : '') + event.key.toLocaleLowerCase('vi')
      typed.current = { text, time: now }
      const index = options.findIndex((option) => !option.disabled && String(option.label).toLocaleLowerCase('vi').startsWith(text))
      if (index >= 0) { if (!expanded) { measure(); setVisible(true); setOpen(true) } setActive(index) }
    }
  }
  return <>
    <button ref={trigger} id={controlId} type="button" role="combobox" className="custom-select-trigger" aria-label={label} aria-expanded={expanded} aria-haspopup="listbox" aria-controls={expanded ? listId : undefined} aria-activedescendant={expanded && active >= 0 ? `${listId}-${active}` : undefined} disabled={disabled} onClick={() => expanded ? setOpen(false) : show()} onKeyDown={keyDown} onBlur={(event) => { if (!popup.current?.contains(event.relatedTarget)) setOpen(false) }}><span>{options[selected]?.label ?? 'Chọn một giá trị'}</span><ChevronDown size={17} aria-hidden="true" /></button>
    {name && <input type="hidden" name={name} value={value} disabled={disabled} />}
    {(expanded || visible) && createPortal(<div ref={popup} aria-hidden={!expanded} inert={!expanded} className={`custom-select-popup${hasDescriptions ? ' has-descriptions' : ''}${fitContent ? ' is-flexible' : ''}${expanded ? '' : ' is-closing'}`} style={position}>
      <ul id={listId} role="listbox" aria-label={label}>{options.map((option, index) => <li key={option.value} id={`${listId}-${index}`} role="option"
        aria-label={option.description ? option.label : undefined}
        aria-describedby={option.description ? `${listId}-${index}-description` : undefined}
        aria-selected={option.value === value} aria-disabled={option.disabled || undefined}
        className={active === index ? 'is-active' : ''}
        onPointerMove={() => { if (!option.disabled) setActive(index) }}
        onMouseDown={(event) => event.preventDefault()} onClick={() => choose(index)}>
        {option.description ? <span className="custom-select-option-copy">
          <span className="custom-select-option-title">{option.label}</span>
          <span className="custom-select-option-description" id={`${listId}-${index}-description`}>{option.description}</span>
        </span> : <span>{option.label}</span>}
        {option.value === value && <Check size={17} aria-hidden="true" />}
      </li>)}</ul>
    </div>, document.body)}
  </>
}
