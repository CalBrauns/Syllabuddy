import { useState } from 'react'
import { deleteTask, updateTask } from '../api'

const SHOWN = 4
const ORDER = ['exam', 'project', 'quiz', 'assignment', 'reading', 'other']

// Items whose date wasn't in the syllabus. They join the plan once they have one.
export default function NeedsDate({ tasks, onChanged }) {
  const [all, setAll] = useState(false)
  if (!tasks.length) return null
  const sorted = [...tasks].sort((a, b) => ORDER.indexOf(a.type) - ORDER.indexOf(b.type) || a.id - b.id)

  return (
    <section className="rounded-xl border border-line bg-surface px-5 py-4">
      <h2 className="text-fg font-bold text-base">Needs a date</h2>
      <p className="text-sm text-muted mt-1 mb-2">
        {tasks.length === 1 ? "This wasn't dated in your syllabus." : `These ${tasks.length} weren't dated in your syllabus.`} Add a date when you know it, and it joins your plan.
      </p>
      <ul className="divide-y divide-line">
        {(all ? sorted : sorted.slice(0, SHOWN)).map(t => <Row key={t.id} task={t} onChanged={onChanged} />)}
      </ul>
      {tasks.length > SHOWN && (
        <button onClick={() => setAll(!all)} className="mt-2 text-sm text-strong underline underline-offset-4">
          {all ? 'Show fewer' : `Show all ${tasks.length}`}
        </button>
      )}
    </section>
  )
}

function Row({ task, onChanged }) {
  const [date, setDate] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function run(action) {
    setBusy(true)
    setError('')
    try {
      await action()
      await onChanged()
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  return (
    <li className="py-2">
      <form
        onSubmit={e => { e.preventDefault(); run(() => updateTask(task.id, { due_date: date })) }}
        className="flex flex-wrap items-center gap-2"
      >
        <span className="flex-1 min-w-[10rem] text-sm font-medium text-strong">
          {task.title} <span className="text-muted font-normal">{task.class_name}</span>
        </span>
        <input
          type="date" required value={date} onChange={e => setDate(e.target.value)} aria-label={`Due date for ${task.title}`}
          className="bg-surface border border-line rounded-lg px-3 py-1.5 text-sm text-fg focus:outline-none focus:border-line-strong"
        />
        <button disabled={!date || busy} className="rounded-lg border border-line px-3 py-1.5 text-sm text-strong hover:border-line-strong disabled:opacity-40">Save</button>
        <button
          type="button" disabled={busy} onClick={() => run(() => deleteTask(task.id))}
          aria-label={`Remove ${task.title}`} className="text-sm text-muted hover:text-danger px-1"
        >✕</button>
      </form>
      {error && <p role="alert" className="text-sm text-danger mt-1">{error}</p>}
    </li>
  )
}
