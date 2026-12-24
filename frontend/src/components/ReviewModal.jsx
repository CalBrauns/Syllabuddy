import { useState } from 'react'
import dayjs from 'dayjs'
import Modal, { inputCls, labelCls, primaryCls, secondaryCls } from './Modal'
import { importClass } from '../api'
import { parseTopics } from '../time'

const TYPES = ['exam', 'quiz', 'project', 'assignment', 'reading', 'other']
const TOPIC_LABEL = { exam: 'What it covers', quiz: 'What it covers', project: 'Steps' }

export default function ReviewModal({ draft, onClose, onSaved }) {
  const [name, setName] = useState(draft.class_name)
  const [tasks, setTasks] = useState(() =>
    draft.tasks
      .map((t, i) => ({ ...t, key: i, needsDate: !t.due_date, due_date: t.due_date ?? '', topicsText: t.topics.join(', ') }))
      .sort((a, b) => b.needsDate - a.needsDate || Boolean(b.check) - Boolean(a.check)))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const update = (key, field, value) =>
    setTasks(prev => prev.map(t => t.key === key ? { ...t, [field]: value } : t))

  const missing = tasks.filter(t => !t.due_date).length
  const toCheck = tasks.filter(t => t.check).length
  const dated = tasks.filter(t => t.due_date)
  const old = dated.length > 0 && dated.every(t => t.due_date < dayjs().format('YYYY-MM-DD'))
  const invalid = !name.trim() || tasks.some(t => !t.title.trim() || !(Number(t.estimated_hours) > 0))

  async function save() {
    setSaving(true)
    setError('')
    try {
      await importClass({
        class_name: name.trim(),
        tasks: tasks.map(t => ({
          title: t.title.trim(), type: t.type, due_date: t.due_date, description: t.description,
          estimated_hours: Number(t.estimated_hours),
          topics: TOPIC_LABEL[t.type] ? parseTopics(t.topicsText) : [],
        })),
      })
      onSaved()
    } catch (e) {
      setError(e.message)
      setSaving(false)
    }
  }

  return (
    <Modal
      wide
      title="Check your syllabus"
      onClose={onClose}
      footer={<>
        <button onClick={onClose} className={secondaryCls}>Discard</button>
        <button onClick={save} disabled={saving || missing > 0 || invalid} className={primaryCls}>
          {saving ? 'Saving…' : 'Build my plan'}
        </button>
      </>}
    >
      <p className="text-sm text-gray-400 mb-4">
        Compare this with your syllabus and fix anything that's off. Your study plan is built from these dates.
      </p>

      {old && (
        <p className="text-sm text-yellow-300 border border-yellow-500/30 bg-yellow-500/5 rounded-lg px-3 py-2 mb-4">
          Every date here has already passed. This may be last term's syllabus.
        </p>
      )}
      {toCheck > 0 && (
        <p className="text-sm text-yellow-300 border border-yellow-500/30 bg-yellow-500/5 rounded-lg px-3 py-2 mb-4">
          {toCheck === 1 ? '1 item needs' : `${toCheck} items need`} a closer look. The reason is under each one.
        </p>
      )}
      {missing > 0 && (
        <p className="text-sm text-yellow-300 border border-yellow-500/30 bg-yellow-500/5 rounded-lg px-3 py-2 mb-4">
          {missing === 1 ? '1 item has' : `${missing} items have`} no date in the syllabus. Add the date, or remove it for now.
        </p>
      )}
      {error && <p role="alert" className="text-sm text-red-400 mb-4">{error}</p>}

      <label className="block mb-5">
        <span className={labelCls}>Class name</span>
        <input value={name} onChange={e => setName(e.target.value)} className={inputCls} />
      </label>

      <ul className="divide-y divide-gray-800 border-y border-gray-800">
        {tasks.map(t => (
          <li key={t.key} className="py-4">
            <div className="grid grid-cols-2 md:grid-cols-[1fr_8rem_9.5rem_5rem_2rem] gap-2 items-end">
              <label className="col-span-2 md:col-span-1">
                <span className={labelCls}>Title</span>
                <input value={t.title} onChange={e => update(t.key, 'title', e.target.value)} className={inputCls} />
              </label>
              <label>
                <span className={labelCls}>Type</span>
                <select value={t.type} onChange={e => update(t.key, 'type', e.target.value)} className={inputCls}>
                  {TYPES.map(x => <option key={x}>{x}</option>)}
                </select>
              </label>
              <label>
                <span className={labelCls}>Due</span>
                <input
                  type="date" value={t.due_date}
                  onChange={e => update(t.key, 'due_date', e.target.value)}
                  className={`${inputCls} [color-scheme:dark] ${t.due_date ? '' : '!border-yellow-500/60'}`}
                />
              </label>
              <label>
                <span className={labelCls}>Hours</span>
                <input
                  type="number" min="0.25" max="100" step="0.25" value={t.estimated_hours}
                  onChange={e => update(t.key, 'estimated_hours', e.target.value)} className={inputCls}
                />
              </label>
              <button
                onClick={() => setTasks(prev => prev.filter(x => x.key !== t.key))}
                aria-label={`Remove ${t.title}`}
                className="text-gray-500 hover:text-red-400 transition py-2 text-sm justify-self-end"
              >✕</button>
            </div>
            {t.check && <p className="text-sm text-yellow-300 mt-2">{t.check}</p>}
            {TOPIC_LABEL[t.type] && (
              <label className="block mt-2">
                <span className={labelCls}>{TOPIC_LABEL[t.type]}, separated by commas</span>
                <input
                  value={t.topicsText}
                  onChange={e => update(t.key, 'topicsText', e.target.value)}
                  placeholder={t.type === 'project' ? 'Research, Outline, Draft, Edit' : 'Chapter 3, Chapter 4, Chapter 5'}
                  className={inputCls}
                />
              </label>
            )}
          </li>
        ))}
      </ul>
      {tasks.length === 0 && (
        <p className="text-sm text-gray-400 py-4">Nothing with a due date was found. You can save the class and add tasks yourself.</p>
      )}
    </Modal>
  )
}
