import { useEffect, useRef, useState } from 'react'
import { Gauge, RefreshCw, X } from 'lucide-react'
import { apiRequest } from '../../services/api'

export default function AIUsageButton() {
  const [open, setOpen] = useState(false)
  const [usage, setUsage] = useState(null)
  const [error, setError] = useState(false)
  const [loading, setLoading] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const [now, setNow] = useState(() => Date.now())
  const [clockOffset, setClockOffset] = useState(0)
  const root = useRef(null)
  const trigger = useRef(null)
  useEffect(() => {
    if (!open) return
    let active = true
    let controller
    async function load() {
      controller?.abort()
      controller = new AbortController()
      setLoading(true)
      try {
        const data = await apiRequest('/ai/usage/', {signal: controller.signal})
        if (active) {
          setClockOffset(data.as_of ? new Date(data.as_of).getTime() - Date.now() : 0)
          setNow(Date.now()); setUsage(data); setError(false)
        }
      } catch (err) {
        if (active && err.name !== 'AbortError') setError(true)
      } finally { if (active) setLoading(false) }
    }
    void load()
    const timer = setInterval(load, 15000)
    const clock = setInterval(() => setNow(Date.now()), 1000)
    function outside(event) { if (!root.current?.contains(event.target)) setOpen(false) }
    function escape(event) {
      if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); setOpen(false); trigger.current?.focus() }
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape, true)
    return () => {
      active = false; controller?.abort(); clearInterval(timer); clearInterval(clock)
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape, true)
    }
  }, [open, refresh])
  const resetsAt = usage?.resets_at ?? usage?.next_release_at
  const minutesUntilRefresh = resetsAt ? Math.max(0, Math.ceil((new Date(resetsAt).getTime() - now - clockOffset) / 60000)) : null
  return <div className="ai-usage" ref={root}>
    <button ref={trigger} type="button" className="icon-button ai-usage-trigger" aria-label="Xem hạn mức AI" title="Hạn mức sử dụng AI" aria-expanded={open} aria-controls={open ? 'ai-usage-panel' : undefined} onClick={() => setOpen(value => !value)}><Gauge size={18} /></button>
    {open && <section id="ai-usage-panel" className="ai-usage-panel" aria-label="Hạn mức sử dụng AI">
      <div className="ai-usage-heading"><strong>Hạn mức AI</strong><button type="button" className="icon-button" aria-label="Đóng hạn mức AI" onClick={() => {setOpen(false); trigger.current?.focus()}}><X size={16} /></button></div>
      {error ? <p role="alert">Chưa lấy được hạn mức. Vui lòng thử lại.</p> : !usage ? <p role="status">Đang lấy hạn mức…</p> : <>
        <p className="ai-usage-caption">Chu kỳ 60 phút từ lượt dùng đầu tiên</p>
        <div className="ai-usage-count"><strong>{usage.remaining == null ? 'Không giới hạn' : usage.remaining.toLocaleString('vi-VN')}</strong><span>{usage.remaining == null ? 'theo vai trò hiện tại' : 'bước AI còn lại (ước tính)'}</span></div>
        {usage.limit != null && <progress max={usage.limit} value={Math.min(usage.used, usage.limit)} aria-label="Hạn mức AI đã dùng" />}
        <p>Đã dùng <b>{usage.used.toLocaleString('vi-VN')}</b>{usage.limit != null ? ' / ' + usage.limit.toLocaleString('vi-VN') : ''} bước AI.</p>
        {usage.limit != null && minutesUntilRefresh != null && <p>{minutesUntilRefresh > 0 ? <>Làm mới sau <b>{Math.floor(minutesUntilRefresh / 60)} giờ {minutesUntilRefresh % 60} phút</b>.</> : 'Đang cập nhật hạn mức…'}</p>}
        {usage.limit != null && !resetsAt && <p className="ai-usage-note">Chưa bắt đầu chu kỳ. Đồng hồ tính từ lượt dùng AI đầu tiên.</p>}
        <p className="ai-usage-note">Làm mới toàn bộ sau mỗi chu kỳ hoặc khi backend khởi động lại. Hạn mức tính theo tài khoản, dùng chung cho tất cả phiên chat, các model và kiểu trợ lý. Một yêu cầu có thể dùng nhiều bước, nhất là tóm tắt.</p>
      </>}
      <button type="button" className="ai-usage-refresh" disabled={loading} onClick={() => setRefresh(value => value + 1)}><RefreshCw size={14} />{loading ? 'Đang cập nhật…' : 'Cập nhật'}</button>
    </section>}
  </div>
}
