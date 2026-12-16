import StatusNotice from './StatusNotice'
import { useEffect, useId, useRef, useState } from 'react'
import { ArrowRight, BookOpen, LoaderCircle, Search, UserRound, X } from 'lucide-react'
import { describePublicCourseAccess, publicCatalogUrl, publicCourseUrl, searchPublicCourses } from '../services/publicCourse.service'

const SUGGEST_MIN_LENGTH = 2
const SUGGEST_DEBOUNCE_MS = 280
const SUGGEST_LIMIT = 5

function HighlightedText({ text, query }) {
  const source = String(text || '')
  const needle = String(query || '').trim()
  if (!needle) return source
  const escaped = needle.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const parts = source.split(new RegExp(`(${escaped})`, 'gi'))
  if (parts.length === 1) return source
  const lowerNeedle = needle.toLowerCase()
  return parts.map((part, index) => (
    part.toLowerCase() === lowerNeedle
      ? <mark className="pc-mark" key={`${index}-${part}`}>{part}</mark>
      : <span key={`${index}-${part}`}>{part}</span>
  ))
}

export default function PublicCourseSearchBar({
  initialQuery = '',
  variant = 'hero',
  label = 'Tìm khóa học công khai',
  placeholder = 'Bạn muốn học điều gì?',
  submitLabel = 'Tìm khóa học',
  enableSuggestions = true,
  onSubmit,
  onSelectCourse,
  onClear,
}) {
  const [query, setQuery] = useState(initialQuery)
  const [open, setOpen] = useState(false)
  const [activeIndex, setActiveIndex] = useState(-1)
  const [suggest, setSuggest] = useState({ key: '', rows: [], count: 0, error: '' })
  const containerRef = useRef(null)
  const inputRef = useRef(null)
  const inputId = useId()
  const listboxId = useId()

  const trimmed = query.trim()
  const shouldSuggest = enableSuggestions && open && trimmed.length >= SUGGEST_MIN_LENGTH
  const loading = shouldSuggest && suggest.key !== trimmed

  useEffect(() => {
    if (!shouldSuggest) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      searchPublicCourses({ q: trimmed, page: 1, pageSize: SUGGEST_LIMIT, signal: controller.signal })
        .then(data => {
          if (controller.signal.aborted) return
          setSuggest({ key: trimmed, rows: data.results, count: data.count, error: '' })
        })
        .catch(() => {
          if (controller.signal.aborted) return
          setSuggest({ key: trimmed, rows: [], count: 0, error: 'Chưa tải được gợi ý khóa học.' })
        })
    }, SUGGEST_DEBOUNCE_MS)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [shouldSuggest, trimmed])

  useEffect(() => {
    if (!open) return
    function handleOutside(event) {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false)
        setActiveIndex(-1)
      }
    }
    document.addEventListener('pointerdown', handleOutside)
    return () => document.removeEventListener('pointerdown', handleOutside)
  }, [open])

  const hasRows = suggest.key === trimmed && suggest.rows.length > 0
  const optionCount = hasRows ? suggest.rows.length + 1 : 0

  function triggerSearch(nextQuery) {
    const clean = String(nextQuery || '').trim()
    setOpen(false)
    setActiveIndex(-1)
    if (onSubmit) {
      onSubmit(clean)
      return
    }
    window.location.assign(publicCatalogUrl({ q: clean }))
  }

  function triggerCourse(course) {
    setOpen(false)
    setActiveIndex(-1)
    if (onSelectCourse) {
      onSelectCourse(course)
      return
    }
    window.location.assign(publicCourseUrl(course.id))
  }

  function handleChange(event) {
    const value = event.target.value
    setQuery(value)
    setActiveIndex(-1)
    if (value.trim().length >= SUGGEST_MIN_LENGTH) {
      setOpen(true)
    } else {
      setOpen(false)
    }
  }

  function handleClear() {
    setQuery('')
    setOpen(false)
    setActiveIndex(-1)
    setSuggest({ key: '', rows: [], count: 0, error: '' })
    inputRef.current?.focus()
    if (onClear) onClear()
  }

  function handleKeyDown(event) {
    if (!shouldSuggest) return
    if (event.key === 'Escape') {
      event.preventDefault()
      setOpen(false)
      setActiveIndex(-1)
      return
    }
    if (event.key === 'ArrowDown' && optionCount > 0) {
      event.preventDefault()
      setActiveIndex(current => (current + 1) % optionCount)
      return
    }
    if (event.key === 'ArrowUp' && optionCount > 0) {
      event.preventDefault()
      setActiveIndex(current => (current <= 0 ? optionCount - 1 : current - 1))
      return
    }
    if (event.key === 'Enter' && activeIndex >= 0 && hasRows) {
      event.preventDefault()
      if (activeIndex < suggest.rows.length) {
        triggerCourse(suggest.rows[activeIndex])
      } else {
        triggerSearch(trimmed)
      }
    }
  }

  function handleSubmit(event) {
    event.preventDefault()
    triggerSearch(query)
  }

  const activeDescendant = shouldSuggest && activeIndex >= 0 ? `${listboxId}-opt-${activeIndex}` : undefined

  return (
    <div className={`pc-search-shell pc-search-${variant}`} ref={containerRef}>
      <form className="lp-search pc-search-form" role="search" onSubmit={handleSubmit}>
        <label className="lp-search-label" htmlFor={inputId}>{label}</label>
        <Search size={21} aria-hidden="true" />
        <input
          ref={inputRef}
          type="search"
          id={inputId}
          placeholder={placeholder}
          maxLength={120}
          autoComplete="off"
          value={query}
          aria-autocomplete={enableSuggestions ? 'list' : undefined}
          aria-expanded={enableSuggestions ? shouldSuggest : undefined}
          aria-controls={shouldSuggest ? listboxId : undefined}
          aria-activedescendant={activeDescendant}
          onFocus={() => {
            if (enableSuggestions && trimmed.length >= SUGGEST_MIN_LENGTH) setOpen(true)
          }}
          onChange={handleChange}
          onKeyDown={handleKeyDown}
        />
        {query && (
          <button
            type="button"
            className="pc-search-clear"
            onClick={handleClear}
            aria-label="Xóa từ khóa tìm kiếm"
          >
            <X size={16} aria-hidden="true" />
          </button>
        )}
        <button className="lp-button" type="submit">
          {submitLabel}<ArrowRight size={17} aria-hidden="true" />
        </button>
      </form>

      {shouldSuggest && (
        <div className="pc-suggest-panel" id={listboxId} role="listbox" aria-label="Gợi ý khóa học công khai">
          {loading ? (
            <div className="pc-suggest-status" role="status">
              <LoaderCircle size={17} className="spin" aria-hidden="true" />
              <span>Đang tìm gợi ý khóa học…</span>
            </div>
          ) : suggest.error ? (
            <StatusNotice variant="error" className="pc-suggest-status pc-suggest-error" role="alert">
              <span>{suggest.error}</span>
            </StatusNotice>
          ) : suggest.rows.length === 0 ? (
            <div className="pc-suggest-empty">
              <p>Chưa thấy khóa học khớp “{trimmed}”.</p>
              <a
                href={publicCatalogUrl()}
                className="pc-suggest-all-link"
                onClick={event => {
                  event.preventDefault()
                  triggerSearch('')
                }}
              >
                Xem tất cả khóa học công khai<ArrowRight size={15} aria-hidden="true" />
              </a>
            </div>
          ) : (
            <>
              <ul className="pc-suggest-list">
                {suggest.rows.map((course, index) => {
                  const access = describePublicCourseAccess(course)
                  const isActive = activeIndex === index
                  return (
                    <li key={course.id} role="presentation">
                      <a
                        id={`${listboxId}-opt-${index}`}
                        role="option"
                        aria-selected={isActive}
                        aria-label={course.teacher_name ? `${course.title} — ${course.teacher_name}` : course.title}
                        href={publicCourseUrl(course.id)}
                        className={`pc-suggest-item${isActive ? ' is-active' : ''}`}
                        onMouseEnter={() => setActiveIndex(index)}
                        onClick={event => {
                          if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
                          event.preventDefault()
                          triggerCourse(course)
                        }}
                      >
                        <span className="pc-suggest-icon" aria-hidden="true"><BookOpen size={18} /></span>
                        <span className="pc-suggest-body">
                          <strong><HighlightedText text={course.title} query={trimmed} /></strong>
                          <small>
                            {course.teacher_name ? (
                              <span className="pc-suggest-teacher">
                                <UserRound size={12} aria-hidden="true" />
                                {course.teacher_name}
                              </span>
                            ) : null}
                            <span className={`pc-pill pc-pill-${access.tone}`}>{access.shortBadge}</span>
                          </small>
                        </span>
                        <ArrowRight size={15} className="pc-suggest-arrow" aria-hidden="true" />
                      </a>
                    </li>
                  )
                })}
              </ul>
              <a
                id={`${listboxId}-opt-${suggest.rows.length}`}
                role="option"
                aria-selected={activeIndex === suggest.rows.length}
                href={publicCatalogUrl({ q: trimmed })}
                className={`pc-suggest-footer${activeIndex === suggest.rows.length ? ' is-active' : ''}`}
                onMouseEnter={() => setActiveIndex(suggest.rows.length)}
                onClick={event => {
                  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
                  event.preventDefault()
                  triggerSearch(trimmed)
                }}
              >
                <span>Xem tất cả {suggest.count} kết quả cho “{trimmed}”</span>
                <ArrowRight size={16} aria-hidden="true" />
              </a>
            </>
          )}
        </div>
      )}
    </div>
  )
}
