// Times are minutes after midnight, matching the API
import dayjs from 'dayjs'

export const fmtTime = mins => dayjs().startOf('day').add(mins, 'minute').format(mins % 60 ? 'h:mm A' : 'h A')

export const toInput = mins =>
  `${String(Math.floor(mins / 60) % 24).padStart(2, '0')}:${String(mins % 60).padStart(2, '0')}`

export const fromInput = value => {
  const [h, m] = value.split(':').map(Number)
  return h * 60 + m
}

export const fmtRange = b => `${fmtTime(b.start)} – ${fmtTime(b.start + b.hours * 60)}`

export function fmtDuration(hours) {
  const mins = Math.round(hours * 60)
  const h = Math.floor(mins / 60), m = mins % 60
  return [h && `${h}h`, m && `${m}m`].filter(Boolean).join(' ') || '0m'
}

export const blockKey = b => `${b.id ?? 'p'}-${b.task_id}-${b.date}-${b.start}`

export const parseTopics = text => text.split(',').map(t => t.trim()).filter(Boolean)
