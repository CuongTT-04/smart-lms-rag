import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { AlertTriangle, ArrowUp, ArrowUpRight, History, LoaderCircle, MessageSquarePlus, Trash2, X } from 'lucide-react'
import { listConversations, createConversation, getConversation, deleteConversation, sendChat, chatErrorMessage } from '../../services/ai.service'
import ChatAnswer from './ChatAnswer'
import ChatUserMessage from './ChatUserMessage'
import DocumentSummary from './DocumentSummary'
import AssistantSelectors from './AssistantSelectors'
import TopToastViewport from '../TopToastViewport'
import { pushTopToast } from '../../utils/topToast'
import { useOverlayLayer } from '../../utils/overlayManager'

function restoreTurns(rows) {
  return rows.map(row => ({ id: row.id, position: row.position, question: row.question, createdAt: row.created_at,
    pending: row.status === 'PENDING', modelProfile: row.model_profile || row.result?.model_profile || 'tuned_rag', result: row.result, error: row.error ? chatErrorMessage({data: row.error}) : null, restored: true }))
}

function mergeTurns(previous, incoming) {
  const rows = new Map(previous.map(row => [row.id, row]))
  incoming.forEach(row => rows.set(row.id, row))
  return [...rows.values()].sort((a, b) => (a.position || 0) - (b.position || 0))
}

