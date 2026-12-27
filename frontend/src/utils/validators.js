/** Input validators. */

export function validateEmail(v) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v) ? null : 'Valid email required.'
}

export function validateRequired(v, label = 'Field') {
  return v && v.toString().trim() ? null : `${label} is required.`
}

export function validateSlug(v) {
  return /^[a-z0-9-]+$/.test(v) ? null : 'Slug must be lowercase letters, numbers, and hyphens only.'
}

export function validatePassword(v) {
  if (!v || v.length < 8) return 'Password must be at least 8 characters.'
  return null
}
