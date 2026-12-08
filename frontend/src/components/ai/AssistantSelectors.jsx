import { useEffect, useRef, useState } from 'react'
import CustomSelect from '../CustomSelect'
import { getAIModels } from '../../services/ai-models.service'

export default function AssistantSelectors({ sourceMode, onSourceChange, modelProfile, onModelChange, disabled, allowSummary = false }) {
  const rowRef = useRef(null)
  const [models, setModels] = useState([])
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    let pending = false
    async function refresh() {
      if (pending || document.hidden) return
      pending = true
      try {
        const response = await getAIModels({ signal: controller.signal })
        if (!controller.signal.aborted) {
          setModels(response.models)
          setLoaded(true)
        }
      } catch {
        if (!controller.signal.aborted) {
          setModels(current => current.map(model => ({ ...model, available: false })))
          setLoaded(true)
        }
      } finally {
        pending = false
      }
    }
    void refresh()
    const timer = setInterval(refresh, 10000)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      controller.abort()
      clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [])

  return <div ref={rowRef} className="ai-chat-selectors">
    <div className="ai-source-select">
      <CustomSelect aria-label="Chế độ" value={sourceMode} disabled={disabled} onChange={onSourceChange}
        placement="top" align="left" fitContent boundaryRef={rowRef}>
        <option value="qa" description="Trả lời theo tài liệu, kèm nguồn.">Theo học liệu</option>
        <option value="general" description="Giải thích bằng kiến thức nền.">Kiến thức tổng quát</option>
        {allowSummary && <option value="summary" description="Tổng hợp nội dung theo trang PDF.">Tóm tắt học liệu</option>}
      </CustomSelect>
    </div>
    <div className="ai-source-select">
      <CustomSelect aria-label="Mô hình AI" value={modelProfile} disabled={disabled || !models.length} onChange={onModelChange}
        placement="top" align="right" fitContent boundaryRef={rowRef}>
        {!models.length && <option value={modelProfile}>{loaded ? 'Không tải được mô hình' : 'Đang tải mô hình…'}</option>}
        {models.map(model => <option key={model.profile} value={model.profile} disabled={!model.available}
          description={<span className={`ai-model-status${model.available ? ' is-available' : ''}`}>{model.available ? 'Đang hoạt động' : 'Không khả dụng'}</span>}>
          {model.name}
        </option>)}
      </CustomSelect>
    </div>
  </div>
}
