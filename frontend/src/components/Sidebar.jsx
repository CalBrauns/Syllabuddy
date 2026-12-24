import { useState } from 'react'
import { uploadSyllabus, deleteClass, startCheckout, addVacation, deleteVacation } from '../api'

export default function Sidebar({ classes, limits, visibleClasses, onToggleClass, onRefresh, onAddTask, onMobileClose, vacations, onDraft, onOpenMyWeek, onOpenSettings, onOpenAccount, onOpenFeedback }) {
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [collapsed, setCollapsed] = useState(false)

  const [upgrading, setUpgrading] = useState(false)
  const atLimit = limits && classes.length >= limits.max_classes
  const premium = limits?.premium ?? false
  const badge = limits?.beta ? 'Beta' : premium ? 'Pro' : ''

  async function handleUpgrade() {
    setUpgrading(true)
    try { await startCheckout() } catch (e) { setError(e.message); setUpgrading(false) }
  }

  async function handleFile(file) {
    if (!file) return
    if (!/\.(pdf|docx|png|jpe?g|webp)$/i.test(file.name)) {
      setError('Upload a PDF, Word file (.docx) or photo.')
      return
    }
    setError('')
    setLoading(true)
    try {
      onDraft(await uploadSyllabus(file))
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  function onDrop(e) {
    e.preventDefault()
    setDragging(false)
    handleFile(e.dataTransfer.files[0])
  }

  async function handleDelete(id) {
    if (!confirm('Remove this class and all its tasks?')) return
    await deleteClass(id)
    onRefresh()
  }

  return (
    <aside className={`shrink-0 flex flex-col bg-surface border-r border-line h-screen md:min-h-screen overflow-y-auto transition-all duration-200 overflow-x-hidden ${collapsed ? 'w-12' : 'w-64'}`}>
      <div className={`flex flex-col gap-6 ${collapsed ? 'p-3' : 'p-5'}`}>

        {/* Logo + collapse */}
        <div className={`flex items-center pt-1 ${collapsed ? 'flex-col gap-2' : 'justify-between'}`}>
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded bg-primary flex items-center justify-center text-on-primary font-bold text-xs shrink-0">S</div>
            {!collapsed && (
              <div className="flex items-center gap-1.5">
                <span className="font-semibold text-fg tracking-tight text-sm">Syllabuddy</span>
                {badge && (
                  <span className="text-[9px] font-bold uppercase tracking-widest px-1.5 py-0.5 rounded bg-primary text-on-primary">
                    {badge}
                  </span>
                )}
              </div>
            )}
          </div>
          <div className="flex items-center gap-1">
            {/* Close button — mobile only */}
            {!collapsed && (
              <button
                onClick={onMobileClose}
                className="md:hidden text-faint hover:text-fg transition p-1 rounded hover:bg-hover"
              >✕</button>
            )}
            {/* Collapse button — desktop only */}
            <button
              onClick={() => setCollapsed(c => !c)}
              title={collapsed ? 'Expand' : 'Collapse'}
              className="hidden md:block text-faint hover:text-fg transition text-xs p-1 rounded hover:bg-hover"
            >{collapsed ? '→' : '←'}</button>
          </div>
        </div>

        {!collapsed && (
          <>
            {/* Classes */}
            <div>
              <div className="flex items-center justify-between mb-3">
                <p className="text-[9px] font-bold text-faint uppercase tracking-widest">Classes</p>
                <button
                  onClick={onAddTask}
                  disabled={classes.length === 0}
                  title={classes.length === 0 ? 'Add a class first' : 'Add task manually'}
                  className="text-[10px] text-muted hover:text-fg disabled:opacity-40 disabled:cursor-not-allowed transition font-semibold"
                >+ Task</button>
              </div>

              {classes.length === 0 && (
                <p className="text-xs text-faint italic">No classes yet.</p>
              )}

              <ul className="space-y-0.5">
                {classes.map(c => {
                  const visible = visibleClasses?.has(c.id) ?? true
                  return (
                    <li key={c.id} className="group rounded-lg px-2 py-1.5 hover:bg-hover transition">
                      <div className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={visible}
                          onChange={() => onToggleClass(c.id)}
                          className="shrink-0 w-3 h-3 rounded cursor-pointer"
                          style={{ accentColor: c.color }}
                        />
                        <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: c.color }} />
                        <span className={`text-xs truncate flex-1 ${visible ? 'text-strong' : 'text-faint line-through'}`}>
                          {c.name}
                        </span>
                        <button
                          onClick={() => handleDelete(c.id)}
                          className="text-faint hover:text-danger opacity-0 group-hover:opacity-100 transition text-[10px] shrink-0"
                        >✕</button>
                      </div>
                      <p className="text-[10px] text-faint mt-0.5 pl-5">
                        {c.task_count} {c.task_count === 1 ? 'task' : 'tasks'}
                      </p>
                    </li>
                  )
                })}
              </ul>
            </div>

            {/* Upload */}
            <div>
              <p className="text-[9px] font-bold text-faint uppercase tracking-widest mb-3">Add Class</p>

              {atLimit && !premium ? (
                <div className="rounded-lg border border-dashed border-line p-4 text-center">
                  <p className="text-xs text-fg font-semibold">Free plan: 1 class</p>
                  <p className="text-[10px] text-faint mt-1 mb-3">Upgrade for unlimited classes, priority parsing, and more.</p>
                  <button
                    onClick={handleUpgrade}
                    disabled={upgrading}
                    className="w-full rounded-lg bg-primary text-on-primary text-xs font-bold py-1.5 transition hover:opacity-90 disabled:opacity-50"
                  >{upgrading ? 'Redirecting…' : 'Upgrade to Pro →'}</button>
                </div>
              ) : (
                <label
                  onDragOver={e => { e.preventDefault(); setDragging(true) }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={onDrop}
                  className={`flex flex-col items-center gap-2 rounded-lg border-2 border-dashed p-4 cursor-pointer transition
                    ${dragging ? 'border-fg/30 bg-fg/5' : 'border-line hover:border-line-strong'}`}
                >
                  <input type="file" accept=".pdf,.docx,.png,.jpg,.jpeg,.webp" className="hidden" onChange={e => { handleFile(e.target.files[0]); e.target.value = '' }} />
                  {loading ? (
                    <div className="flex flex-col items-center gap-2">
                      <div className="w-4 h-4 border border-line-strong border-t-fg rounded-full animate-spin" />
                      <p className="text-[10px] text-muted">Parsing syllabus…</p>
                    </div>
                  ) : (
                    <>
                      <svg className="w-5 h-5 text-faint" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                          d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
                      </svg>
                      <p className="text-[10px] text-faint text-center">Drop a PDF, Word file or photo, or <span className="text-muted">browse</span></p>
                    </>
                  )}
                </label>
              )}

              {error && <p className="mt-2 text-[10px] text-danger">{error}</p>}
            </div>

            <div className="flex flex-col gap-2">
              <button onClick={onOpenMyWeek} className="w-full text-left rounded-lg border border-line hover:border-line-strong px-3 py-2 text-sm text-strong transition">
                My week
                <span className="block text-xs text-muted">Class, work and study times</span>
              </button>
              <button onClick={onOpenSettings} className="md:hidden w-full text-left rounded-lg border border-line px-3 py-2 text-sm text-strong">
                Study settings
              </button>
              <button onClick={onOpenAccount} className="w-full text-left rounded-lg border border-line hover:border-line-strong px-3 py-2 text-sm text-strong transition">
                Account
                <span className="block text-xs text-muted">{limits?.beta ? 'Colors, daily email, your data' : 'Colors, daily email, billing'}</span>
              </button>
            </div>

            <button onClick={onOpenFeedback} className="text-left text-sm text-muted hover:text-fg underline underline-offset-4 transition">
              Send feedback
            </button>

            {/* Vacation / Time Off */}
            <VacationSection vacations={vacations} onRefresh={onRefresh} />
          </>
        )}
      </div>
    </aside>
  )
}

function VacationSection({ vacations = [], onRefresh }) {
  const [adding, setAdding] = useState(false)
  const [label, setLabel] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [saving, setSaving] = useState(false)

  async function handleAdd() {
    if (!start || !end) return
    setSaving(true)
    await addVacation(label || 'Time Off', start, end)
    setLabel(''); setStart(''); setEnd('')
    setAdding(false)
    setSaving(false)
    onRefresh()
  }

  async function handleDelete(id) {
    await deleteVacation(id)
    onRefresh()
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-3">
        <p className="text-[9px] font-bold text-faint uppercase tracking-widest">Time Off</p>
        <button
          onClick={() => setAdding(a => !a)}
          className="text-[10px] text-muted hover:text-fg transition font-semibold"
        >{adding ? 'Cancel' : '+ Add'}</button>
      </div>

      {adding && (
        <div className="flex flex-col gap-2 mb-3">
          <input
            type="text"
            placeholder="Label (e.g. Spring Break)"
            value={label}
            onChange={e => setLabel(e.target.value)}
            className="w-full rounded-lg bg-raised border border-line text-xs text-fg px-2 py-1.5 placeholder-faint focus:outline-none focus:border-line-strong"
          />
          <div className="flex gap-1.5">
            <input
              type="date"
              value={start}
              onChange={e => setStart(e.target.value)}
              className="flex-1 rounded-lg bg-raised border border-line text-xs text-fg px-2 py-1.5 focus:outline-none focus:border-line-strong"
            />
            <input
              type="date"
              value={end}
              onChange={e => setEnd(e.target.value)}
              className="flex-1 rounded-lg bg-raised border border-line text-xs text-fg px-2 py-1.5 focus:outline-none focus:border-line-strong"
            />
          </div>
          <button
            onClick={handleAdd}
            disabled={!start || !end || saving}
            className="w-full rounded-lg bg-primary text-on-primary text-xs font-bold py-1.5 transition hover:opacity-90 disabled:opacity-40"
          >{saving ? 'Saving…' : 'Save'}</button>
        </div>
      )}

      {vacations.length === 0 && !adding && (
        <p className="text-xs text-faint italic">No time off added.</p>
      )}

      <ul className="space-y-1">
        {vacations.map(v => (
          <li key={v.id} className="group flex items-center justify-between rounded-lg px-2 py-1.5 hover:bg-hover transition">
            <div>
              <p className="text-xs text-strong">{v.label || 'Time Off'}</p>
              <p className="text-[10px] text-faint">{v.start_date} – {v.end_date}</p>
            </div>
            <button
              onClick={() => handleDelete(v.id)}
              className="text-faint hover:text-danger opacity-0 group-hover:opacity-100 transition text-[10px]"
            >✕</button>
          </li>
        ))}
      </ul>
    </div>
  )
}
