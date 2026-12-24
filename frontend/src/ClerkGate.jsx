import { useEffect } from 'react'
import { ClerkProvider, SignedIn, SignedOut, SignInButton, UserButton, useAuth, useClerk } from '@clerk/clerk-react'
import { setTokenGetter } from './api'
import AppInner from './AppInner'

export default function ClerkGate({ publishableKey }) {
  return (
    <ClerkProvider publishableKey={publishableKey}>
      <Gate />
    </ClerkProvider>
  )
}

function Gate() {
  const { getToken } = useAuth()
  const { signOut } = useClerk()

  useEffect(() => {
    setTokenGetter(getToken)
  }, [getToken])

  return (
    <>
      <SignedOut>
        <div className="min-h-screen bg-page flex items-center justify-center">
          <div className="text-center">
            <div className="w-10 h-10 rounded-lg bg-primary flex items-center justify-center text-on-primary font-bold text-lg mx-auto mb-4">S</div>
            <h1 className="text-fg text-xl font-bold mb-1">Syllabuddy</h1>
            <p className="text-muted text-sm mb-6">Your semester, organized.</p>
            <SignInButton mode="modal">
              <button className="rounded-lg bg-primary text-on-primary text-sm font-bold px-6 py-2.5 hover:opacity-90 transition">
                Sign in
              </button>
            </SignInButton>
          </div>
        </div>
      </SignedOut>
      <SignedIn>
        <AppInner UserButton={UserButton} signOut={() => signOut({ redirectUrl: '/' })} />
      </SignedIn>
    </>
  )
}
