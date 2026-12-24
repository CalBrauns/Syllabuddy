import { useEffect, useState, useCallback } from 'react'
import dayjs from 'dayjs'
import isoWeek from 'dayjs/plugin/isoWeek'
import { SignedIn, SignedOut, SignInButton, UserButton, useAuth } from '@clerk/clerk-react'
import Sidebar from './components/Sidebar'
import Calendar from './components/Calendar'
import TodayPanel from './components/TodayPanel'
import AddTaskModal from './components/AddTaskModal'
import SettingsModal from './components/SettingsModal'
import ReviewModal from './components/ReviewModal'
import MyWeekModal from './components/MyWeekModal'
import SessionModal from './components/SessionModal'
import FeedbackModal from './components/FeedbackModal'
import AccountModal from './components/AccountModal'
import TestProgress from './components/TestProgress'
import { getClasses, getPlan, getLimits, toggleTask, setSessionDone, moveSession, skipDay, resetSession, saveTheme, setTokenGetter } from './api'
import { blockKey } from './time'
import { applyTheme, savedTheme } from './themes'

dayjs.extend(isoWeek)

function thisMonday() {
  return dayjs().startOf('isoWeek').format('YYYY-MM-DD')
}

export default function App() {
  const { getToken } = useAuth()

  useEffect(() => {
    setTokenGetter(getToken)
  }, [getToken])

  return (
    <>
      <SignedOut>
        <div className="min-h-screen bg-page flex items-center justify-center">
          <div className="text-center">
            <div className="w-10 h-10 rounded-lg bg-primary flex items-center justify-center text-on-primary font-bold text-lg mx-auto mb-4">S</div>
            <h1 className="text-fg text-xl font-bold mb-1">Syllabuddy</h1>
            <p className="text-muted text-sm mb-6">Your semester, organized.</p>
            <SignInButton mode="modal">
              <button className="rounded-lg bg-primary text-on-primary text-sm font-bold px-6 py-2.5 hover:opacity-90 transition">
                Sign in
              </button>
            </SignInButton>
          </div>
        </div>
      </SignedOut>
      <SignedIn>
        <AppInner />
      </SignedIn>
    </>
  )
}