export default function DocumentAssistant({ scope, documentId, visible = true, onOpenCitation, toolbarTarget }) {
  const selectorKey = JSON.stringify({ ...scope, document_id: documentId })
  const selector = useMemo(() => JSON.parse(selectorKey), [selectorKey])
  const [conversation, setConversation] = useState(null)
  const [turns, setTurns] = useState([])
  const [question, setQuestion] = useState('')
  const [sourceMode, setSourceMode] = useState('qa')
  const [modelProfile, setModelProfile] = useState('tuned_rag')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [reload, setReload] = useState(0)
  const [olderBefore, setOlderBefore] = useState(null)
  const [olderLoading, setOlderLoading] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [historyClosing, setHistoryClosing] = useState(false)
  const historyId = useId()
  const [sessions, setSessions] = useState([])
  const [nextCursor, setNextCursor] = useState(null)
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyError, setHistoryError] = useState('')
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deletePending, setDeletePending] = useState(false)
  const deleteBackdropRef = useRef(null)
  const deleteDialogRef = useRef(null)
  const deleteLock = useRef(false)
  const initialized = useRef(false)
  const generation = useRef(0)
  const active = useRef(null)
  const sending = useRef(false)
  const olderRequest = useRef(null)
  const historyRequest = useRef(null)
  const currentConversation = useRef(null)
  const input = useRef(null)
  const historyTrigger = useRef(null)
  const historyAnchor = useRef(null)
  const thread = useRef(null)
  const content = useRef(null)
  const chatContent = useRef(null)
  const selectorFocus = useRef(null)
  const pinned = useRef(true)
  const blocked = busy || loading || !!loadError || !visible || turns.some(turn => turn.pending || turn.uncertain)
  const latest = turns.at(-1)
  const suggestions = latest?.result?.status === 'ANSWERED' && Array.isArray(latest.result.suggested_questions)
    ? [...new Set(latest.result.suggested_questions.slice(0, 3).filter(value => typeof value === 'string' && value.trim() && value.length <= 240).map(value => value.trim()))]
      .filter(value => !turns.some(turn => turn.question.trim().toLocaleLowerCase('vi') === value.toLocaleLowerCase('vi')))
    : []

  useEffect(() => {
    if (selectorFocus.current) {
      chatContent.current?.querySelector(`[role="combobox"][aria-label="${selectorFocus.current}"]`)?.focus()
      selectorFocus.current = null
    }
  }, [sourceMode, modelProfile])

  function closeHistory(restoreFocus = false) {
    setHistoryClosing(historyOpen); setHistoryOpen(false)
    if (restoreFocus) historyTrigger.current?.focus()
  }

  useEffect(() => {
    if (!historyClosing) return
    const timer = setTimeout(() => setHistoryClosing(false), 180)
    return () => clearTimeout(timer)
  }, [historyClosing])

  useOverlayLayer({
    active: Boolean(deleteTarget),
    elementRef: deleteBackdropRef,
    trapRef: deleteDialogRef,
    lockScroll: true,
    onEscape: () => { if (!deleteLock.current) setDeleteTarget(null) },
    initialFocusSelector: 'button',
  })

  useEffect(() => {
    if (!historyOpen || !visible || deleteTarget) return
    const outside = event => {
      if (!historyAnchor.current?.contains(event.target)) { setHistoryClosing(true); setHistoryOpen(false) }
    }
    const escape = event => {
      if (event.key === 'Escape') {
        event.preventDefault(); setHistoryClosing(true); setHistoryOpen(false); historyTrigger.current?.focus()
      }
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => { document.removeEventListener('pointerdown', outside); document.removeEventListener('keydown', escape) }
  }, [historyOpen, visible, deleteTarget])

  useEffect(() => () => { active.current?.abort(); olderRequest.current?.abort(); historyRequest.current?.abort() }, [])
  useEffect(() => {
    if (!visible || initialized.current) return
    const controller = new AbortController()
    const epoch = ++generation.current
    active.current = controller
    const valid = () => !controller.signal.aborted && generation.current === epoch
    Promise.resolve().then(async () => {
      try {
        const list = await listConversations(selector, { signal: controller.signal })
        if (!valid()) return
        setSessions(list.results); setNextCursor(list.next_cursor)
        if (list.results[0]) {
          const detail = await getConversation(list.results[0].id, { signal: controller.signal })
          if (!valid()) return
          currentConversation.current = detail.id
          setConversation(detail); setTurns(restoreTurns(detail.turns)); setOlderBefore(detail.next_before)
        }
        if (valid()) { initialized.current = true; setLoadError('') }
      } catch (error) {
        if (valid()) { initialized.current = true; setLoadError(chatErrorMessage(error)) }
      } finally { if (valid()) setLoading(false) }
    })
    return () => controller.abort()
  }, [selector, visible, reload])

  useEffect(() => {
    const scroll = () => { if (pinned.current && thread.current) thread.current.scrollTop = thread.current.scrollHeight }
    scroll()
    if (!window.ResizeObserver || !content.current) return
    const observer = new ResizeObserver(scroll)
    observer.observe(content.current)
    return () => observer.disconnect()
  }, [turns])

  useEffect(() => {
    if (!historyOpen) return
    const controller = new AbortController()
    historyRequest.current?.abort(); historyRequest.current = controller
    Promise.resolve().then(async () => {
      if (controller.signal.aborted) return
      setHistoryLoading(true); setHistoryError('')
      try {
        const list = await listConversations(selector, { signal: controller.signal })
        if (!controller.signal.aborted) { setSessions(list.results); setNextCursor(list.next_cursor) }
      } catch (error) { if (!controller.signal.aborted) setHistoryError(chatErrorMessage(error)) }
      finally { if (!controller.signal.aborted) setHistoryLoading(false) }
    })
    return () => controller.abort()
  }, [historyOpen, selector])

  useEffect(() => {
    if (!conversation?.id || busy || !visible || !turns.some(turn => turn.pending)) return
    const controller = new AbortController()
    const epoch = generation.current
    const timer = setInterval(async () => {
      try {
        const detail = await getConversation(conversation.id, { signal: controller.signal })
        if (!controller.signal.aborted && generation.current === epoch) setTurns(previous => mergeTurns(previous, restoreTurns(detail.turns)))
      } catch (error) {
        if (!controller.signal.aborted && generation.current === epoch) { setTurns([]); setLoadError(chatErrorMessage(error)) }
      }
    }, 2500)
    return () => { clearInterval(timer); controller.abort() }
  }, [conversation?.id, busy, visible, turns])

  function newChat() {
    setSourceMode('qa')
    sending.current = false
    active.current?.abort(); olderRequest.current?.abort(); ++generation.current
    initialized.current = true; currentConversation.current = null; pinned.current = true
    setConversation(null); setTurns([]); setQuestion(''); setBusy(false); setLoading(false)
    setLoadError(''); closeHistory(); setOlderBefore(null); setOlderLoading(false)
    if (input.current) { input.current.style.height = '24px'; input.current.focus() }
  }

  async function selectConversation(id) {
    setSourceMode('qa')
    sending.current = false
    active.current?.abort(); olderRequest.current?.abort()
    const controller = new AbortController(), epoch = ++generation.current
    active.current = controller; currentConversation.current = id; initialized.current = true
    closeHistory(); setTurns([]); setQuestion(''); setBusy(false); setLoading(true); setLoadError(''); setOlderLoading(false)
    pinned.current = true
    try {
      const detail = await getConversation(id, { signal: controller.signal })
      if (!controller.signal.aborted && generation.current === epoch) {
        setConversation(detail); setTurns(restoreTurns(detail.turns)); setOlderBefore(detail.next_before)
      }
    } catch (error) { if (!controller.signal.aborted && generation.current === epoch) setLoadError(chatErrorMessage(error)) }
    finally { if (!controller.signal.aborted && generation.current === epoch) setLoading(false) }
  }

  async function moreHistory() {
    const controller = new AbortController()
    historyRequest.current?.abort(); historyRequest.current = controller
    setHistoryLoading(true)
    try {
      const list = await listConversations(selector, { signal: controller.signal, cursor: nextCursor })
      if (!controller.signal.aborted) { setSessions(previous => [...previous, ...list.results.filter(row => !previous.some(p => p.id === row.id))]); setNextCursor(list.next_cursor) }
    } catch (error) { if (!controller.signal.aborted) setHistoryError(chatErrorMessage(error)) }
    finally { if (!controller.signal.aborted) setHistoryLoading(false) }
  }

  async function olderTurns() {
    const controller = new AbortController(), epoch = generation.current
    olderRequest.current?.abort(); olderRequest.current = controller; setOlderLoading(true)
    try {
      const detail = await getConversation(conversation.id, { signal: controller.signal, before: olderBefore })
      if (!controller.signal.aborted && epoch === generation.current) {
        pinned.current = false; setTurns(previous => mergeTurns(previous, restoreTurns(detail.turns))); setOlderBefore(detail.next_before)
      }
    } catch (error) { if (!controller.signal.aborted && epoch === generation.current) { setTurns([]); setLoadError(chatErrorMessage(error)) } }
    finally { if (!controller.signal.aborted && epoch === generation.current) setOlderLoading(false) }
  }

  async function submit(event, retryTurn = null, selectedQuestion = null) {
    event.preventDefault()
    const text = retryTurn?.question || (selectedQuestion ?? question).trim()
    if (sending.current || busy || loading || loadError || !visible || !text || turns.some(turn => turn.pending) || (!retryTurn && turns.some(turn => turn.uncertain))) return
    sending.current = true
    const messageId = retryTurn?.clientMessageId || crypto.randomUUID()
    const requestProfile = retryTurn?.modelProfile || modelProfile
    const modelOptions = requestProfile === 'base_rag' ? { model_profile: requestProfile } : {}
    olderRequest.current?.abort(); setOlderLoading(false)
    const controller = new AbortController(), epoch = ++generation.current
    active.current?.abort(); active.current = controller
    const valid = () => !controller.signal.aborted && generation.current === epoch
    pinned.current = true; setQuestion(''); setBusy(true)
    setTurns(previous => retryTurn ? previous.map(turn => turn.id === retryTurn.id ?
      { ...turn, pending: true, uncertain: false, error: null } : turn) :
      [...previous, { id: messageId, clientMessageId: messageId, position: Math.max(0, ...previous.map(turn => turn.position || 0))+1,
        question: text, modelProfile: requestProfile, createdAt: new Date().toISOString(), pending: true, restored: false }])
    if (input.current) input.current.style.height = '24px'
    try {
      const requestMode = retryTurn?.mode || (selectedQuestion ? 'qa' : sourceMode)
      if (requestMode === 'general') {
        const data = await sendChat({ ...scope, ...modelOptions, question: text, mode: 'general' }, { signal: controller.signal })
        if (valid()) setTurns(previous => previous.map(turn => turn.clientMessageId === messageId ?
          { ...turn, mode: 'general', pending: false, result: data } : turn))
      } else {
        let id = currentConversation.current
        if (!id) {
          const created = await createConversation(selector, { signal: controller.signal })
          if (!valid()) return
          id = created.id; currentConversation.current = id; setConversation(created)
        }
        const data = await sendChat({ ...scope, ...modelOptions, document_ids: [documentId], conversation_id: id,
          client_message_id: messageId, question: text, mode: 'qa' }, { signal: controller.signal })
        if (valid()) setTurns(previous => previous.map(turn => turn.clientMessageId === messageId ?
          { ...turn, mode: 'qa', id: data.turn_id || turn.id, pending: data.status === 'PENDING', result: data.status === 'PENDING' ? null : data } : turn))
      }
    } catch (error) {
      const uncertain = !error.status || (error.status >= 500 && !error.data?.code)
      if (valid()) setTurns(previous => previous.map(turn => turn.clientMessageId === messageId ?
        { ...turn, pending: false, uncertain, error: uncertain ? 'Kết nối bị gián đoạn. Kiểm tra lại để nhận kết quả của lượt hỏi này.' : chatErrorMessage(error) } : turn))
    } finally { if (valid()) { sending.current = false; setBusy(false) } }
  }

  async function confirmDeleteConversation() {
    if (!deleteTarget || deleteLock.current) return
    deleteLock.current = true
    setDeletePending(true)
    const target = deleteTarget
    try {
      await deleteConversation(target.id)
      setSessions(previous => previous.filter(item => item.id !== target.id))
      if (currentConversation.current === target.id) {
        active.current?.abort()
        olderRequest.current?.abort()
        generation.current += 1
        currentConversation.current = null
        sending.current = false
        setConversation(null)
        setTurns([])
        setOlderBefore(null)
        setLoadError('')
        setBusy(false)
      }
      setDeleteTarget(null)
      pushTopToast({ variant: 'success', message: 'Đã xóa phiên chat thành công.' })
    } catch (error) {
      setDeleteTarget(null)
      pushTopToast({ variant: 'error', message: chatErrorMessage(error) || 'Không thể xóa phiên chat. Vui lòng thử lại.' })
    } finally {
      deleteLock.current = false
      setDeletePending(false)
    }
  }

  function resizeInput() {
    if (input.current) { input.current.style.height = 'auto'; input.current.style.height = `${Math.min(120, Math.max(24, input.current.scrollHeight - 8))}px` }
  }

  const historyPopover = (historyOpen || historyClosing) && <section id={historyId} role="dialog" aria-modal="false" aria-label="Lịch sử chat"
    className={`ai-chat-history ${historyOpen ? 'is-open' : 'is-closing'}`} aria-hidden={!historyOpen} inert={!historyOpen}
    onAnimationEnd={event => { if (event.target === event.currentTarget && !historyOpen) setHistoryClosing(false) }}>
      <header><strong>Các phiên của học liệu</strong><button className="icon-button" type="button" aria-label="Đóng lịch sử" onClick={() => closeHistory(true)}><X size={16} /></button></header>
      <div className="ai-chat-history-body">
      {historyLoading && <p role="status">Đang tải lịch sử…</p>}
      {historyError && <p role="alert">{historyError}</p>}
      {!historyLoading && !sessions.length && !historyError && <p>Chưa có phiên chat nào.</p>}
      <div className="ai-chat-session-list">{sessions.map(item => <div key={item.id} className={`ai-chat-session-row${conversation?.id === item.id ? ' is-current' : ''}`}>
        <button className="ai-chat-session-select" type="button" title={item.title} aria-label={`Mở phiên ${item.title}`} aria-current={conversation?.id === item.id ? 'true' : undefined} onClick={() => selectConversation(item.id)}>
          <span>{item.title}</span>{item.updated_at && <small>{new Date(item.updated_at).toLocaleString('vi-VN')}</small>}
        </button>
        <button
          className="ai-chat-session-delete"
          type="button"
          title="Xóa phiên chat"
          aria-label={`Xóa phiên ${item.title}`}
          disabled={deletePending}
          onClick={() => setDeleteTarget(item)}
        >
          <Trash2 size={15} aria-hidden="true" />
        </button>
      </div>)}</div>
      {nextCursor && <button className="ai-chat-retry" type="button" disabled={historyLoading} onClick={moreHistory}>Xem thêm phiên</button>}
      </div>
    </section>

  const deleteConfirmDialog = deleteTarget && createPortal(
    <div
      className="ai-delete-backdrop"
      ref={deleteBackdropRef}
      onClick={event => { if (event.target === event.currentTarget && !deletePending) setDeleteTarget(null) }}
    >
      <section
        className="ai-delete-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="ai-delete-dialog-title"
        ref={deleteDialogRef}
      >
        <div className="ai-delete-dialog-head">
          <span className="ai-delete-dialog-icon" aria-hidden="true"><AlertTriangle size={22} /></span>
          <div>
            <h2 id="ai-delete-dialog-title">Xác nhận xóa phiên chat</h2>
            <p className="ai-delete-dialog-warning">
              Hành động này không thể hoàn tác. Toàn bộ lịch sử câu hỏi và câu trả lời trong phiên <strong>“{deleteTarget.title}”</strong> sẽ bị xóa vĩnh viễn.
            </p>
          </div>
        </div>
        <div className="ai-delete-dialog-actions">
          <button
            type="button"
            className="outline-button"
            disabled={deletePending}
            onClick={() => setDeleteTarget(null)}
          >
            Hủy
          </button>
          <button
            type="button"
            className="ai-delete-confirm-button"
            disabled={deletePending}
            onClick={confirmDeleteConversation}
          >
            {deletePending ? <LoaderCircle size={16} className="spin" aria-hidden="true" /> : <Trash2 size={15} aria-hidden="true" />}
            {deletePending ? 'Đang xóa…' : 'Có, xóa phiên'}
          </button>
        </div>
      </section>
    </div>,
    document.body,
  )

  const toolbar = <div className="ai-chat-toolbar" role="group" aria-label="Thao tác hội thoại">
    <button className="ai-chat-tool" type="button" aria-label="Chat mới" title="Chat mới" onClick={newChat}><MessageSquarePlus size={18} /></button>
    <div className="ai-chat-history-anchor" ref={historyAnchor}>
      <button className="ai-chat-tool" type="button" aria-label="Lịch sử" title="Lịch sử" ref={historyTrigger} aria-haspopup="dialog" aria-controls={historyId} aria-expanded={historyOpen}
        onClick={() => { if (historyOpen) closeHistory(); else { setHistoryClosing(false); setHistoryOpen(true) } }}><History size={18} /></button>
      {historyPopover}
    </div>
  </div>

  const selectors = <AssistantSelectors sourceMode={sourceMode} modelProfile={modelProfile} allowSummary onModelChange={event => {
    selectorFocus.current = 'Mô hình AI'; setModelProfile(event.target.value)
  }} disabled={blocked} onSourceChange={event => {
    selectorFocus.current = 'Chế độ'; setSourceMode(event.target.value)
  }} />

  return <div className="ai-chat-content" ref={chatContent}>
    {toolbarTarget ? createPortal(toolbar, toolbarTarget) : toolbar}
    {sourceMode === 'summary' ? visible && <DocumentSummary key={selectorKey} scope={scope} documentId={documentId} modelProfile={modelProfile} selectors={selectors} onOpenCitation={onOpenCitation} /> : <>
    {loading && <p className="ai-chat-empty" role="status">Đang tải hội thoại…</p>}
    {loadError && <div><p className="error-banner" role="alert">{loadError}</p><button className="ai-chat-retry" type="button" onClick={() => {
      active.current?.abort(); initialized.current = false; setLoadError(''); setLoading(true); setReload(value => value+1)
    }}>Tải lại hội thoại</button></div>}
    <div className="ai-chat-result" ref={thread} aria-label="Hội thoại với ayo" onScroll={() => {
      const box = thread.current; pinned.current = box.scrollHeight-box.scrollTop-box.clientHeight < 60
    }}>
      {olderBefore && !loading && <button className="ai-chat-retry" type="button" disabled={olderLoading} onClick={olderTurns}>{olderLoading ? 'Đang tải…' : 'Xem các lượt trước'}</button>}
      <div ref={content} className="ai-chat-thread">{turns.map(turn => <section className="ai-chat-turn" key={turn.id}>
        <ChatUserMessage question={turn.question} createdAt={turn.createdAt} />
        {turn.pending && <div className="ai-thinking" role="status"><span className="ai-thinking-dots" aria-hidden="true"><i /><i /><i /></span>Đang suy nghĩ…</div>}
        {turn.error && <div><p className="error-banner" role="alert">{turn.error}</p><button className="ai-chat-retry" type="button" disabled={busy} onClick={event => {
          if (turn.uncertain) submit(event, turn)
          else { setQuestion(turn.question); input.current?.focus() }
        }}>{turn.uncertain ? 'Kiểm tra lại lượt hỏi' : 'Soạn lại câu hỏi'}</button></div>}
        {turn.result && <ChatAnswer result={turn.result} onOpenCitation={onOpenCitation} active={visible} animate={!turn.restored} />}
        {turn.id === latest?.id && suggestions.length > 0 && <div className="ai-chat-followups" role="group" aria-label="Câu hỏi tiếp theo">
          {suggestions.map(value => <button key={value} type="button" disabled={blocked} onClick={event => submit(event, null, value)}>
            <ArrowUpRight size={15} aria-hidden="true" /><span>{value}</span>
          </button>)}
        </div>}
      </section>)}</div>
      {!loading && !loadError && !turns.length && <p className="ai-chat-empty">Bắt đầu cuộc trò chuyện về học liệu này.</p>}
    </div>
    {selectors}
    <form className="ai-chat-compose" onSubmit={submit}>
      <textarea ref={input} aria-label="Câu hỏi cho ayo" rows={1} maxLength={8000} placeholder={sourceMode === 'general' ? 'Hỏi ngoài phạm vi học liệu…' : 'Hỏi ayo…'} disabled={blocked} value={question}
        onChange={event => { setQuestion(event.target.value); resizeInput() }} onKeyDown={event => {
          if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); submit(event) }
        }} />
      <button className="ai-chat-send" type="submit" aria-label="Gửi câu hỏi" title="Gửi câu hỏi" disabled={blocked || !question.trim()}><ArrowUp size={19} /></button>
    </form>
    </>}
    <p className="ai-chat-disclaimer">Ayo có thể sai - Hãy đối chiếu với học liệu</p>
    {deleteConfirmDialog}
    <TopToastViewport />
  </div>
}
