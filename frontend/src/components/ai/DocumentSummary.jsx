import { useEffect, useId, useRef, useState } from 'react'
import { ArrowUp, LoaderCircle } from 'lucide-react'
import { advanceSummaryTask, chatErrorMessage, getSummaryTask, sendChat } from '../../services/ai.service'
import { documentStatus } from '../../services/document.service'
import ChatAnswer from './ChatAnswer'

const MAX_PAGES = 20

function rangeErrors(start, end, pages) {
  const errors = {}
  for (const [key, value] of Object.entries({ start, end })) {
    if (!value.trim()) errors[key] = 'Vui lòng nhập số trang.'
    else if (!Number.isSafeInteger(Number(value)) || Number(value) < 1) errors[key] = 'Số trang phải là số nguyên lớn hơn 0.'
    else if (Number(value) > pages) errors[key] = `Học liệu chỉ có ${pages} trang PDF.`
  }
  if (!errors.start && !errors.end) {
    if (Number(start) > Number(end)) errors.end = 'Trang cuối phải lớn hơn hoặc bằng trang đầu.'
    else if (Number(end) - Number(start) + 1 > MAX_PAGES) errors.end = `Chỉ tóm tắt tối đa ${MAX_PAGES} trang mỗi lần.`
  }
  return errors
}

