import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { userApi } from '../api/endpoints'
import { Alert, Button, Card, Field } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { PASSWORD_RULE, validateName, validatePassword } from '../utils/validation'

const EXPERIENCE = [
  ['student', 'Student'],
  ['fresh_graduate', 'Fresh graduate'],
  ['junior', 'Junior (0–2 yrs)'],
  ['mid', 'Mid-level (2–5 yrs)'],
  ['senior', 'Senior (5+ yrs)'],
]

function ProfileForm() {
  const { user, setUser } = useAuth()
  const [form, setForm] = useState({
    full_name: user.full_name,
    phone: user.phone ?? '',
    field_of_interest: user.field_of_interest ?? '',
    experience_level: user.experience_level ?? '',
    preferred_language: user.preferred_language,
  })
  const [errors, setErrors] = useState({})
  const [status, setStatus] = useState({})
  const [saving, setSaving] = useState(false)

  const onChange = (e) => setForm((f) => ({ ...f, [e.target.name]: e.target.value }))

  const onSubmit = async (e) => {
    e.preventDefault()
    const errs = {
      full_name: validateName(form.full_name),
      phone: /^[0-9+\-\s()]{0,20}$/.test(form.phone) ? null : 'Use digits, spaces, +, - or ().',
    }
    setErrors(errs)
    if (Object.values(errs).some(Boolean)) return

    setSaving(true)
    setStatus({})
    try {
      const payload = {
        full_name: form.full_name.trim(),
        phone: form.phone.trim() || null,
        field_of_interest: form.field_of_interest.trim() || null,
        preferred_language: form.preferred_language,
        ...(form.experience_level ? { experience_level: form.experience_level } : {}),
      }
      setUser(await userApi.update(payload))
      setStatus({ success: 'Profile saved.' })
    } catch (err) {
      setStatus({ error: errorMessage(err) })
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card>
      <h2 className="text-lg font-semibold text-slate-900">Profile</h2>
      <form onSubmit={onSubmit} className="mt-4 space-y-4" noValidate>
        <Alert>{status.error}</Alert>
        <Alert type="success">{status.success}</Alert>
        <Field id="email" label="Email" value={user.email} readOnly disabled hint="Email cannot be changed." />
        <Field
          id="full_name"
          name="full_name"
          label="Full name"
          value={form.full_name}
          onChange={onChange}
          error={errors.full_name}
        />
        <Field
          id="phone"
          name="phone"
          label="Phone (optional)"
          value={form.phone}
          onChange={onChange}
          error={errors.phone}
        />
        <Field
          id="field_of_interest"
          name="field_of_interest"
          label="Field of interest"
          placeholder="e.g. Software Engineering, Data Science"
          value={form.field_of_interest}
          onChange={onChange}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            id="experience_level"
            name="experience_level"
            label="Experience level"
            value={form.experience_level}
            onChange={onChange}
          >
            <option value="" disabled>
              Select…
            </option>
            {EXPERIENCE.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </Field>
          <Field
            id="preferred_language"
            name="preferred_language"
            label="Interview language"
            value={form.preferred_language}
            onChange={onChange}
          >
            <option value="en">English</option>
            <option value="ur">اردو (Urdu)</option>
          </Field>
        </div>
        <Button type="submit" loading={saving}>
          Save changes
        </Button>
      </form>
    </Card>
  )
}

function PasswordForm() {
  const { clearSession } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ current_password: '', new_password: '', confirm: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [saving, setSaving] = useState(false)

  const onChange = (e) => setForm((f) => ({ ...f, [e.target.name]: e.target.value }))

  const onSubmit = async (e) => {
    e.preventDefault()
    const errs = {
      current_password: form.current_password ? null : 'Enter your current password.',
      new_password: validatePassword(form.new_password),
      confirm: form.new_password === form.confirm ? null : 'Passwords do not match.',
    }
    setErrors(errs)
    if (Object.values(errs).some(Boolean)) return

    setSaving(true)
    setServerError('')
    try {
      await userApi.changePassword({
        current_password: form.current_password,
        new_password: form.new_password,
      })
      // All sessions are revoked server-side; ask the user to log in again.
      clearSession()
      navigate('/login', { replace: true })
    } catch (err) {
      setServerError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card>
      <h2 className="text-lg font-semibold text-slate-900">Change password</h2>
      <p className="mt-1 text-sm text-slate-500">You'll be signed out of all devices.</p>
      <form onSubmit={onSubmit} className="mt-4 space-y-4" noValidate>
        <Alert>{serverError}</Alert>
        <Field
          id="current_password"
          name="current_password"
          type="password"
          label="Current password"
          autoComplete="current-password"
          value={form.current_password}
          onChange={onChange}
          error={errors.current_password}
        />
        <Field
          id="new_password"
          name="new_password"
          type="password"
          label="New password"
          autoComplete="new-password"
          value={form.new_password}
          onChange={onChange}
          error={errors.new_password}
          hint={PASSWORD_RULE}
        />
        <Field
          id="confirm_new"
          name="confirm"
          type="password"
          label="Confirm new password"
          autoComplete="new-password"
          value={form.confirm}
          onChange={onChange}
          error={errors.confirm}
        />
        <Button type="submit" variant="secondary" loading={saving}>
          Update password
        </Button>
      </form>
    </Card>
  )
}

export default function Profile() {
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h1 className="text-2xl font-bold text-slate-900">Profile & settings</h1>
      <ProfileForm />
      <PasswordForm />
    </div>
  )
}
