import { useEffect, useState, useCallback } from 'react'
import dayjs from 'dayjs'
import isoWeek from 'dayjs/plugin/isoWeek'
import { SignedIn, SignedOut, SignInButton, UserButton, useAuth } from '@clerk/clerk-react'
import Sidebar from './components/Sidebar'
import Calendar from './components/Calendar'
import TodayPanel from './components/TodayPanel'
import AddTaskModal from './components/AddTaskModal'
import SettingsModal from './components/SettingsModal'
import { getClasses, getPlan, getLimits, toggleTask, setTokenGetter } from './api'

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
        <div className="min-h-screen bg-black flex items-center justify-center">
          <div className="text-center">
            <div className="w-10 h-10 rounded-lg bg-white flex items-center justify-center text-black font-bold text-lg mx-auto mb-4">S</div>
            <h1 className="text-white text-xl font-bold mb-1">Syllabuddy</h1>
            <p className="text-gray-500 text-sm mb-6">Your semester, organized.</p>
            <SignInButton mode="modal">
              <button className="rounded-lg bg-white text-black text-sm font-bold px-6 py-2.5 hover:bg-gray-200 transition">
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

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      const [cls, lim, p] = await Promise.all([
        getClasses(),
        getLimits(),
        getPlan(),
      ])
      setClasses(cls)
      setLimits(lim)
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
  } : null

  return (
    <div className="flex min-h-screen flex-col md:flex-row">

      {/* Mobile header */}
      <header className="md:hidden flex items-center justify-between px-4 py-3 border-b border-gray-900 bg-black sticky top-0 z-30">
        <div className="flex items-center gap-2">
          <div className="w-5 h-5 rounded bg-white flex items-center justify-center text-black font-bold text-[10px]">S</div>
          <span className="text-sm font-semibold text-white">Syllabuddy</span>
        </div>
        <button
          onClick={() => setMobileMenuOpen(true)}
          className="text-gray-500 hover:text-white p-1 transition"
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
          className="md:hidden fixed inset-0 z-40 bg-black/70"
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
        />
      </div>

      {showSettings && (
        <SettingsModal onClose={() => setShowSettings(false)} onRefresh={refresh} />
      )}

      {showAddTask && (
        <AddTaskModal
          classes={classes}
          onClose={() => setShowAddTask(false)}
          onRefresh={refresh}
        />
      )}

      <main className="flex-1 flex flex-col p-4 md:p-6 gap-4 min-w-0 overflow-x-hidden">
        {/* Desktop header */}
        <div className="hidden md:flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-white">Syllabuddy</h1>
            <p className="text-sm text-gray-600 mt-0.5">Your schedule and upcoming deadlines</p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setShowSettings(true)}
              title="Study settings"
              className="text-gray-600 hover:text-white border border-gray-800 hover:border-gray-600 rounded-lg p-2 transition"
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

        {filteredPlan && <TodayPanel plan={filteredPlan} onToggle={handleToggle} />}

        {filteredPlan && <StatsBar plan={filteredPlan} currentDate={currentDate} view={view} />}

        {loading ? (
          <div className="flex items-center justify-center flex-1">
            <div className="w-6 h-6 border border-gray-700 border-t-white rounded-full animate-spin" />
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
          />
        )}
      </main>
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
        { label: `Study this ${view}`, value: `${windowStudy.toFixed(1)}h` },
      ]

  return (
    <div className="flex flex-wrap gap-2">
      {stats.map(s => (
        <div key={s.label} className="bg-black border border-gray-900 rounded-lg px-3 py-2 flex items-center gap-2.5">
          <p className="text-base font-bold text-white">{s.value}</p>
          <p className="text-[10px] text-gray-600 uppercase tracking-widest font-semibold">{s.label}</p>
        </div>
      ))}
    </div>
  )
}
