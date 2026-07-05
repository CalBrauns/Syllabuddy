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

export async function getPlan(weekStart) {
  const qs = weekStart ? `?week_start=${weekStart}` : ''
  const r = await fetch(`${BASE}/plan${qs}`, { headers: await authHeaders() })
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

export async function updateTask(id, fields) {
  const r = await fetch(`${BASE}/tasks/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(fields),
  })
  return r.json()
}