function AppInner() {
  const [classes, setClasses] = useState([])
  const [limits, setLimits] = useState(null)
  const [plan, setPlan] = useState(null)
  const [vacations, setVacations] = useState([])
  const [loading, setLoading] = useState(true)
  const [view, setView] = useState('week')
  const [currentDate, setCurrentDate] = useState(thisMonday)
  const [visibleClasses, setVisibleClasses] = useState(new Set())
  const [showAddTask, setShowAddTask] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  const [showMyWeek, setShowMyWeek] = useState(false)
  const [draft, setDraft] = useState(null)
  const [editTask, setEditTask] = useState(null)
  const [showAccount, setShowAccount] = useState(false)
  const [showFeedback, setShowFeedback] = useState(false)
  const [openBlock, setOpenBlock] = useState(null)
  const [error, setError] = useState('')
  const [theme, setTheme] = useState(savedTheme)

  const refresh = useCallback(async ({ quiet = false } = {}) => {
    if (!quiet) setLoading(true)
    try {
      const [cls, lim, p] = await Promise.all([
        getClasses(),
        getLimits(),
        getPlan(),
      ])
      setClasses(cls)
      setLimits(lim)
      if (lim.theme) {
        applyTheme(lim.theme)
        setTheme(lim.theme)
      }
      setPlan(p)
      setVacations(p.vacations ?? [])
      setVisibleClasses(prev => {
        const allIds = new Set(cls.map(c => c.id))
        if (prev.size === 0) return allIds
        const next = new Set([...prev].filter(id => allIds.has(id)))
        for (const id of allIds) { if (!prev.has(id)) next.add(id) }
        return next
      })
    } finally {
      setLoading(false)
    }
  }, [])

  function toggleClass(id) {
    setVisibleClasses(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function handleToggle(id) {
    setPlan(prev => {
      if (!prev) return prev
      const tasks = prev.tasks.map(t => t.id === id ? { ...t, hidden: t.hidden ? 0 : 1 } : t)
      const hiddenIds = new Set(tasks.filter(t => t.hidden).map(t => t.id))
      const blocks = prev.blocks.map(b => ({ ...b, hidden: hiddenIds.has(b.task_id) ? 1 : 0 }))
      return { ...prev, tasks, blocks }
    })
    toggleTask(id)
  }

  function chooseTheme(id) {
    applyTheme(id)
    setTheme(id)
    saveTheme(id).catch(e => setError(e.message))
  }

  // Save a change to a session, then re-plan around it
  async function change(action) {
    await action()
    await refresh({ quiet: true })
  }

  async function handleToggleBlock(block) {
    const key = blockKey(block)
    const mark = done => setPlan(prev => prev && {
      ...prev, blocks: prev.blocks.map(b => blockKey(b) === key ? { ...b, done } : b),
    })
    mark(!block.done)
    try {
      await change(() => setSessionDone(block, !block.done))
    } catch (e) {
      mark(block.done)
      setError(e.message)
    }
  }

  useEffect(() => {
    refresh()
    // Clean up Stripe redirect params without reloading
    const params = new URLSearchParams(window.location.search)
    if (params.has('upgraded')) {
      window.history.replaceState({}, '', '/')
    }
  }, [refresh])

  function navigate(direction) {
    if (direction === 0) {
      setCurrentDate(view === 'week' ? thisMonday() : dayjs().startOf('month').format('YYYY-MM-DD'))
      return
    }
    setCurrentDate(prev => {
      const d = dayjs(prev)
      if (view === 'week') return d.add(direction * 7, 'day').format('YYYY-MM-DD')
      return d.add(direction, 'month').startOf('month').format('YYYY-MM-DD')
    })
  }

  function handleViewChange(v) {
    setView(v)
    if (v === 'month') {
      setCurrentDate(dayjs(currentDate).startOf('month').format('YYYY-MM-DD'))
    } else {
      setCurrentDate(dayjs(currentDate).startOf('isoWeek').format('YYYY-MM-DD'))
    }
  }

  const filteredPlan = plan ? {
    ...plan,
    tasks: plan.tasks?.filter(t => visibleClasses.has(t.class_id)) ?? [],
    blocks: plan.blocks?.filter(b => visibleClasses.has(b.class_id)) ?? [],
    shortfalls: plan.shortfalls?.filter(s => visibleClasses.has(s.class_id)) ?? [],
  } : null

  return (
    <div className="flex min-h-screen flex-col md:flex-row">

      {/* Mobile header */}
      <header className="md:hidden flex items-center justify-between px-4 py-3 border-b border-line bg-surface sticky top-0 z-30">
        <div className="flex items-center gap-2">
          <div className="w-5 h-5 rounded bg-primary flex items-center justify-center text-on-primary font-bold text-[10px]">S</div>
          <span className="text-sm font-semibold text-fg">Syllabuddy</span>
        </div>
        <div className="ml-auto mr-3 flex"><UserButton afterSignOutUrl="/" /></div>
        <button
          onClick={() => setMobileMenuOpen(true)}
          className="text-muted hover:text-fg p-1 transition"
          aria-label="Open menu"
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25h16.5" />
          </svg>
        </button>
      </header>

      {/* Mobile backdrop */}
      {mobileMenuOpen && (
        <div
          className="md:hidden fixed inset-0 z-40 bg-overlay"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      {/* Sidebar — drawer on mobile, static on desktop */}
      <div className={`
        fixed md:relative inset-y-0 left-0 z-50 md:z-auto
        transition-transform duration-200 md:transform-none md:translate-x-0
        ${mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'}
      `}>
        <Sidebar
          classes={classes}
          limits={limits}
          visibleClasses={visibleClasses}
          onToggleClass={toggleClass}
          onRefresh={refresh}
          vacations={vacations}
          onAddTask={() => { setShowAddTask(true); setMobileMenuOpen(false) }}
          onMobileClose={() => setMobileMenuOpen(false)}
          onDraft={d => { setDraft(d); setMobileMenuOpen(false) }}
          onOpenMyWeek={() => { setShowMyWeek(true); setMobileMenuOpen(false) }}
          onOpenFeedback={() => { setShowFeedback(true); setMobileMenuOpen(false) }}
          onOpenAccount={() => { setShowAccount(true); setMobileMenuOpen(false) }}
          onOpenSettings={() => { setShowSettings(true); setMobileMenuOpen(false) }}
        />
      </div>

      {draft && (
        <ReviewModal draft={draft} onClose={() => setDraft(null)} onSaved={() => { setDraft(null); refresh() }} />
      )}

      {showMyWeek && (
        <MyWeekModal busy={plan?.busy ?? []} onClose={() => setShowMyWeek(false)} onChanged={() => refresh({ quiet: true })} />
      )}

      {openBlock && (
        <SessionModal
          block={openBlock}
          onClose={() => setOpenBlock(null)}
          actions={{
            toggle: b => change(() => setSessionDone(b, !b.done)),
            move: (...args) => change(() => moveSession(...args)),
            skip: b => change(() => skipDay(b)),
            reset: b => change(() => resetSession(b)),
          }}
        />
      )}

      {showSettings && (
        <SettingsModal onClose={() => setShowSettings(false)} onRefresh={refresh} />
      )}

      {showFeedback && <FeedbackModal screen={`${view}, ${window.innerWidth < 768 ? 'phone' : 'computer'}`} onClose={() => setShowFeedback(false)} />}

      {showAccount && <AccountModal premium={limits?.premium ?? false} theme={theme} onTheme={chooseTheme} onClose={() => setShowAccount(false)} />}

      {(showAddTask || editTask) && (
        <AddTaskModal
          classes={classes}
          task={editTask}
          onClose={() => { setShowAddTask(false); setEditTask(null) }}
          onRefresh={refresh}
        />
      )}

      <main className="flex-1 flex flex-col p-4 md:p-6 gap-4 min-w-0 overflow-x-hidden">
        {/* Desktop header */}
        <div className="hidden md:flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-fg">Syllabuddy</h1>
            <p className="text-sm text-faint mt-0.5">Your schedule and upcoming deadlines</p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setShowSettings(true)}
              title="Study settings"
              className="text-faint hover:text-fg bg-surface border border-line hover:border-line-strong rounded-lg p-2 transition"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                  d="M9.594 3.94c.09-.542.56-.94 1.11-.94h2.593c.55 0 1.02.398 1.11.94l.213 1.281c.063.374.313.686.645.87.074.04.147.083.22.127.325.196.72.257 1.075.124l1.217-.456a1.125 1.125 0 011.37.49l1.296 2.247a1.125 1.125 0 01-.26 1.431l-1.003.827c-.293.241-.438.613-.43.992a7.723 7.723 0 010 .255c-.008.378.137.75.43.991l1.004.827c.424.35.534.955.26 1.43l-1.298 2.247a1.125 1.125 0 01-1.369.491l-1.217-.456c-.355-.133-.75-.072-1.076.124a6.47 6.47 0 01-.22.128c-.331.183-.581.495-.644.869l-.213 1.281c-.09.543-.56.94-1.11.94h-2.594c-.55 0-1.019-.398-1.11-.94l-.213-1.281c-.062-.374-.312-.686-.644-.87a6.52 6.52 0 01-.22-.127c-.325-.196-.72-.257-1.076-.124l-1.217.456a1.125 1.125 0 01-1.369-.49l-1.297-2.247a1.125 1.125 0 01.26-1.431l1.004-.827c.292-.24.437-.613.43-.991a6.932 6.932 0 010-.255c.007-.38-.138-.751-.43-.992l-1.004-.827a1.125 1.125 0 01-.26-1.43l1.297-2.247a1.125 1.125 0 011.37-.491l1.216.456c.356.133.751.072 1.076-.124.072-.044.146-.086.22-.128.332-.183.582-.495.644-.869l.214-1.28z" />
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>
            </button>
            <UserButton afterSignOutUrl="/" />
          </div>
        </div>

        {filteredPlan && <TodayPanel plan={filteredPlan} onToggle={handleToggle} onToggleBlock={handleToggleBlock} onOpenBlock={setOpenBlock} />}

        {filteredPlan && <ShortfallNotice shortfalls={filteredPlan.shortfalls} />}

        {error && (
          <p role="alert" className="flex justify-between gap-3 rounded-xl border border-danger/30 bg-surface px-5 py-3 text-sm text-danger">
            {error}
            <button onClick={() => setError('')} aria-label="Dismiss">✕</button>
          </p>
        )}

        {filteredPlan && classes.length > 0 && filteredPlan.busy.length === 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface px-5 py-4">
            <p className="text-sm text-strong">Add your class and work times so study sessions don't land on top of them.</p>
            <button onClick={() => setShowMyWeek(true)} className="rounded-lg bg-primary text-on-primary text-sm font-bold px-4 py-2 hover:opacity-90">Set up my week</button>
          </div>
        )}

        {filteredPlan && <TestProgress plan={filteredPlan} onRefresh={() => refresh({ quiet: true })} onEditTask={setEditTask} />}

        {filteredPlan && <StatsBar plan={filteredPlan} currentDate={currentDate} view={view} />}

        {loading ? (
          <div className="flex items-center justify-center flex-1">
            <div className="w-6 h-6 border border-line-strong border-t-fg rounded-full animate-spin" />
          </div>
        ) : (
          <Calendar
            view={view}
            onViewChange={handleViewChange}
            currentDate={currentDate}
            onNavigate={navigate}
            plan={filteredPlan}
            onRefresh={refresh}
            onToggle={handleToggle}
            onToggleBlock={handleToggleBlock}
            onOpenBlock={setOpenBlock}
            onEditTask={setEditTask}
            onMoveBlock={(...args) => change(() => moveSession(...args)).catch(e => setError(e.message))}
          />
        )}
      </main>
    </div>
  )
}

function ShortfallNotice({ shortfalls }) {
  if (!shortfalls?.length) return null
  return (
    <div className="rounded-xl border border-warn/40 bg-surface px-5 py-4">
      <p className="text-sm font-semibold text-strong">Some study time doesn't fit yet</p>
      <ul className="mt-2 space-y-1">
        {shortfalls.map(s => (
          <li key={s.task_id} className="text-sm text-muted">
            {s.task_title}{s.class_name ? ` (${s.class_name})` : ''}: {s.hours}h more needed before {dayjs(s.due_date).format('ddd, MMM D')}
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted mt-2">
        Check off sessions you've finished, raise your daily study cap, or lower the task's hours.
      </p>
    </div>
  )
}

function StatsBar({ plan, currentDate, view }) {
  const today = dayjs().format('YYYY-MM-DD')
  const upcoming = plan.tasks?.filter(t => t.due_date >= today && !t.hidden) ?? []

  const windowStart = currentDate
  const windowEnd = view === 'week'
    ? dayjs(currentDate).add(6, 'day').format('YYYY-MM-DD')
    : dayjs(currentDate).endOf('month').format('YYYY-MM-DD')

  const windowTasks = plan.tasks?.filter(t => !t.hidden && t.due_date >= windowStart && t.due_date <= windowEnd) ?? []
  const windowStudy = plan.blocks
    ?.filter(b => b.date >= windowStart && b.date <= windowEnd)
    .reduce((s, b) => s + b.hours, 0) ?? 0

  const stats = view === 'semester'
    ? [{ label: 'Upcoming', value: upcoming.length }]
    : [
        { label: 'Upcoming', value: upcoming.length },
        { label: `Due this ${view}`, value: windowTasks.length },
        { label: `Study this ${view}`, value: `${windowStudy}h` },
      ]

  return (
    <div className="flex flex-wrap gap-2">
      {stats.map(s => (
        <div key={s.label} className="bg-surface border border-line rounded-lg px-3 py-2 flex items-center gap-2.5">
          <p className="text-base font-bold text-fg">{s.value}</p>
          <p className="text-[10px] text-faint uppercase tracking-widest font-semibold">{s.label}</p>
        </div>
      ))}
    </div>
  )
}
