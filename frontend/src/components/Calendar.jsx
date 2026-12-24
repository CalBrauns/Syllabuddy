import dayjs from 'dayjs'
import isoWeek from 'dayjs/plugin/isoWeek'
import { deleteTask } from '../api'
import SemesterView from './SemesterView'
import WeekView from './WeekView'
import { fmtRange } from '../time'

dayjs.extend(isoWeek)

const TYPE_LABELS = {
  exam:       'Exam',
  assignment: 'Assignment',
  project:    'Project',
  quiz:       'Quiz',
  reading:    'Reading',
  other:      'Task',
}

function escapeICS(str) {
  return String(str ?? '').replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\n/g, '\\n')
}

function generateICS(tasks, blocks) {
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Syllabuddy//EN',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
  ]
  for (const t of tasks) {
    const start = t.due_date.replace(/-/g, '')
    const end   = dayjs(t.due_date).add(1, 'day').format('YYYYMMDD')
    lines.push(
      'BEGIN:VEVENT',
      `UID:syllabuddy-task-${t.id}@syllabuddy`,
      `DTSTART;VALUE=DATE:${start}`,
      `DTEND;VALUE=DATE:${end}`,
      `SUMMARY:${escapeICS(t.title)}`,
      `DESCRIPTION:${escapeICS(`${TYPE_LABELS[t.type] || 'Task'} · ${t.estimated_hours}h · ${t.class_name || ''}`)}`,
      `CATEGORIES:${escapeICS(TYPE_LABELS[t.type] || 'Task')}`,
      'END:VEVENT',
    )
  }
  for (const b of blocks) {
    // No time zone on purpose: 7 PM stays 7 PM wherever the calendar opens it
    const at = dayjs(b.date).add(b.start, 'minute')
    lines.push(
      'BEGIN:VEVENT',
      `UID:syllabuddy-session-${b.task_id}-${b.date}-${b.start}@syllabuddy`,
      `DTSTART:${at.format('YYYYMMDD[T]HHmmss')}`,
      `DTEND:${at.add(b.hours * 60, 'minute').format('YYYYMMDD[T]HHmmss')}`,
      `SUMMARY:${escapeICS(b.focus ? `${b.focus} (${b.task_title})` : `Work on ${b.task_title}`)}`,
      `DESCRIPTION:${escapeICS(`${b.class_name}, ${fmtRange(b)}`)}`,
      'END:VEVENT',
    )
  }
  lines.push('END:VCALENDAR')
  return lines.join('\r\n')
}

function downloadICS(plan) {
  const tasks = plan?.tasks?.filter(t => !t.hidden) ?? []
  if (!tasks.length) return
  const ics = generateICS(tasks, plan.blocks.filter(b => !b.done))
  const blob = new Blob([ics], { type: 'text/calendar;charset=utf-8' })
  const url  = URL.createObjectURL(blob)
  const a    = document.createElement('a')
  a.href     = url
  a.download = 'syllabuddy.ics'
  a.click()
  URL.revokeObjectURL(url)
}

