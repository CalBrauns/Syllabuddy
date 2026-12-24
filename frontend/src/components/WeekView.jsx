import { useRef, useState } from 'react'
import dayjs from 'dayjs'
import { blockKey, fmtDuration, fmtRange, fmtTime } from '../time'

const HOUR_PX = 48
const SNAP = 15

const TYPE_LABELS = { exam: 'Exam', assignment: 'Assignment', project: 'Project', quiz: 'Quiz', reading: 'Reading', other: 'Task' }

export default function WeekView({ monday, today, plan, tasksByDay, blocksByDay, onToggle, onEditTask, onOpenBlock, onToggleBlock, onMoveBlock }) {
  const days = Array.from({ length: 7 }, (_, i) => dayjs(monday).add(i, 'day'))
  const keys = days.map(d => d.format('YYYY-MM-DD'))
  const inWeek = keys.flatMap(k => blocksByDay[k] || [])

  return (
    <>
      <div className="hidden md:block">
        <Grid {...{ days, keys, today, plan, inWeek, tasksByDay, blocksByDay, onToggle, onEditTask, onOpenBlock, onMoveBlock }} />
      </div>
      <div className="md:hidden space-y-2">
        {days.map((day, i) => (
          <DayList
            key={keys[i]} day={day} isToday={keys[i] === today}
            tasks={tasksByDay[keys[i]] || []} blocks={blocksByDay[keys[i]] || []}
            {...{ onToggle, onEditTask, onOpenBlock, onToggleBlock }}
          />
        ))}
      </div>
    </>
  )
}

function busyOn(day, busy) {
  const weekday = (day.day() + 6) % 7
  const out = []
  for (const b of busy) {
    const overnight = b.end <= b.start
    if (b.days.includes(weekday)) out.push({ ...b, end: overnight ? 1440 : b.end })
    if (overnight && b.days.includes((weekday + 6) % 7)) out.push({ ...b, start: 0 })
  }
  return out
}

