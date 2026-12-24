import { useEffect, useState } from 'react'
import { useClerk } from '@clerk/clerk-react'
import Modal, { inputCls, labelCls, primaryCls, secondaryCls } from './Modal'
import { deleteAccount, exportAccount, getReminders, openBilling, saveReminders, stopReminders } from '../api'
import { fmtTime } from '../time'
import { THEMES } from '../themes'

export default function AccountModal({ premium, theme, onTheme, onClose }) {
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
        <p className="text-sm text-strong">
          This deletes your classes, study plan and login{premium ? ', and cancels your subscription right away' : ''}. It can't be undone.
        </p>
        <label className="block mt-5">
          <span className={labelCls}>Type DELETE to confirm</span>
          <input value={typed} onChange={e => setTyped(e.target.value)} autoComplete="off" className={inputCls} />
        </label>
        {error && <p role="alert" className="text-sm text-danger mt-3">{error}</p>}
        <div className="flex gap-2 mt-5">
          <button onClick={() => { setDeleting(false); setTyped(''); setError('') }} disabled={working} className={`${secondaryCls} flex-1`}>Keep my account</button>
          <button
            onClick={remove} disabled={working || typed.trim().toUpperCase() !== 'DELETE'}
            className="flex-1 rounded-lg bg-danger text-surface text-sm font-bold px-4 py-2 hover:opacity-90 transition disabled:opacity-40"
          >{working ? 'Deleting…' : 'Delete account'}</button>
        </div>
      </Modal>
    )
  }

  return (
    <Modal title="Account" onClose={onClose}>
      {error && <p role="alert" className="text-sm text-danger mb-3">{error}</p>}

      <section>
        <h3 className="text-sm font-semibold text-fg">Colors</h3>
        <div role="radiogroup" aria-label="Colors" className="grid grid-cols-2 gap-2 mt-3">
          {Object.entries(THEMES).map(([id, t]) => (
            <button
              key={id} role="radio" aria-checked={theme === id} onClick={() => onTheme(id)}
              className={`flex items-center gap-2.5 rounded-lg border p-2 text-left text-sm text-strong transition ${theme === id
                ? 'border-primary ring-1 ring-primary' : 'border-line hover:border-line-strong'}`}
            >
              <span aria-hidden="true" className="grid place-items-center w-9 h-9 shrink-0 rounded-md border border-line-strong/50" style={{ background: t.page }}>
                <span className="w-4 h-4 rounded-full" style={{ background: t.primary }} />
              </span>
              {t.name}
            </button>
          ))}
        </div>
      </section>

      <section className="mt-6 pt-5 border-t border-line">
        <h3 className="text-sm font-semibold text-fg">Daily study email</h3>
        {!reminders ? (
          <p className="text-sm text-muted mt-1">Loading…</p>
        ) : !reminders.available ? (
          <p className="text-sm text-muted mt-1">Coming soon.</p>
        ) : (
          <>
            <p className="text-sm text-muted mt-1">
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
        <section className="mt-6 pt-5 border-t border-line">
          <h3 className="text-sm font-semibold text-fg">Subscription</h3>
          <button onClick={() => run(openBilling)} disabled={working} className={`${secondaryCls} w-full mt-3`}>Change card or cancel</button>
        </section>
      )}

      <section className="mt-6 pt-5 border-t border-line">
        <h3 className="text-sm font-semibold text-fg">Your data</h3>
        <button onClick={download} disabled={working} className={`${secondaryCls} w-full mt-3`}>Download my data</button>
        <button onClick={() => setDeleting(true)} className="w-full mt-3 text-sm text-danger hover:text-danger underline underline-offset-4">
          Delete my account
        </button>
      </section>
    </Modal>
  )
}
