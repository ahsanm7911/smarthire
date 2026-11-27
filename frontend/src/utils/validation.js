// Mirrors the backend rules in app/models/user.py.

export const PASSWORD_RULE =
  'Password must be 8-128 characters and contain at least one letter and one digit.'

export function validatePassword(pw) {
  if (!pw || pw.length < 8 || pw.length > 128 || !/[A-Za-z]/.test(pw) || !/\d/.test(pw)) {
    return PASSWORD_RULE
  }
  return null
}

export function validateEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) ? null : 'Enter a valid email address.'
}

export function validateName(name) {
  const n = name.trim()
  return n.length >= 2 && n.length <= 100 ? null : 'Name must be 2-100 characters.'
}

export function passwordStrength(pw) {
  let score = 0
  if (pw.length >= 8) score++
  if (pw.length >= 12) score++
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score++
  if (/\d/.test(pw)) score++
  if (/[^A-Za-z0-9]/.test(pw)) score++
  return Math.min(score, 4) // 0..4
}
