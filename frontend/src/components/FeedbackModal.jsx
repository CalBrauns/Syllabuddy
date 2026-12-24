import { useState } from 'react'
import Modal, { inputCls, labelCls, primaryCls, secondaryCls } from './Modal'
import { sendFeedback } from '../api'

export default function FeedbackModal({ screen, onClose }) {
  const [message, setMessage] = useState('')
  const [state, setState] = useState('writing')
  const [error, setError] = useState('')

  async function submit(e) {
    e.preventDefault()
    setState('sending')
    setError('')
    try {
      await sendFeedback(message.trim(), screen)
      setState('sent')
    } catch (e) {
      setError(e.message)
      setState('writing')
    }
  }

  if (state === 'sent') {
    return (
      <Modal title="Feedback sent" onClose={onClose}>
        <p role="status" className="text-sm text-muted">Thank you. We read every one.</p>
        <button autoFocus onClick={onClose} className={`${primaryCls} w-full mt-5`}>Back to my plan</button>
      </Modal>
    )
  }

  return (
    <Modal title="Send feedback" onClose={onClose}>
      <form onSubmit={submit}>
        <label>
          <span className={labelCls}>What's confusing, wrong or missing?</span>
          <textarea
            autoFocus rows={5} maxLength={4000} value={message} onChange={e => setMessage(e.target.value)}
            placeholder="It put my chemistry exam on the wrong day." className={`${inputCls} resize-none`}
          />
        </label>
        {error && <p role="alert" className="text-sm text-danger mt-2">{error}</p>}
        <div className="flex gap-2 mt-4">
          <button type="button" onClick={onClose} className={`${secondaryCls} flex-1`}>Cancel</button>
          <button disabled={!message.trim() || state === 'sending'} className={`${primaryCls} flex-1`}>
            {state === 'sending' ? 'Sending…' : 'Send feedback'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
