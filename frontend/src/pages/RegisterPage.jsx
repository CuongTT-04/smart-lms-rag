import { useEffect, useRef, useState } from 'react'
import { AlertCircle, ArrowRight, BookOpen, CheckCircle2, GraduationCap, LoaderCircle, Mail, UserRound } from 'lucide-react'
import AuthLayout from '../components/AuthLayout'
import AuthField from '../components/AuthField'
import InstitutionCombobox from '../components/InstitutionCombobox'
import { passwordError, PASSWORD_REQUIREMENTS } from '../utils/password'
import { registerAccount, accountFieldErrors, accountErrorMessage } from '../services/auth.service'
import { safePublicNext } from '../services/publicCourse.service'

export default function RegisterPage() {
  const [values, setValues] = useState(() => {
    const role = new URLSearchParams(window.location.search).get('role')
    return { full_name: '', username: '', email: '', password: '', password_confirm: '', role: ['STUDENT', 'TEACHER'].includes(role) ? role : '' }
  })
  const nextPath = safePublicNext(new URLSearchParams(window.location.search).get('next'))
  const loginHref = nextPath ? `/login?next=${encodeURIComponent(nextPath)}` : '/login'
  const [fields, setFields] = useState({})
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [created, setCreated] = useState(null)
  const [institution, setInstitution] = useState(null)
  const [otherSchool, setOtherSchool] = useState('')
  const submitting = useRef(false)
  const form = useRef(null)
  const focusTarget = useRef(null)

  useEffect(() => {
    if (!pending && focusTarget.current) {
      form.current?.querySelector(`[name="${focusTarget.current}"]`)?.focus()
      focusTarget.current = null
    }
  }, [fields, pending])

  function change(name, value) {
    if (name === 'role') { setInstitution(null); setOtherSchool('') }
    setValues((previous) => ({ ...previous, [name]: value }))
    setFields((previous) => ({ ...previous, [name]: '' }))
    setError('')
  }

  function showFields(errors) {
    setFields(errors)
    const first = Object.keys(errors)[0]
    focusTarget.current = first
    form.current?.querySelector(`[name="${first}"]`)?.focus()
  }

  async function submit(event) {
    event.preventDefault()
    if (submitting.current) return
    const errors = {}
    if (!values.role) errors.role = 'Vui lòng chọn Học viên hoặc Giáo viên.'
    if (values.role === 'TEACHER' && !institution) errors.institution_id = 'Vui lòng chọn trường đang công tác.'
    if (values.role === 'TEACHER' && institution?.other && !otherSchool.trim()) errors.institution_other_name = 'Vui lòng nhập tên trường đang công tác.'
    if (!values.full_name.trim()) errors.full_name = 'Vui lòng nhập họ và tên.'
    if (!values.username.trim()) errors.username = 'Vui lòng nhập tên đăng nhập.'
    if (!values.email.trim()) errors.email = 'Vui lòng nhập email.'
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(values.email.trim())) errors.email = 'Vui lòng nhập email hợp lệ.'
    if (!values.password) errors.password = 'Vui lòng nhập mật khẩu.'
    else if (passwordError(values.password)) errors.password = passwordError(values.password)
    if (!values.password_confirm) errors.password_confirm = 'Vui lòng nhập xác nhận mật khẩu.'
    else if (values.password_confirm !== values.password) errors.password_confirm = 'Mật khẩu xác nhận không khớp.'
    setError('')
    showFields(errors)
    if (Object.keys(errors).length) return
    submitting.current = true
    setPending(true)
    try {
      const affiliation = values.role !== 'TEACHER' ? {} : institution.other
        ? { institution_other_name: otherSchool.trim() } : { institution_id: institution.id }
      setCreated(await registerAccount({ ...values, ...affiliation }))
      setValues((previous) => ({ ...previous, password: '', password_confirm: '' }))
    } catch (failure) {
      const errors = accountFieldErrors(failure)
      showFields(errors)
      setError(accountErrorMessage(failure))
    } finally { submitting.current = false; setPending(false) }
  }

  return <AuthLayout wide title={created ? 'Chào mừng đến OHAYO!' : 'Tạo tài khoản OHAYO'} intro={created ? undefined : 'Một khởi đầu mới cho hành trình tri thức của bạn.'}>
    {created ? <div className="auth-result" role="status">
      <CheckCircle2 size={40} aria-hidden="true" />
      <h2>Đăng ký thành công</h2>
      {created.verification_email_sent
        ? <p>Đã gửi thư xác minh đến <strong>{created.email}</strong>. Hãy mở liên kết trong thư để xác minh email.</p>
        : <p>Chưa gửi được thư xác minh. {created.role === 'TEACHER' ? 'Bạn có thể gửi lại sau khi đăng nhập.' : 'Bạn vẫn có thể đăng nhập để học.'}</p>}
      {created.role === 'TEACHER' && <p>Đăng nhập để theo dõi trạng thái xét duyệt giảng dạy.</p>}
      <a className="primary-button" href={loginHref}>Đăng nhập ngay<ArrowRight size={19} aria-hidden="true" /></a>
    </div> : <>
      <form ref={form} className="login-form register-form" onSubmit={submit} noValidate aria-busy={pending}>
        <fieldset className="role-selector" disabled={pending} aria-describedby={fields.role ? 'role-error' : undefined}>
          <legend>Bạn là</legend>
          <div className="role-options">
            {[['STUDENT', 'Học viên', BookOpen], ['TEACHER', 'Giáo viên', GraduationCap]].map(([role, label, Icon]) => <label className={`role-option ${values.role === role ? 'selected' : ''}`} key={role}>
              <input type="radio" name="role" value={role} checked={values.role === role} onChange={() => change('role', role)} required aria-invalid={Boolean(fields.role)} />
              <Icon size={21} aria-hidden="true" /><span>{label}</span>
            </label>)}
          </div>
          {fields.role && <p className="field-error" id="role-error">{fields.role}</p>}
        </fieldset>
        <div className="auth-field-grid">
          <AuthField name="full_name" label="Họ và tên" icon={UserRound} autoComplete="name" maxLength={255} placeholder="Nguyễn Minh Anh" value={values.full_name} onChange={(e) => change('full_name', e.target.value)} error={fields.full_name} pending={pending} />
          <AuthField name="username" label="Tên đăng nhập" icon={UserRound} autoComplete="username" autoCapitalize="none" spellCheck={false} maxLength={150} placeholder="minhanh" value={values.username} onChange={(e) => change('username', e.target.value)} error={fields.username} pending={pending} />
        </div>
        <AuthField name="email" label="Email" icon={Mail} type="email" autoComplete="email" maxLength={254} placeholder="ban@example.com" value={values.email} onChange={(e) => change('email', e.target.value)} error={fields.email} pending={pending} />
        {values.role === 'TEACHER' && <>
          <InstitutionCombobox value={institution} disabled={pending} error={fields.institution_id}
            onChange={selected => { setInstitution(selected); setOtherSchool(''); setFields(previous => ({ ...previous, institution_id: '', institution_other_name: '' })) }} />
          {institution?.other && <AuthField name="institution_other_name" label="Tên trường đang công tác" maxLength={255}
            value={otherSchool} onChange={event => { setOtherSchool(event.target.value); setFields(previous => ({ ...previous, institution_other_name: '' })) }}
            error={fields.institution_other_name} pending={pending} autoComplete="organization" />}
        </>}
        <div className="auth-field-grid">
          <AuthField name="password" label="Mật khẩu" password hint={PASSWORD_REQUIREMENTS} autoComplete="new-password" maxLength={128} placeholder="Mật khẩu" value={values.password} onChange={(e) => change('password', e.target.value)} error={fields.password} pending={pending} />
          <AuthField name="password_confirm" label="Xác nhận mật khẩu" password autoComplete="new-password" maxLength={128} placeholder="Nhập lại mật khẩu" value={values.password_confirm} onChange={(e) => change('password_confirm', e.target.value)} error={fields.password_confirm} pending={pending} />
        </div>
        {error && <div className="error-banner" role="alert"><AlertCircle size={18} aria-hidden="true" /><span>{error}</span></div>}
        <button className="primary-button" disabled={pending} type="submit">{pending ? 'Đang tạo tài khoản' : 'Đăng ký'}{pending ? <LoaderCircle className="spin" size={19} aria-hidden="true" /> : <ArrowRight size={19} aria-hidden="true" />}</button>
      </form>
      <div className="login-help"><span>Đã có tài khoản?</span><a href="/login">Đăng nhập</a></div>
    </>}
  </AuthLayout>
}
