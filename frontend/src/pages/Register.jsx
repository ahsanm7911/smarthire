import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { Alert, Button, Card, Field } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import {
  PASSWORD_RULE,
  passwordStrength,
  validateEmail,
  validateName,
  validatePassword,
} from '../utils/validation'

const STRENGTH = [
  ['Too weak', 'bg-red-400'],
  ['Weak', 'bg-orange-400'],
  ['Fair', 'bg-yellow-400'],
  ['Good', 'bg-lime-500'],
  ['Strong', 'bg-green-500'],
]

export default function Register() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ full_name: '', email: '', password: '', confirm: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const onChange = (e) => setForm((f) => ({ ...f, [e.target.name]: e.target.value }))
  const strength = passwordStrength(form.password)

  const onSubmit = async (e) => {
    e.preventDefault()
    const errs = {
      full_name: validateName(form.full_name),
      email: validateEmail(form.email),
      password: validatePassword(form.password),
      confirm: form.password === form.confirm ? null : 'Passwords do not match.',
    }
    setErrors(errs)
    if (Object.values(errs).some(Boolean)) return

    setSubmitting(true)
    setServerError('')
    try {
      await register({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        password: form.password,
      })
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setServerError(errorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="mx-auto max-w-md">
      <Card>
        <h1 className="text-2xl font-bold text-slate-900">Create your account</h1>
        <p className="mt-1 text-sm text-slate-500">Start practising interviews in minutes.</p>
        <form onSubmit={onSubmit} className="mt-6 space-y-4" noValidate>
          <Alert>{serverError}</Alert>
          <Field
            id="full_name"
            name="full_name"
            label="Full name"
            autoComplete="name"
            value={form.full_name}
            onChange={onChange}
            error={errors.full_name}
          />
          <Field
            id="email"
            name="email"
            type="email"
            label="Email"
            autoComplete="email"
            value={form.email}
            onChange={onChange}
            error={errors.email}
          />
          <div>
            <Field
              id="password"
              name="password"
              type="password"
              label="Password"
              autoComplete="new-password"
              value={form.password}
              onChange={onChange}
              error={errors.password}
              hint={PASSWORD_RULE}
            />
            {form.password && (
              <div className="mt-2 flex items-center gap-2">
                <div className="flex flex-1 gap-1">
                  {[0, 1, 2, 3].map((i) => (
                    <div
                      key={i}
                      className={`h-1.5 flex-1 rounded ${i < strength ? STRENGTH[strength][1] : 'bg-slate-200'}`}
                    />
                  ))}
                </div>
                <span className="text-xs text-slate-500">{STRENGTH[strength][0]}</span>
              </div>
            )}
          </div>
          <Field
            id="confirm"
            name="confirm"
            type="password"
            label="Confirm password"
            autoComplete="new-password"
            value={form.confirm}
            onChange={onChange}
            error={errors.confirm}
          />
          <Button type="submit" loading={submitting} className="w-full">
            Create account
          </Button>
        </form>
        <p className="mt-6 text-center text-sm text-slate-500">
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-brand-600 hover:underline">
            Log in
          </Link>
        </p>
      </Card>
    </div>
  )
}
