import { useState } from 'react'
import dayjs from 'dayjs'
import { updateTask } from '../api'
import { parseTopics } from '../time'

// How much of each upcoming test the student has actually covered
export default function TestProgress({ plan, onRefresh, onEditTask }) {
  const today = dayjs().format('YYYY-MM-DD')
  const cutoff = dayjs().add(30, 'day').format('YYYY-MM-DD')
  const tests = plan.tasks.filter(t =>
    ['exam', 'project'].includes(t.type) && !t.hidden && t.due_date >= today && t.due_date <= cutoff)
  if (!tests.length) return null

  return (
    <section className="rounded-xl border border-gray-900 px-5 py-4">
      <h2 className="text-white font-bold text-base mb-3">Coming up</h2>
      <ul className="space-y-4">
        {tests.map(t => <Test key={t.id} task={t} blocks={plan.blocks.filter(b => b.task_id === t.id)} onRefresh={onRefresh} onEdit={onEditTask} />)}
      </ul>
    </section>
  )
}

function Test({ task, blocks, onRefresh, onEdit }) {
  const [text, setText] = useState('')
  const done = blocks.filter(b => b.done)
  const topics = task.topics
  const covered = topics.filter(t => done.some(b => b.topics.includes(t)))
  const hoursDone = done.reduce((s, b) => s + b.hours, 0)
  const pct = topics.length
    ? covered.length / topics.length * 100
    : Math.min(100, hoursDone / task.estimated_hours * 100)
  const unit = task.type === 'project' ? 'steps done' : 'topics covered'

  async function save(e) {
    e.preventDefault()
    await updateTask(task.id, { topics: parseTopics(text) })
    onRefresh()
  }

  return (
    <li>
      <div className="flex items-baseline justify-between gap-3">
        <button onClick={() => onEdit(task)} title="Edit" className="text-left text-sm font-medium text-gray-200 hover:underline underline-offset-4">{task.title} <span className="text-gray-500 font-normal">{task.class_name}</span></button>
        <p className="text-xs text-gray-400 shrink-0">{dayjs(task.due_date).format('ddd, MMM D')}</p>
      </div>
      <div className="h-1.5 rounded-full bg-gray-900 mt-2 overflow-hidden">
        <div className="h-full rounded-full bg-green-500" style={{ width: `${pct}%` }} />
      </div>
      <p className="text-xs text-gray-400 mt-1.5">
        {topics.length
          ? `${covered.length} of ${topics.length} ${unit}`
          : `${hoursDone} of ${task.estimated_hours} hours done`}
      </p>
      {!topics.length && task.type === 'exam' && (
        <form onSubmit={save} className="flex gap-2 mt-2">
          <input
            value={text} onChange={e => setText(e.target.value)}
            aria-label={`What ${task.title} covers`}
            placeholder="What does it cover? Chapter 3, Chapter 4"
            className="flex-1 min-w-0 bg-black border border-gray-800 rounded-lg px-3 py-1.5 text-sm text-white placeholder-gray-600 focus:outline-none focus:border-gray-500"
          />
          <button disabled={!text.trim()} className="rounded-lg border border-gray-800 px-3 text-sm text-gray-300 hover:border-gray-600 disabled:opacity-40">Save</button>
        </form>
      )}
    </li>
  )
}