function Grid({ days, keys, today, plan, inWeek, tasksByDay, blocksByDay, onToggle, onEditTask, onOpenBlock, onMoveBlock }) {
  const dragging = useRef(null)
  const [target, setTarget] = useState(null)

  const busy = days.map(d => busyOn(d, plan.busy ?? []))
  const [open, close] = plan.study_hours ?? [540, 1320]
  // Show the study day, stretched to fit anything outside it (up to 7 AM – midnight for busy times)
  const starts = [open, ...inWeek.map(b => b.start), ...busy.flat().map(b => Math.max(b.start, 420))]
  const ends = [close, ...inWeek.map(b => b.start + b.hours * 60), ...busy.flat().map(b => b.end)]
  const from = Math.floor(Math.min(...starts) / 60) * 60
  const to = Math.min(1440, Math.ceil(Math.max(...ends) / 60) * 60)
  const px = mins => (mins - from) / 60 * HOUR_PX
  const hours = Array.from({ length: (to - from) / 60 }, (_, i) => from + i * 60)

  function spot(e, key) {
    const { block, grab } = dragging.current
    const y = e.clientY - e.currentTarget.getBoundingClientRect().top - grab
    const mins = Math.round((y / HOUR_PX * 60 + from) / SNAP) * SNAP
    return { key, start: Math.max(from, Math.min(mins, to - block.hours * 60)) }
  }

  const canDrop = key => dragging.current && key >= today && key < dragging.current.block.due_date

  return (
    <div className="rounded-xl border border-line bg-surface overflow-hidden">
      <div className="grid grid-cols-[3.5rem_repeat(7,minmax(0,1fr))] border-b border-line">
        <div />
        {days.map((day, i) => {
          const tasks = tasksByDay[keys[i]] || []
          return (
            <div key={keys[i]} className={`border-l border-line p-2 ${keys[i] === today ? 'bg-fg/5' : ''}`}>
              <p className={`text-sm font-semibold mb-1.5 ${keys[i] === today ? 'text-fg' : 'text-muted'}`}>
                {day.format('ddd D')}
              </p>
              {tasks.map(t => <DueItem key={t.id} task={t} onToggle={onToggle} onEdit={onEditTask} />)}
            </div>
          )
        })}
      </div>

      <div className="grid grid-cols-[3.5rem_repeat(7,minmax(0,1fr))] overflow-y-auto max-h-[640px]">
        <div className="relative" style={{ height: px(to) }}>
          {hours.slice(1).map(h => (
            <span key={h} className="absolute right-2 -translate-y-1/2 text-xs text-muted" style={{ top: px(h) }}>{fmtTime(h)}</span>
          ))}
        </div>
        {keys.map((key, i) => (
          <div
            key={key}
            data-day={key}
            className={`relative border-l border-line ${key === today ? 'bg-fg/5' : ''}`}
            style={{ height: px(to) }}
            onDragOver={e => {
              if (!canDrop(key)) return
              e.preventDefault()
              const next = spot(e, key)
              setTarget(prev => prev?.key === next.key && prev.start === next.start ? prev : next)
            }}
            onDrop={e => {
              if (!canDrop(key)) return
              e.preventDefault()
              const { start } = spot(e, key)
              const { block } = dragging.current
              if (key !== block.date || start !== block.start) onMoveBlock(block, key, start)
            }}
          >
            {hours.slice(1).map(h => <div key={h} className="absolute inset-x-0 border-t border-line" style={{ top: px(h) }} />)}
            {busy[i].filter(b => b.end > from).map((b, n) => (
              <div
                key={n}
                className="absolute inset-x-0 bg-hover px-2 py-1 text-xs text-muted overflow-hidden"
                style={{ top: px(Math.max(b.start, from)), height: px(b.end) - px(Math.max(b.start, from)) }}
              >{b.label}</div>
            ))}
            {target?.key === key && dragging.current && (
              <div
                className="absolute inset-x-1 rounded-lg border-2 border-dashed border-fg/60 z-20 pointer-events-none px-2 text-xs text-fg"
                style={{ top: px(target.start), height: dragging.current.block.hours * HOUR_PX }}
              >{fmtTime(target.start)}</div>
            )}
            {(blocksByDay[key] || []).map(b => (
              <button
                key={blockKey(b)}
                draggable={!b.done && key >= today}
                onDragStart={e => {
                  dragging.current = { block: b, grab: e.clientY - e.currentTarget.getBoundingClientRect().top }
                  e.dataTransfer.effectAllowed = 'move'
                  e.dataTransfer.setData('text/plain', b.task_title)
                }}
                onDragEnd={() => { dragging.current = null; setTarget(null) }}
                onClick={() => onOpenBlock(b)}
                title={`${b.focus || b.task_title}, ${fmtRange(b)}`}
                className={`absolute inset-x-1 z-10 rounded-lg px-2 text-left overflow-hidden flex flex-col justify-start text-fg hover:brightness-125 transition
                  ${b.done ? 'opacity-50' : 'cursor-grab'} ${b.hours < 0.75 ? 'py-0.5' : 'py-1.5'}`}
                style={{
                  top: px(b.start) + 1, height: b.hours * HOUR_PX - 2,
                  backgroundColor: `color-mix(in srgb, ${b.color} 32%, rgb(var(--surface)))`,
                }}
              >
                <span className={`text-xs font-semibold leading-tight ${b.hours < 1 ? 'truncate w-full' : 'line-clamp-2'} ${b.done ? 'line-through' : ''}`}>
                  {b.done ? '✓ ' : ''}{b.focus || b.task_title}
                </span>
                {b.hours >= 1 && <span className="text-xs text-fg/80 truncate w-full">{b.focus ? b.task_title : fmtTime(b.start)}</span>}
              </button>
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}

function DueItem({ task, onToggle, onEdit }) {
  const done = Boolean(task.hidden)
  return (
    <div className="flex items-start gap-1.5 mb-1">
      <input
        type="checkbox" checked={done} onChange={() => onToggle(task.id)} aria-label={`${task.title} done`}
        className="mt-0.5 w-3 h-3 shrink-0 cursor-pointer" style={{ accentColor: task.color }}
      />
      <button onClick={() => onEdit(task)} title="Edit"
        className={`text-left text-xs leading-tight min-w-0 break-words flex-1 hover:underline underline-offset-4 ${done ? 'line-through text-faint' : 'text-strong'}`}>
        {task.title} <span className="text-muted">{TYPE_LABELS[task.type]} due</span>
      </button>
    </div>
  )
}

function DayList({ day, isToday, tasks, blocks, onToggle, onEditTask, onOpenBlock, onToggleBlock }) {
  return (
    <section className={`rounded-xl border bg-surface px-4 py-3 ${isToday ? 'border-fg/25' : 'border-line'}`}>
      <h3 className={`text-sm font-semibold ${isToday ? 'text-fg' : 'text-muted'}`}>
        {isToday ? 'Today' : day.format('dddd, MMM D')}
      </h3>
      {tasks.map(t => (
        <div key={t.id} className="flex items-center gap-3 mt-2 text-sm">
          <input type="checkbox" checked={Boolean(t.hidden)} onChange={() => onToggle(t.id)} aria-label={`${t.title} done`} className="w-4 h-4" style={{ accentColor: t.color }} />
          <button onClick={() => onEditTask(t)} className={`text-left hover:underline underline-offset-4 ${t.hidden ? 'line-through text-faint' : 'text-strong'}`}>
            {t.title} <span className="text-muted">{TYPE_LABELS[t.type]} due</span>
          </button>
        </div>
      ))}
      {blocks.map(b => <SessionRow key={blockKey(b)} block={b} onOpen={onOpenBlock} onToggle={onToggleBlock} />)}
      {!tasks.length && !blocks.length && <p className="text-sm text-faint mt-1">Nothing planned</p>}
    </section>
  )
}

export function SessionRow({ block, onOpen, onToggle }) {
  return (
    <div className="flex items-start gap-3 mt-3">
      <input
        type="checkbox" checked={block.done} onChange={() => onToggle(block)}
        aria-label={`${block.focus || block.task_title} finished`}
        className="w-4 h-4 mt-0.5 shrink-0 cursor-pointer" style={{ accentColor: block.color }}
      />
      <button onClick={() => onOpen(block)} className="flex-1 min-w-0 text-left group">
        <p className={`text-sm font-medium group-hover:underline underline-offset-4 ${block.done ? 'line-through text-muted' : 'text-strong'}`}>
          {block.focus || block.task_title}
        </p>
        <p className="text-xs text-muted mt-0.5">
          <span className="inline-block w-2 h-2 rounded-full mr-1.5" style={{ backgroundColor: block.color }} />
          {fmtRange(block)} ({fmtDuration(block.hours)}), {block.focus ? `${block.task_title}, ` : ''}{block.class_name}
        </p>
      </button>
    </div>
  )
}
