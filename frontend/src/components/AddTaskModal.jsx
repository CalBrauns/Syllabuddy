import { useState } from 'react'
import { createTask, deleteTask, updateTask } from '../api'
import { parseTopics } from '../time'

const TASK_TYPES = ['assignment', 'exam', 'project', 'quiz', 'reading', 'other']

const TYPE_COLORS = {
  exam:       '#ef4444',
  assignment: '#3b82f6',
  project:    '#a855f7',
  quiz:       '#f97316',
  reading:    '#22c55e',
  other:      '#6b7280',
}

// Adds a task, or edits `task` when one is given
export default function AddTaskModal({ classes, task, onClose, onRefresh }) {
  const [fields, setFields] = useState({
    class_id: task?.class_id ?? classes[0]?.id ?? '',
    title: task?.title ?? '',
    type: task?.type ?? 'assignment',
    due_date: task?.due_date ?? '',
    estimated_hours: task?.estimated_hours ?? 1.0,
    description: task?.description ?? '',
    topics: task?.topics.join(', ') ?? '',
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const hasTopics = ['exam', 'quiz', 'project'].includes(fields.type)

  function set(key, value) {
    setFields(prev => ({ ...prev, [key]: value }))
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (!fields.title.trim() || !fields.due_date || !fields.class_id) {
      setError('Title, class, and due date are required.')
      return
    }
    setLoading(true)
    setError('')
    try {
      const values = {
        ...fields,
        class_id: Number(fields.class_id),
        estimated_hours: Number(fields.estimated_hours),
        topics: hasTopics ? parseTopics(fields.topics) : [],
      }
      await (task ? updateTask(task.id, values) : createTask(values))
      onRefresh()
      onClose()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const accentColor = TYPE_COLORS[fields.type] || '#6b7280'
  const inputCls = 'w-full bg-gray-950 border border-gray-800 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-700 focus:outline-none focus:border-gray-600 transition'

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80"
      onClick={onClose}
    >
      <div
        className="bg-gray-950 border-0 md:border border-gray-800 rounded-none md:rounded-xl p-6 w-full md:max-w-md shadow-2xl h-full md:h-auto overflow-y-auto"
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 mb-5">
          <div className="w-1 h-5 rounded-full" style={{ backgroundColor: accentColor }} />
          <h2 className="text-white font-bold text-base">{task ? 'Edit task' : 'Add task'}</h2>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label className="text-[10px] text-gray-600 font-semibold uppercase tracking-widest block mb-1">Class</label>
            <select value={fields.class_id} disabled={Boolean(task)} onChange={e => set('class_id', e.target.value)} className={inputCls}>
              {classes.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>

          <div>
            <label className="text-[10px] text-gray-600 font-semibold uppercase tracking-widest block mb-1">Title</label>
            <input
              type="text"
              value={fields.title}
              onChange={e => set('title', e.target.value)}
              placeholder="e.g. Midterm Exam"
              className={inputCls}
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-[10px] text-gray-600 font-semibold uppercase tracking-widest block mb-1">Type</label>
              <select value={fields.type} onChange={e => set('type', e.target.value)} className={inputCls}>
                {TASK_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
              </select>
            </div>
            <div>
              <label className="text-[10px] text-gray-600 font-semibold uppercase tracking-widest block mb-1">Due Date</label>
              <input type="date" value={fields.due_date} onChange={e => set('due_date', e.target.value)} className={inputCls} />
            </div>
          </div>

          <div>
            <label className="text-[10px] text-gray-600 font-semibold uppercase tracking-widest block mb-1">Estimated Hours</label>
            <input
              type="number"
              min="0.25" max="100" step="0.25"
              value={fields.estimated_hours}
              onChange={e => set('estimated_hours', e.target.value)}
              className={inputCls}
            />
          </div>

          {hasTopics && (
            <div>
              <label className="text-[10px] text-gray-600 font-semibold uppercase tracking-widest block mb-1">
                {fields.type === 'project' ? 'Steps' : 'What it covers'}
              </label>
              <input
                type="text"
                value={fields.topics}
                onChange={e => set('topics', e.target.value)}
                placeholder={fields.type === 'project' ? 'Research, Outline, Draft, Edit' : 'Chapter 3, Chapter 4'}
                className={inputCls}
              />
            </div>
          )}

          <div>
            <label className="text-[10px] text-gray-600 font-semibold uppercase tracking-widest block mb-1">
              Description <span className="text-gray-800 normal-case">(optional)</span>
            </label>
            <textarea
              value={fields.description}
              onChange={e => set('description', e.target.value)}
              rows={2}
              placeholder="Any extra context…"
              className={`${inputCls} resize-none`}
            />
          </div>

          {error && <p className="text-xs text-red-400">{error}</p>}

          <div className="flex gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 rounded-lg border border-gray-800 text-gray-500 hover:text-white text-sm py-2 transition"
            >Cancel</button>
            <button
              type="submit"
              disabled={loading}
              className="flex-1 rounded-lg text-black text-sm font-bold py-2 transition disabled:opacity-50"
              style={{ backgroundColor: loading ? '#4b5563' : accentColor }}
            >{loading ? 'Saving…' : task ? 'Save changes' : 'Add task'}</button>
          </div>
          {task && (
            <button
              type="button"
              disabled={loading}
              onClick={async () => { await deleteTask(task.id); onRefresh(); onClose() }}
              className="w-full pt-2 text-sm text-red-400 hover:text-red-300 underline underline-offset-4"
            >Delete this task</button>
          )}
        </form>
      </div>
    </div>
  )
}
