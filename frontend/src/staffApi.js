export function staffHeaders() {
  return { headers: { Authorization: `Token ${localStorage.getItem('staffToken') || ''}` } }
}

export function getStaffRole() {
  try {
    return localStorage.getItem('staffRole') || 'admin'
  } catch {
    return 'admin'
  }
}

export function saveStaffSession(data) {
  localStorage.setItem('staffToken', data.token)
  if (data.role) localStorage.setItem('staffRole', data.role)
}

export function clearStaffSession() {
  localStorage.removeItem('staffToken')
  localStorage.removeItem('staffRole')
}

export function isoDate(date) {
  return date.toLocaleDateString('sv-SE')
}

export function addDays(iso, days) {
  const date = new Date(`${iso}T12:00:00`)
  date.setDate(date.getDate() + days)
  return isoDate(date)
}

export function presetRange(name, today = new Date()) {
  const base = new Date(today.getFullYear(), today.getMonth(), today.getDate(), 12)
  const iso = (d) => isoDate(d)
  const weekday = (base.getDay() + 6) % 7
  const monday = new Date(base)
  monday.setDate(base.getDate() - weekday)
  if (name === 'today') return { from: iso(base), to: iso(base) }
  if (name === 'yesterday') {
    const d = new Date(base)
    d.setDate(base.getDate() - 1)
    return { from: iso(d), to: iso(d) }
  }
  if (name === 'week') {
    const end = new Date(monday)
    end.setDate(monday.getDate() + 6)
    return { from: iso(monday), to: iso(end) }
  }
  if (name === 'lastweek') {
    const start = new Date(monday)
    start.setDate(monday.getDate() - 7)
    const end = new Date(monday)
    end.setDate(monday.getDate() - 1)
    return { from: iso(start), to: iso(end) }
  }
  if (name === 'month') {
    return { from: iso(new Date(base.getFullYear(), base.getMonth(), 1, 12)), to: iso(new Date(base.getFullYear(), base.getMonth() + 1, 0, 12)) }
  }
  if (name === 'lastmonth') {
    return { from: iso(new Date(base.getFullYear(), base.getMonth() - 1, 1, 12)), to: iso(new Date(base.getFullYear(), base.getMonth(), 0, 12)) }
  }
  const start = new Date(base)
  start.setDate(base.getDate() - 29)
  return { from: iso(start), to: iso(base) }
}

export function shiftRange(range, direction) {
  const from = new Date(`${range.from}T12:00:00`)
  const to = new Date(`${range.to}T12:00:00`)
  const wholeMonth = from.getDate() === 1 && new Date(to.getFullYear(), to.getMonth() + 1, 0).getDate() === to.getDate() && from.getMonth() === to.getMonth()
  if (wholeMonth) {
    const start = new Date(from.getFullYear(), from.getMonth() + direction, 1, 12)
    const end = new Date(from.getFullYear(), from.getMonth() + direction + 1, 0, 12)
    return { from: isoDate(start), to: isoDate(end) }
  }
  const span = Math.round((to - from) / 86400000) + 1
  return { from: addDays(range.from, direction * span), to: addDays(range.to, direction * span) }
}

export function loadFilters(key) {
  try {
    return JSON.parse(sessionStorage.getItem(`staff-filters-${key}`)) || {}
  } catch {
    return {}
  }
}

export function saveFilters(key, value) {
  try {
    sessionStorage.setItem(`staff-filters-${key}`, JSON.stringify(value))
  } catch {
    return
  }
}

export function clearFilters(key) {
  try {
    sessionStorage.removeItem(`staff-filters-${key}`)
  } catch {
    return
  }
}

export const RANGE_PRESETS = ['today', 'yesterday', 'week', 'lastweek', 'month', 'lastmonth', 'last30']

export function detectPreset(range) {
  return RANGE_PRESETS.find((name) => {
    const candidate = presetRange(name)
    return candidate.from === range.from && candidate.to === range.to
  }) || null
}