export default function Calendar({ view, onViewChange, currentDate, onNavigate, plan, onRefresh, onToggle, onToggleBlock, onOpenBlock, onMoveBlock, onEditTask }) {
  const today = dayjs().format('YYYY-MM-DD')

  const tasksByDay = {}
  const blocksByDay = {}

  if (plan) {
    plan.tasks?.forEach(t => { tasksByDay[t.due_date] = [...(tasksByDay[t.due_date] || []), t] })
    plan.blocks?.forEach(b => { blocksByDay[b.date] = [...(blocksByDay[b.date] || []), b] })
  }

  async function handleDeleteTask(id) {
    await deleteTask(id)
    onRefresh()
  }

  return (
    <div className="flex flex-col gap-4 flex-1">

      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {view !== 'semester' ? (
            <>
              <button
                onClick={() => onNavigate(-1)}
                className="w-8 h-8 flex items-center justify-center rounded-lg text-gray-500 hover:text-white hover:bg-gray-900 transition text-sm"
              >←</button>
              <span className="text-sm font-semibold text-white min-w-[170px] text-center">
                {view === 'week'
                  ? `${dayjs(currentDate).format('MMM D')} – ${dayjs(currentDate).add(6, 'day').format('MMM D, YYYY')}`
                  : dayjs(currentDate).format('MMMM YYYY')}
              </span>
              <button
                onClick={() => onNavigate(1)}
                className="w-8 h-8 flex items-center justify-center rounded-lg text-gray-500 hover:text-white hover:bg-gray-900 transition text-sm"
              >→</button>
              <button
                onClick={() => onNavigate(0)}
                className="ml-1 text-xs text-gray-500 hover:text-white border border-gray-800 hover:border-gray-600 rounded-lg px-3 py-1.5 transition"
              >Today</button>
            </>
          ) : (
            <span className="text-sm font-semibold text-white">Semester Overview</span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => downloadICS(plan)}
            title="Export to Google Calendar / ICS"
            className="flex items-center gap-1.5 text-xs text-gray-500 hover:text-white border border-gray-800 hover:border-gray-600 rounded-lg px-3 py-1.5 transition"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5M16.5 12L12 16.5m0 0L7.5 12m4.5 4.5V3" />
            </svg>
            <span className="hidden sm:inline">Export</span>
          </button>

          <div className="flex rounded-lg border border-gray-800 overflow-hidden">
            {['week', 'month', 'semester'].map(v => (
              <button
                key={v}
                onClick={() => onViewChange(v)}
                className={`px-3 py-1.5 text-xs font-medium transition capitalize
                  ${view === v
                    ? 'bg-white text-black'
                    : 'text-gray-500 hover:text-white hover:bg-gray-900'}`}
              >{v}</button>
            ))}
          </div>
        </div>
      </div>

      {/* Views */}
      {view === 'week' && (
        <WeekView
          monday={currentDate}
          today={today}
          plan={plan}
          tasksByDay={tasksByDay}
          blocksByDay={blocksByDay}
          onEditTask={onEditTask}
          onToggle={onToggle}
          onToggleBlock={onToggleBlock}
          onOpenBlock={onOpenBlock}
          onMoveBlock={onMoveBlock}
        />
      )}
      {view === 'month' && (
        <MonthView
          monthStart={dayjs(currentDate).startOf('month').format('YYYY-MM-DD')}
          today={today}
          tasksByDay={tasksByDay}
          blocksByDay={blocksByDay}
          onDelete={handleDeleteTask}
          onToggle={onToggle}
        />
      )}
      {view === 'semester' && <SemesterView plan={plan} />}
    </div>
  )
}

// ── Month View ───────────────────────────────────────────────────────────────

function MonthView({ monthStart, today, tasksByDay, blocksByDay, onDelete, onToggle }) {
  const first = dayjs(monthStart)
  const month = first.month()
  const gridStart = first.startOf('isoWeek')
  const cells = Array.from({ length: 42 }, (_, i) => gridStart.add(i, 'day'))
  const DOW = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

  return (
    <div className="flex flex-col gap-1 flex-1">
      <div className="grid grid-cols-7 gap-1">
        {DOW.map(d => (
          <div key={d} className="text-center text-[12px] font-semibold text-gray-700 uppercase tracking-wider py-1">
            {d}
          </div>
        ))}
      </div>

      <div className="grid grid-cols-7 gap-1 flex-1">
        {cells.map((day, i) => {
          const key = day.format('YYYY-MM-DD')
          const inMonth = day.month() === month
          const isToday = key === today
          const tasks = tasksByDay[key] || []
          const blocks = blocksByDay[key] || []
          const totalStudy = blocks.reduce((s, b) => s + b.hours, 0)

          return (
            <div
              key={i}
              className={`rounded-lg border min-h-[100px] flex flex-col p-1.5 transition
                ${isToday
                  ? 'border-white/15 bg-gray-950'
                  : inMonth
                    ? 'border-gray-900 bg-black'
                    : 'border-gray-900/50 bg-black/40'}`}
            >
              {/* Day number */}
              <div className={`w-5 h-5 flex items-center justify-center rounded-full text-[13px] font-bold mb-1
                ${isToday ? 'bg-white text-black' : inMonth ? 'text-gray-400' : 'text-gray-800'}`}>
                {day.format('D')}
              </div>

              {/* Tasks */}
              <div className="space-y-0.5 flex-1">
                {tasks.slice(0, 3).map(t => {
                  const done = Boolean(t.hidden)
                  const checkColor = done ? t.color : urgencyColor(t.due_date)
                  return (
                    <div
                      key={t.id}
                      className={`group flex items-center gap-1 rounded px-1 py-0.5 hover:bg-gray-900 transition ${done ? 'opacity-50' : ''}`}
                    >
                      <input
                        type="checkbox"
                        checked={done}
                        onChange={() => onToggle?.(t.id)}
                        onClick={e => e.stopPropagation()}
                        className="shrink-0 w-2.5 h-2.5 cursor-pointer"
                        style={{ accentColor: checkColor }}
                      />
                      <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ backgroundColor: t.color }} />
                      <span className={`text-[12px] truncate flex-1 ${done ? 'line-through text-gray-600' : 'text-gray-400'}`}>{t.title}</span>
                      <button
                        onClick={e => { e.stopPropagation(); onDelete(t.id) }}
                        className="opacity-0 group-hover:opacity-100 text-gray-700 hover:text-red-400 transition text-[12px] shrink-0"
                      >✕</button>
                    </div>
                  )
                })}
                {tasks.length > 3 && (
                  <p className="text-[12px] text-gray-700 pl-1">+{tasks.length - 3} more</p>
                )}
              </div>

              {/* Study indicator */}
              {totalStudy > 0 && (
                <div className="flex items-center gap-1 mt-1 pt-1 border-t border-gray-900">
                  {blocks.slice(0, 4).map((b, i) => (
                    <div key={i} className="w-1.5 h-1.5 rounded-full shrink-0" style={{ backgroundColor: studyUrgencyColor(b.date, b.due_date) }} />
                  ))}
                  <span className="text-[13px] text-gray-500 ml-0.5">{fmtMins(totalStudy)}</span>
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

// ── Shared sub-components ────────────────────────────────────────────────────

function urgencyColor(dueDate) {
  const days = dayjs(dueDate).diff(dayjs().startOf('day'), 'day')
  if (days <= 1) return '#ef4444'
  if (days <= 4) return '#f97316'
  if (days < 7)  return '#eab308'
  return '#22c55e'
}

function studyUrgencyColor(blockDate, dueDate) {
  const days = dayjs(dueDate).diff(dayjs(blockDate).startOf('day'), 'day')
  if (days <= 1) return '#ef4444'  // red: day before due
  if (days <= 4) return '#f97316'  // orange: 2–4 days out
  if (days < 7)  return '#eab308'  // yellow: 5–6 days out
  return '#22c55e'                  // green: 7+ days out
}

function fmtMins(hours) {
  const mins = Math.round(hours * 60)
  if (mins < 60) return `${mins}m`
  const h = Math.floor(mins / 60)
  const m = mins % 60
  return m === 0 ? `${h}h` : `${h}h ${m}m`
}
