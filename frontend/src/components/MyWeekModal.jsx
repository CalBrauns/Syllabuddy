import { useEffect, useState } from 'react'
import Modal, { inputCls, labelCls, primaryCls, secondaryCls } from './Modal'
import { addBusy, deleteBusy, getSchedulerSettings, saveSchedulerSettings } from '../api'
import { fmtTime, fromInput, toInput } from '../time'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const PREFERRED = [['Morning', 9 * 60], ['Afternoon', 13 * 60], ['Evening', 18 * 60]]

const timeCls = `${inputCls} [color-scheme:dark]`

export default function MyWeekModal({ busy, onClose, onChanged }) {
  const [label, setLabel] = useState('')
  const [days, setDays] = useState([])
  const [start, setStart] = useState('09:00')
  const [end, setEnd] = useState('10:15')
  const [hours, setHours] = useState(null)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { getSchedulerSettings().then(setHours) }, [])

  async function run(action) {
    setWorking(true)
    setError('')
    try {
      await action()
      await onChanged()
    } catch (e) {
      setError(e.message)
    } finally {
      setWorking(false)
    }
  }

  const add = () => run(async () => {
    await addBusy({ label: label.trim() || 'Busy', days, start: fromInput(start), end: fromInput(end) })
    setLabel('')
    setDays([])
  })

  const setHour = (key, value) => run(async () => {
    const next = { ...hours, [key]: value }
    if (next.study_end <= next.study_start) throw new Error('Your study day has to end after it starts.')
    setHours(next)
    await saveSchedulerSettings({ [key]: value })
  })

  return (
    <Modal title="My week" onClose={onClose} footer={<button onClick={onClose} className={primaryCls}>Done</button>}>
      <p className="text-sm text-gray-400 mb-4">Add classes, work and practice. Study sessions are planned around them.</p>
      {error && <p role="alert" className="text-sm text-red-400 mb-3">{error}</p>}

      {busy.length > 0 && (
        <ul className="divide-y divide-gray-800 border-y border-gray-800 mb-5">
          {busy.map(b => (
            <li key={b.id} className="flex items-center justify-between gap-3 py-2.5">
              <div>
                <p className="text-sm text-gray-200">{b.label}</p>
                <p className="text-xs text-gray-400">
                  {b.days.map(d => DAYS[d]).join(', ')}, {fmtTime(b.start)} – {fmtTime(b.end)}
                </p>
              </div>
              <button
                onClick={() => run(() => deleteBusy(b.id))} disabled={working}
                aria-label={`Remove ${b.label}`} className="text-gray-500 hover:text-red-400 p-2"
              >✕</button>
            </li>
          ))}
        </ul>
      )}

      <label className="block mb-3">
        <span className={labelCls}>What is it?</span>
        <input value={label} onChange={e => setLabel(e.target.value)} placeholder="Biology lecture, work, practice" className={inputCls} />
      </label>
      <div className="flex gap-1 mb-3">
        {DAYS.map((d, i) => (
          <button
            key={d}
            aria-pressed={days.includes(i)}
            onClick={() => setDays(prev => prev.includes(i) ? prev.filter(x => x !== i) : [...prev, i])}
            className={`flex-1 rounded-lg border py-2 text-xs font-medium transition ${days.includes(i)
              ? 'bg-white text-black border-white' : 'border-gray-800 text-gray-400 hover:border-gray-600'}`}
          >{d}</button>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-3 mb-3">
        <label><span className={labelCls}>From</span>
          <input type="time" value={start} onChange={e => setStart(e.target.value)} className={timeCls} /></label>
        <label><span className={labelCls}>To</span>
          <input type="time" value={end} onChange={e => setEnd(e.target.value)} className={timeCls} /></label>
      </div>
      <button onClick={add} disabled={!days.length || !start || !end || working} className={`${secondaryCls} w-full`}>
        Add to my week
      </button>

      {hours && (
        <div className="mt-6 pt-5 border-t border-gray-800">
          <p className="text-sm font-semibold text-white mb-3">When do you like to study?</p>
          <div className="flex gap-1 mb-3">
            {PREFERRED.map(([name, mins]) => (
              <button
                key={name}
                aria-pressed={hours.preferred_start === mins}
                onClick={() => setHour('preferred_start', mins)}
                className={`flex-1 rounded-lg border py-2 text-sm transition ${hours.preferred_start === mins
                  ? 'bg-white text-black border-white' : 'border-gray-800 text-gray-400 hover:border-gray-600'}`}
              >{name}</button>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <label><span className={labelCls}>Never before</span>
              <input type="time" value={toInput(hours.study_start)} className={timeCls}
                onChange={e => e.target.value && setHour('study_start', fromInput(e.target.value))} /></label>
            <label><span className={labelCls}>Never after</span>
              <input type="time" value={toInput(hours.study_end)} className={timeCls}
                onChange={e => e.target.value && setHour('study_end', fromInput(e.target.value))} /></label>
          </div>
        </div>
      )}
    </Modal>
  )
}
