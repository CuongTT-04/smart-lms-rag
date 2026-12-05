import { useRef, useState } from 'react'
import { Pencil } from 'lucide-react'
import { useAdminToast } from '../hooks/admin-toast'
import { adminError, adminRequest, writeAdmin } from '../services/admin.service'
import { Feedback, Field, Modal, ValidatedForm } from './AdminControls'

export default function AiLimitsCard({ limits, resource, capabilities = {} }) {
  const [confirmed, setConfirmed] = useState(null)
  const [editing, setEditing] = useState(false)
  const policy = confirmed && (!resource.data || confirmed.revision >= resource.data.revision) ? confirmed : resource.data
  if (editing && !capabilities.edit_ai_limits) setEditing(false)
  return <section className="adm-panel"><div className="adm-panel-heading"><h2>Giới hạn đang áp dụng</h2>{capabilities.edit_ai_limits && <button type="button" className="adm-panel-edit" aria-label="Chỉnh sửa hạn mức AI" title="Chỉnh sửa hạn mức AI" disabled={!Number.isInteger(policy?.revision)} onClick={() => setEditing(true)}><Pencil size={16} aria-hidden="true" /></button>}</div>
    <Feedback resource={resource}><dl className="adm-details"><div><dt>Lượt / giờ / học viên</dt><dd>{policy?.hourly_student ?? 'Chưa có dữ liệu'}</dd></div><div><dt>Lượt / giờ / giáo viên</dt><dd>{policy?.hourly_teacher ?? 'Chưa có dữ liệu'}</dd></div></dl></Feedback>
    {resource.refreshError && <p className="adm-info">Chưa tải được hạn mức mới nhất. <button type="button" className="adm-text-button" onClick={resource.refresh}>Thử lại hạn mức</button></p>}
    <dl className="adm-details">{Object.entries(limits).filter(([key]) => !['hourly_student', 'hourly_teacher'].includes(key)).map(([key, value]) => <div key={key}><dt>{({ concurrent: 'Sinh đồng thời', waiting: 'Tác vụ chờ tối đa', queue_seconds: 'Thời gian chờ (giây)' })[key] || key}</dt><dd>{value}</dd></div>)}</dl>
    <p className="adm-info">Mỗi bước sinh được tiếp nhận tính một lượt. Đọc lại kết quả không tạo thêm lượt sinh.</p>
    {editing && capabilities.edit_ai_limits && <LimitsEditor policy={policy} onClose={() => setEditing(false)} onReloaded={setConfirmed} onSaved={value => { setConfirmed(value); setEditing(false) }} />}
  </section>
}

function LimitsEditor({ policy, onClose, onSaved, onReloaded }) {
  const notify = useAdminToast()
  const [baseline, setBaseline] = useState(policy)
  const [values, setValues] = useState({ hourly_student: String(policy.hourly_student), hourly_teacher: String(policy.hourly_teacher) })
  const [state, setState] = useState({ busy: false, conflict: false, reloaded: false })
  const [fieldErrors, setFieldErrors] = useState({})
  const lock = useRef(false)
  async function save() {
    if (lock.current || state.conflict) return
    lock.current = true
    setFieldErrors({})
    setState(old => ({ ...old, busy: true }))
    try {
      const result = await writeAdmin('ai-limits/', { hourly_student: Number(values.hourly_student), hourly_teacher: Number(values.hourly_teacher), expected_revision: baseline.revision }, 'PATCH')
      onSaved(result)
      notify('Đã cập nhật hạn mức AI.')
    } catch (error) {
      if (error.status === 400) setFieldErrors(Object.fromEntries(['hourly_student', 'hourly_teacher'].map(key => {
        const value = error.data?.[key]
        return [key, Array.isArray(value) ? value.filter(item => typeof item === 'string').join(' ') : typeof value === 'string' ? value : '']
      })))
      notify(adminError(error), 'error')
      setState(old => ({ ...old, busy: false, conflict: error.status === 409 }))
    } finally { lock.current = false }
  }
  async function reload() {
    if (lock.current) return
    lock.current = true
    setState(old => ({ ...old, busy: true }))
    try {
      const result = await adminRequest('ai-limits/')
      setBaseline(result)
      onReloaded(result)
      setState({ busy: false, conflict: false, reloaded: true })
    } catch (error) {
      notify(adminError(error), 'error')
      setState(old => ({ ...old, busy: false }))
    } finally { lock.current = false }
  }
  return <Modal title="Chỉnh sửa hạn mức AI" busy={state.busy} onClose={onClose}><ValidatedForm className="adm-form" onSubmit={save}>
    <p>Hạn mức theo giờ cho mỗi người dùng. Nhập số nguyên từ 1 đến 10000.</p>
    <div className="adm-form-grid">{[['hourly_student', 'Lượt / giờ / học viên'], ['hourly_teacher', 'Lượt / giờ / giáo viên']].map(([key, label]) => <Field key={key} label={label} error={fieldErrors[key]} type="number" required min={1} max={10000} step={1} value={values[key]} disabled={state.busy} onChange={event => { setValues(old => ({ ...old, [key]: event.target.value })); setFieldErrors(old => ({ ...old, [key]: '' })) }} />)}</div>
    {state.conflict && <p className="adm-info">Hạn mức đã thay đổi. Tải lại để đối chiếu trước khi lưu tiếp. Bản nhập của bạn được giữ lại.</p>}
    {state.reloaded && <p className="adm-info">Hiện tại: {baseline.hourly_student} lượt / giờ / học viên · {baseline.hourly_teacher} lượt / giờ / giáo viên. Kiểm tra bản nhập trước khi lưu.</p>}
    <div className="adm-action-strip">{state.conflict && <button type="button" className="secondary-button" disabled={state.busy} onClick={reload}>Tải lại hạn mức</button>}<button className="solid-button" disabled={state.busy || state.conflict}>{state.busy ? 'Đang xử lý…' : 'Lưu hạn mức'}</button><button type="button" className="secondary-button" disabled={state.busy} onClick={onClose}>Hủy</button></div>
  </ValidatedForm></Modal>
}
