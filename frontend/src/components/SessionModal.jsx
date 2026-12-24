import { useState } from 'react'
import dayjs from 'dayjs'
import Modal, { inputCls, labelCls, primaryCls, secondaryCls } from './Modal'
import { fmtDuration, fmtRange, fromInput, toInput } from '../time'

export default function SessionModal({ block, onClose, actions }) {
  const [date, setDate] = useState(block.date)
  const [time, setTime] = useState(toInput(block.start))
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')

  const today = dayjs().format('YYYY-MM-DD')
  const lastDay = dayjs(block.due_date).subtract(1, 'day').format('YYYY-MM-DD')
  const changed = date !== block.date || time !== toInput(block.start)
  const dateOk = date >= today && date <= lastDay

  async function run(action) {
    setWorking(true)
    setError('')
    try {
      await action()
      onClose()
    } catch (e) {
      setError(e.message)
      setWorking(false)
    }
  }

  return (
    <Modal title={block.focus || block.task_title} onClose={onClose}>
      <p className="text-sm text-gray-400">
        {block.focus ? `${block.task_title}, ` : ''}{block.class_name}
      </p>
      <p className="text-sm text-gray-200 mt-1">
        {dayjs(block.date).format('ddd, MMM D')}, {fmtRange(block)} ({fmtDuration(block.hours)})
      </p>
      <p className="text-sm text-gray-400 mt-1">Due {dayjs(block.due_date).format('ddd, MMM D')}</p>
      {error && <p role="alert" className="text-sm text-red-400 mt-3">{error}</p>}

      <button onClick={() => run(() => actions.toggle(block))} disabled={working} className={`${primaryCls} w-full mt-5`}>
        {block.done ? 'Mark as not done' : 'I finished this'}
      </button>

      {!block.done && (
        <>
          <div className="grid grid-cols-2 gap-3 mt-6">
            <label><span className={labelCls}>Move to</span>
              <input type="date" min={today} max={lastDay} value={date} onChange={e => setDate(e.target.value)}
                className={`${inputCls} [color-scheme:dark]`} /></label>
            <label><span className={labelCls}>Start time</span>
              <input type="time" step="900" value={time} onChange={e => setTime(e.target.value)}
                className={`${inputCls} [color-scheme:dark]`} /></label>
          </div>
          <button
            onClick={() => run(() => actions.move(block, date, fromInput(time)))}
            disabled={working || !changed || !dateOk || !time} className={`${secondaryCls} w-full mt-3`}
          >Move session</button>
          <button onClick={() => run(() => actions.skip(block))} disabled={working} className={`${secondaryCls} w-full mt-2`}>
            Can't do {block.date === today ? 'today' : 'this day'}, find another time
          </button>
          {block.id && (
            <button onClick={() => run(() => actions.reset(block))} disabled={working}
              className="w-full mt-3 text-sm text-gray-400 hover:text-white underline underline-offset-4">
              Let Syllabuddy pick the time
            </button>
          )}
        </>
      )}
    </Modal>
  )
}
