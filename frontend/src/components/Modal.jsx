import { useEffect } from 'react'

export const inputCls = 'w-full bg-surface border border-line rounded-lg px-3 py-2 text-sm text-fg placeholder-faint focus:outline-none focus:border-line-strong transition'
export const labelCls = 'text-xs text-muted font-medium block mb-1'
export const primaryCls = 'rounded-lg bg-primary text-on-primary text-sm font-bold px-4 py-2 hover:opacity-90 transition disabled:opacity-40'
export const secondaryCls = 'rounded-lg border border-line text-strong text-sm px-4 py-2 hover:text-fg hover:border-line-strong transition disabled:opacity-40'

export default function Modal({ title, onClose, wide, children, footer }) {
  useEffect(() => {
    const onKey = e => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="fixed inset-0 z-50 flex items-end md:items-center justify-center bg-overlay" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`bg-raised border border-line rounded-t-2xl md:rounded-2xl w-full ${wide ? 'md:max-w-3xl' : 'md:max-w-md'} max-h-[92vh] flex flex-col shadow-2xl`}
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 px-5 pt-5 pb-3">
          <h2 className="text-fg font-bold text-lg leading-snug">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="text-muted hover:text-fg transition p-1">✕</button>
        </div>
        <div className="px-5 pb-5 overflow-y-auto">{children}</div>
        {footer && <div className="px-5 py-4 border-t border-line flex gap-2 justify-end">{footer}</div>}
      </div>
    </div>
  )
}
