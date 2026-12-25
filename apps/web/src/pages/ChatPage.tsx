import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { errorText, getProfile, isTrial, logOut } from '../api.ts'
import type { Profile } from '../types.ts'
import { describeProfile } from '../words.ts'

export default function ChatPage() {
  const navigate = useNavigate()
  const [profile, setProfile] = useState<Profile | null>(null)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    let left = false // an answer that comes after the page was left is ignored
    getProfile().then(
      (loaded) => !left && setProfile(loaded),
      (error) => !left && setNotice(errorText(error)),
    )
    return () => {
      left = true
    }
  }, [])

  async function handleLogOut() {
    await logOut()
    navigate('/login')
  }

  return (
    <main className="mx-auto max-w-3xl px-4 py-6">
      <header className="flex items-center justify-between gap-4">
        <h1 className="wordmark text-xl">Twiggy Genie</h1>
        <button type="button" className="button-quiet" onClick={handleLogOut}>
          Log out
        </button>
      </header>
      <p className="mt-4">{profile ? describeProfile(profile) : 'Loading your Profile…'}</p>
      {isTrial() && (
        <p className="mt-1 text-sm text-ink-soft">
          This is a trial.{' '}
          <Link to="/signup" className="text-link">
            Sign up
          </Link>{' '}
          to use your own address and Diet.
        </p>
      )}
      <p role="alert" className={notice ? 'notice mt-4' : ''}>
        {notice}
      </p>
    </main>
  )
}
