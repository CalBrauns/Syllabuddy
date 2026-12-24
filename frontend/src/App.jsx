import { lazy, Suspense } from 'react'
import AppInner from './AppInner'

const KEY = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY
const ClerkGate = lazy(() => import('./ClerkGate'))

export default function App() {
  if (KEY) return <Suspense fallback={null}><ClerkGate publishableKey={KEY} /></Suspense>
  // On your own computer the app runs without logins (see DEV_MODE in the backend)
  if (import.meta.env.DEV) return <AppInner />
  throw new Error('VITE_CLERK_PUBLISHABLE_KEY is not set')
}
