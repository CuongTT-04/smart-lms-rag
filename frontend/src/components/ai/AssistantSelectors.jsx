import { useRef } from 'react'
import CustomSelect from '../CustomSelect'

export default function AssistantSelectors({ sourceMode, onSourceChange, modelProfile, onModelChange, disabled, allowSummary = false }) {
  const rowRef = useRef(null)
  return <div ref={rowRef} className="ai-chat-selectors">
    <div className="ai-source-select">
      <CustomSelect aria-label="Mô hình AI" value={modelProfile} disabled={disabled} onChange={onModelChange}
        placement="top" align="left" fitContent boundaryRef={rowRef}>
        <option value="tuned_rag" description="Đã tinh chỉnh.">Noob 1.0</option>
        <option value="base_rag" description="Qwen nguyên bản.">Base RAG</option>
      </CustomSelect>
    </div>
    <div className="ai-source-select">
      <CustomSelect aria-label="Chế độ" value={sourceMode} disabled={disabled} onChange={onSourceChange}
        placement="top" align="right" fitContent boundaryRef={rowRef}>
        <option value="qa" description="Trả lời theo tài liệu, kèm nguồn.">Theo học liệu</option>
        <option value="general" description="Giải thích bằng kiến thức nền.">Kiến thức tổng quát</option>
        {allowSummary && <option value="summary" description="Tổng hợp nội dung theo trang PDF.">Tóm tắt học liệu</option>}
      </CustomSelect>
    </div>
  </div>
}
