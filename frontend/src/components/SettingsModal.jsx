import { useState, useEffect } from 'react'
import { getSchedulerSettings, saveSchedulerSettings } from '../api'

const SPREAD_FIELDS = [
  { key: 'spread_exam',       label: 'Exam',       min: 1, max: 21 },
  { key: 'spread_project',    label: 'Project',    min: 1, max: 30 },
  { key: 'spread_assignment', label: 'Assignment', min: 1, max: 14 },
  { key: 'spread_quiz',       label: 'Quiz',       min: 1, max: 7  },
  { key: 'spread_reading',    label: 'Reading',    min: 1, max: 7  },
  { key: 'spread_other',      label: 'Other',      min: 1, max: 7  },
]

export default function SettingsModal({ onClose, onRefresh }) {
  const [settings, setSettings] = useState(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    getSchedulerSettings().then(setSettings)
  }, [])

  function set(key, value) {
    setSettings(prev => ({ ...prev, [key]: value }))
  }

  async function handleSave() {
    setSaving(true)
    await saveSchedulerSettings(settings)
    setSaving(false)
    onRefresh()
    onClose()
  }

  if (!settings) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/70" onClick={onClose} />
      <div className="relative bg-black border border-gray-800 rounded-2xl p-6 w-full max-w-md mx-4 shadow-2xl">

        <div className="flex items-center justify-between mb-6">
          <h2 className="text-white font-bold text-base">Study Settings</h2>
          <button onClick={onClose} className="text-gray-600 hover:text-white transition text-sm">✕</button>
        </div>

        {/* Daily cap */}
        <div className="mb-6">
          <p className="text-[9px] font-bold text-gray-600 uppercase tracking-widest mb-3">Daily Study Cap</p>
          <div className="flex items-center gap-3">
            <input
              type="range"
              min={0.5} max={8} step={0.5}
              value={settings.daily_cap}
              onChange={e => set('daily_cap', parseFloat(e.target.value))}
              className="flex-1 accent-white"
            />
            <span className="text-white font-bold text-sm w-12 text-right">{settings.daily_cap}h/day</span>
          </div>
        </div>

        {/* Spread days */}
        <div>
          <p className="text-[9px] font-bold text-gray-600 uppercase tracking-widest mb-3">Study Spread (days before due)</p>
          <div className="space-y-3">
            {SPREAD_FIELDS.map(({ key, label, min, max }) => (
              <div key={key} className="flex items-center gap-3">
                <span className="text-xs text-gray-400 w-20 shrink-0">{label}</span>
                <input
                  type="range"
                  min={min} max={max} step={1}
                  value={settings[key]}
                  onChange={e => set(key, parseInt(e.target.value))}
                  className="flex-1 accent-white"
                />
                <span className="text-white font-semibold text-xs w-12 text-right">{settings[key]}d</span>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-6 flex gap-2">
          <button
            onClick={onClose}
            className="flex-1 rounded-lg border border-gray-800 text-gray-400 text-sm py-2 hover:text-white hover:border-gray-600 transition"
          >Cancel</button>
          <button
            onClick={handleSave}
            disabled={saving}
            className="flex-1 rounded-lg bg-white text-black text-sm font-bold py-2 hover:bg-gray-200 transition disabled:opacity-50"
          >{saving ? 'Saving…' : 'Save & Recalculate'}</button>
        </div>
      </div>
    </div>
  )
}
