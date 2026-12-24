import { useEffect } from 'react'

export const inputCls = 'w-full bg-black border border-gray-800 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 focus:outline-none focus:border-gray-500 transition'
export const labelCls = 'text-xs text-gray-400 font-medium block mb-1'
export const primaryCls = 'rounded-lg bg-white text-black text-sm font-bold px-4 py-2 hover:bg-gray-200 transition disabled:opacity-40'
export const secondaryCls = 'rounded-lg border border-gray-800 text-gray-300 text-sm px-4 py-2 hover:text-white hover:border-gray-600 transition disabled:opacity-40'

export default function Modal({ title, onClose, wide, children, footer }) {
  useEffect(() => {
    const onKey = e => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="fixed inset-0 z-50 flex items-end md:items-center justify-center bg-black/80" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`bg-gray-950 border border-gray-800 rounded-t-2xl md:rounded-2xl w-full ${wide ? 'md:max-w-3xl' : 'md:max-w-md'} max-h-[92vh] flex flex-col shadow-2xl`}
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 px-5 pt-5 pb-3">
          <h2 className="text-white font-bold text-lg leading-snug">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="text-gray-500 hover:text-white transition p-1">✕</button>
        </div>
        <div className="px-5 pb-5 overflow-y-auto">{children}</div>
        {footer && <div className="px-5 py-4 border-t border-gray-800 flex gap-2 justify-end">{footer}</div>}
      </div>
    </div>
  )
}
