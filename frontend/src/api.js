import dayjs from 'dayjs'

const BASE = import.meta.env.VITE_API_URL ?? '/api'

let _getToken = async () => null

export function setTokenGetter(fn) {
  _getToken = fn
}

async function authHeaders() {
  const token = await _getToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export async function getClasses() {
  const r = await fetch(`${BASE}/classes`, { headers: await authHeaders() })
  return r.json()
}

export async function deleteClass(id) {
  await fetch(`${BASE}/classes/${id}`, { method: 'DELETE', headers: await authHeaders() })
}

export async function uploadSyllabus(file) {
  const form = new FormData()
  form.append('file', file)
  const r = await fetch(`${BASE}/upload`, {
    method: 'POST',
    headers: await authHeaders(),
    body: form,
  })
  if (!r.ok) {
    const text = await r.text()
    let detail = 'Upload failed'
    try { detail = JSON.parse(text).detail } catch { detail = text.slice(0, 200) }
    throw new Error(detail)
  }
  return r.json()
}

export async function getPlan() {
  const params = new URLSearchParams({
    today: dayjs().format('YYYY-MM-DD'),
    now: dayjs().hour() * 60 + dayjs().minute(),
  })
  const r = await fetch(`${BASE}/plan?${params}`, { headers: await authHeaders() })
  return r.json()
}

export async function getLimits() {
  const r = await fetch(`${BASE}/plan/limits`, { headers: await authHeaders() })
  return r.json()
}

export async function startCheckout() {
  const r = await fetch(`${BASE}/upgrade/checkout`, {
    method: 'POST',
    headers: await authHeaders(),
  })
  if (!r.ok) {
    const text = await r.text()
    let detail = 'Checkout failed'
    try { detail = JSON.parse(text).detail } catch { detail = text.slice(0, 200) }
    throw new Error(detail)
  }
  const { url } = await r.json()
  window.location.href = url
}

export async function getSidebarTasks(classId) {
  const r = await fetch(`${BASE}/tasks/sidebar/${classId}`, { headers: await authHeaders() })
  return r.json()
}

export async function toggleTask(id) {
  const r = await fetch(`${BASE}/tasks/${id}/toggle`, {
    method: 'POST',
    headers: await authHeaders(),
  })
  return r.json()
}

async function send(method, path, body) {
  const r = await fetch(`${BASE}${path}`, {
    method,
    headers: { ...(body && { 'Content-Type': 'application/json' }), ...(await authHeaders()) },
    body: body && JSON.stringify(body),
  })
  if (!r.ok) {
    const { detail } = await r.json().catch(() => ({}))
    throw new Error(typeof detail === 'string' ? detail : 'Something went wrong. Please try again.')
  }
  return r.json()
}

export const importClass = draft => send('POST', '/classes/import', draft)

// A planned session has no id until the student finishes or moves it
function saveSession(block, changes) {
  if (block.id) return send('PATCH', `/sessions/${block.id}`, changes)
  const { task_id, date, start, hours, focus, topics } = block
  return send('POST', '/sessions', {
    task_id, date, start, hours, focus, topics, ...changes,
    ...(changes.date && { moved_from: date }),
  })
}

export const setSessionDone = (block, done) =>
  saveSession(block, { done, focus: block.focus, topics: block.topics })
export const moveSession = (block, date, start) => saveSession(block, { date, start })
export const resetSession = block => send('DELETE', `/sessions/${block.id}`)
export const skipDay = block =>
  send('POST', '/sessions/skip', { task_id: block.task_id, date: block.date })

export const addBusy = busy => send('POST', '/busy', busy)
export const deleteBusy = id => send('DELETE', `/busy/${id}`)

export async function deleteTask(id) {
  await fetch(`${BASE}/tasks/${id}`, { method: 'DELETE', headers: await authHeaders() })
}

export async function createTask(fields) {
  const r = await fetch(`${BASE}/tasks`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(fields),
  })
  if (!r.ok) {
    const text = await r.text()
    let detail = 'Failed to create task'
    try { detail = JSON.parse(text).detail } catch { detail = text.slice(0, 200) }
    throw new Error(detail)
  }
  return r.json()
}

export async function getSchedulerSettings() {
  const r = await fetch(`${BASE}/settings/scheduler`, { headers: await authHeaders() })
  return r.json()
}

export async function saveSchedulerSettings(settings) {
  const r = await fetch(`${BASE}/settings/scheduler`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(settings),
  })
  return r.json()
}

export async function getVacations() {
  const r = await fetch(`${BASE}/vacations`, { headers: await authHeaders() })
  return r.json()
}

export async function addVacation(label, start_date, end_date) {
  const r = await fetch(`${BASE}/vacations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ label, start_date, end_date }),
  })
  return r.json()
}

export async function deleteVacation(id) {
  await fetch(`${BASE}/vacations/${id}`, { method: 'DELETE', headers: await authHeaders() })
}

export const updateTask = (id, fields) => send('PATCH', `/tasks/${id}`, fields)

export const sendFeedback = (message, screen) => send('POST', '/feedback', { message, screen })

export const saveTheme = theme => send('PUT', '/settings/theme', { theme })

export const getReminders = () => send('GET', '/reminders')
export const saveReminders = hour =>
  send('PUT', '/reminders', { hour, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone })
export const stopReminders = () => send('DELETE', '/reminders')

export const exportAccount = () => send('GET', '/account/export')
export const deleteAccount = () => send('DELETE', '/account')

export async function openBilling() {
  const { url } = await send('POST', '/billing/portal')
  window.location.href = url
}