export default function DocumentSummary({ scope, documentId, selectors, onOpenCitation, modelProfile = 'tuned_rag' }) {
  const [start, setStart] = useState('1')
  const [end, setEnd] = useState('')
  const [metadata, setMetadata] = useState({ loading: true, pages: 0, error: '' })
  const [metadataRetry, setMetadataRetry] = useState(0)
  const [attempted, setAttempted] = useState(false)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [progress, setProgress] = useState(null)
  const request = useRef(null)
  const running = useRef(false)
  const task = useRef(null)
  const startInput = useRef(null)
  const endInput = useRef(null)
  const previousModel = useRef(modelProfile)
  const id = useId()
  const errors = attempted ? rangeErrors(start, end, metadata.pages) : {}
  useEffect(() => {
    const controller = new AbortController()
    Promise.resolve().then(async () => {
      if (controller.signal.aborted) return
      setMetadata({ loading: true, pages: 0, error: '' })
      try {
        // Resolve the current publication even if the session still holds an older version ID.
        let status = await documentStatus(documentId, '', controller.signal)
        if (controller.signal.aborted) return
        if (status.published_version_id && status.version_id !== status.published_version_id) {
          status = await documentStatus(documentId, status.published_version_id, controller.signal)
        }
        if (controller.signal.aborted) return
        if (status.document_id !== documentId || !status.published_version_id || status.version_id !== status.published_version_id || !Number.isSafeInteger(status.page_count) || status.page_count < 1) {
          throw new Error('Invalid published PDF metadata')
        }
        setMetadata({ loading: false, pages: status.page_count, error: '' })
        setStart('1'); setEnd(String(Math.min(status.page_count, MAX_PAGES))); setAttempted(false)
      } catch {
        if (!controller.signal.aborted) setMetadata({ loading: false, pages: 0, error: 'Chưa xác định được số trang của học liệu đang công bố. Hãy tải lại thông tin học liệu.' })
      }
    })
    return () => controller.abort()
  }, [documentId, metadataRetry])
  useEffect(() => () => request.current?.abort(), [])
  useEffect(() => {
    if (previousModel.current === modelProfile) return
    previousModel.current = modelProfile
    request.current?.abort()
    running.current = false
    task.current = null
    setBusy(false)
    setProgress(null)
  }, [modelProfile])
  async function summarize(event) {
    event.preventDefault()
    if (running.current || metadata.loading || !metadata.pages) return
    setAttempted(true)
    const invalid = rangeErrors(start, end, metadata.pages)
    if (Object.keys(invalid).length) {
      (invalid.start ? startInput : endInput).current?.focus()
      return
    }
    running.current = true
    const controller = new AbortController()
    request.current = controller
    setBusy(true); setError(''); setResult(null); setProgress(null)
    try {
      const payload = { ...scope, document_ids: [documentId], mode: 'summary',
        ...(modelProfile === 'base_rag' ? { model_profile: modelProfile } : {}),
        question: 'Tóm tắt nội dung học liệu theo phạm vi trang.', page_start: Number(start),
        page_end: Number(end) }
      const key = JSON.stringify(payload)
      if (task.current?.key !== key) task.current = { key, requestId: crypto.randomUUID(), id: null }
      let data = task.current.id ? await getSummaryTask(task.current.id, { signal: controller.signal }) :
        await sendChat({ ...payload, summary_request_id: task.current.requestId }, { signal: controller.signal })
      if (!data.id) throw { data: { code: 'GENERATION_CONFIG_MISMATCH' } }
      task.current.id = data.id
      while (!controller.signal.aborted && ['PENDING', 'PROCESSING'].includes(data.status)) {
        setProgress(data.progress)
        const previousSteps = data.progress?.steps
        data = await advanceSummaryTask(data.id, { signal: controller.signal })
        if (['PENDING', 'PROCESSING'].includes(data.status) && data.progress?.steps === previousSteps) {
          await new Promise((resolve, reject) => {
            const abort = () => { clearTimeout(timer); reject(new DOMException('Aborted', 'AbortError')) }
            const timer = setTimeout(() => { controller.signal.removeEventListener('abort', abort); resolve() }, 2000)
            controller.signal.addEventListener('abort', abort, { once: true })
            if (controller.signal.aborted) abort()
          })
        }
      }
      if (controller.signal.aborted) return
      if (data.status === 'FAILED') {
        task.current = null
        throw { data: data.error }
      }
      if (data.status !== 'COMPLETED' || data.result?.coverage?.method !== 'coherent_summary_v1') {
        task.current = null
        throw { data: { code: 'SUMMARY_GENERATION_FAILED' } }
      }
      setResult(data.result)
    } catch (failure) {
      if (!controller.signal.aborted) {
        const disconnected = task.current?.id && [0, 502, 504].includes(failure?.status)
        const resumable = disconnected || failure?.status === 429 || failure?.data?.code === 'GENERATION_BUSY'
        if (!resumable) task.current = null
        setError(disconnected
          ? 'Kết nối bị gián đoạn. Tiến độ đã được lưu; bấm nút gửi để tiếp tục.'
          : chatErrorMessage(failure))
      }
    } finally {
      if (!controller.signal.aborted) { running.current = false; setBusy(false) }
    }
  }
  return <section className="ai-summary-mode" aria-label="Tóm tắt nội dung học liệu">
    <div className="ai-chat-result ai-summary-output" aria-label="Kết quả tóm tắt">
    {!busy && !result && !error && <div className="ai-summary-intro"><strong>Tóm tắt học liệu</strong><p>Chọn phạm vi trang PDF để Ayo tổng hợp nội dung, kèm nguồn đối chiếu.</p></div>}
    {metadata.loading && <p className="ai-chat-empty" role="status">Đang kiểm tra số trang PDF…</p>}
    {metadata.error && <div><p className="error-banner" role="alert">{metadata.error}</p><button className="ai-chat-retry" type="button" onClick={() => setMetadataRetry(value => value + 1)}>Tải lại thông tin học liệu</button></div>}
    {error && <p role="alert" className="error-banner">{error}</p>}
    {busy && <p className="ai-thinking" role="status">{!progress ? 'Đang chuẩn bị tóm tắt…' : progress.phase === 'map' ? `Đang đọc học liệu · ${progress.blocks_read}/${progress.blocks_total} phần` : 'Đang tổng hợp nội dung…'}</p>}
    {result && <div className="ai-summary-result">
      <p>Trang PDF {result.coverage.page_start}–{result.coverage.page_end} / {result.coverage.document_pages} · {result.coverage.chunks_scanned} đoạn đã đọc · {result.coverage.whole_document ? 'Toàn tài liệu' : 'Phạm vi đã chọn'}</p>
      <ChatAnswer result={result} animate={false} sourceLabel="Nguồn trong phạm vi tóm tắt" onOpenCitation={onOpenCitation} />
    </div>}
    </div>
    {selectors}
    <form className="ai-chat-compose ai-summary-compose" noValidate onSubmit={summarize} aria-label="Phạm vi tóm tắt">
      <div className="ai-summary-field">
        <label htmlFor={`${id}-start`}>Từ trang PDF</label>
        <input ref={startInput} id={`${id}-start`} type="number" min="1" max={metadata.pages || undefined} step="1" required value={start} disabled={busy || metadata.loading || !metadata.pages}
          aria-invalid={!!errors.start} aria-describedby={`${id}-help${errors.start ? ` ${id}-start-error` : ''}`} onChange={event => setStart(event.target.value)} />
        {errors.start && <span id={`${id}-start-error`} role="alert" className="ai-summary-field-error">{errors.start}</span>}
      </div>
      <div className="ai-summary-field">
        <label htmlFor={`${id}-end`}>Đến trang PDF</label>
        <input ref={endInput} id={`${id}-end`} type="number" min="1" max={metadata.pages || undefined} step="1" required value={end} disabled={busy || metadata.loading || !metadata.pages}
          aria-invalid={!!errors.end} aria-describedby={`${id}-help${errors.end ? ` ${id}-end-error` : ''}`} onChange={event => setEnd(event.target.value)} />
        {errors.end && <span id={`${id}-end-error`} role="alert" className="ai-summary-field-error">{errors.end}</span>}
      </div>
      <button className="ai-chat-send" type="submit" aria-label="Gửi yêu cầu tóm tắt" title="Gửi yêu cầu tóm tắt" disabled={busy || metadata.loading || !metadata.pages}>
        {busy ? <LoaderCircle className="ai-summary-spinner" size={19} aria-hidden="true" /> : <ArrowUp size={19} aria-hidden="true" />}
      </button>
    </form>
    <p id={`${id}-help`} className="ai-summary-help">{metadata.pages ? `Học liệu có ${metadata.pages} trang PDF · Tối đa ${MAX_PAGES} trang mỗi lần.` : 'Phạm vi được tính theo số trang PDF của học liệu.'}</p>
  </section>
}
