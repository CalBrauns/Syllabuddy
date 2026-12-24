import { useEffect, useState } from 'react'
import { useClerk } from '@clerk/clerk-react'
import Modal, { inputCls, labelCls, primaryCls, secondaryCls } from './Modal'
import { deleteAccount, exportAccount, getReminders, openBilling, saveReminders, stopReminders } from '../api'
import { fmtTime } from '../time'

export default function AccountModal({ premium, onClose }) {
  const { signOut } = useClerk()
  const [reminders, setReminders] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [typed, setTyped] = useState('')
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { getReminders().then(setReminders).catch(e => setError(e.message)) }, [])

  async function run(action) {
    setWorking(true)
    setError('')
    try {
      await action()
    } catch (e) {
      setError(e.message)
    } finally {
      setWorking(false)
    }
  }

  const download = () => run(async () => {
    const blob = new Blob([JSON.stringify(await exportAccount(), null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    Object.assign(document.createElement('a'), { href: url, download: 'syllabuddy-data.json' }).click()
    URL.revokeObjectURL(url)
  })

  const remove = () => run(async () => {
    await deleteAccount()
    await signOut({ redirectUrl: '/' })
  })

  if (deleting) {
    return (
      <Modal title="Delete your account?" onClose={onClose}>
        <p className="text-sm text-gray-300">
          This deletes your classes, study plan and login{premium ? ', and cancels your subscription right away' : ''}. It can't be undone.
        </p>
        <label className="block mt-5">
          <span className={labelCls}>Type DELETE to confirm</span>
          <input value={typed} onChange={e => setTyped(e.target.value)} autoComplete="off" className={inputCls} />
        </label>
        {error && <p role="alert" className="text-sm text-red-400 mt-3">{error}</p>}
        <div className="flex gap-2 mt-5">
          <button onClick={() => { setDeleting(false); setTyped(''); setError('') }} disabled={working} className={`${secondaryCls} flex-1`}>Keep my account</button>
          <button
            onClick={remove} disabled={working || typed.trim().toUpperCase() !== 'DELETE'}
            className="flex-1 rounded-lg bg-red-600 text-white text-sm font-bold px-4 py-2 hover:bg-red-500 transition disabled:opacity-40"
          >{working ? 'Deleting…' : 'Delete account'}</button>
        </div>
      </Modal>
    )
  }

  return (
    <Modal title="Account" onClose={onClose}>
      {error && <p role="alert" className="text-sm text-red-400 mb-3">{error}</p>}

      <section>
        <h3 className="text-sm font-semibold text-white">Daily study email</h3>
        {!reminders ? (
          <p className="text-sm text-gray-400 mt-1">Loading…</p>
        ) : !reminders.available ? (
          <p className="text-sm text-gray-400 mt-1">Coming soon.</p>
        ) : (
          <>
            <p className="text-sm text-gray-400 mt-1">
              {reminders.on ? `Sent to ${reminders.email} on days you have something to do.` : "Get the day's sessions and what's due tomorrow."}
            </p>
            <div className="flex items-end gap-2 mt-3">
              <label className="flex-1">
                <span className={labelCls}>Send it around</span>
                <select
                  value={reminders.hour} disabled={working} className={inputCls}
                  onChange={e => {
                    const hour = Number(e.target.value)
                    if (!reminders.on) return setReminders({ ...reminders, hour })
                    run(async () => setReminders(await saveReminders(hour)))
                  }}
                >
                  {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{fmtTime(h * 60)}</option>)}
                </select>
              </label>
              <button
                disabled={working}
                onClick={() => run(async () => setReminders(await (reminders.on ? stopReminders() : saveReminders(reminders.hour))))}
                className={reminders.on ? secondaryCls : primaryCls}
              >{reminders.on ? 'Turn off' : 'Turn on'}</button>
            </div>
          </>
        )}
      </section>

      {premium && (
        <section className="mt-6 pt-5 border-t border-gray-800">
          <h3 className="text-sm font-semibold text-white">Subscription</h3>
          <button onClick={() => run(openBilling)} disabled={working} className={`${secondaryCls} w-full mt-3`}>Change card or cancel</button>
        </section>
      )}

      <section className="mt-6 pt-5 border-t border-gray-800">
        <h3 className="text-sm font-semibold text-white">Your data</h3>
        <button onClick={download} disabled={working} className={`${secondaryCls} w-full mt-3`}>Download my data</button>
        <button onClick={() => setDeleting(true)} className="w-full mt-3 text-sm text-red-400 hover:text-red-300 underline underline-offset-4">
          Delete my account
        </button>
      </section>
    </Modal>
  )
}
