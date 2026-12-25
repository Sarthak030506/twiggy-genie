import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { errorText, listConversations, saveConversationId } from '../api.ts'
import Header from '../components/Header.tsx'
import { dayAndTime } from '../format.ts'
import type { ConversationSummary } from '../types.ts'

export default function ChatsPage() {
  const [chats, setChats] = useState<ConversationSummary[] | null>(null) // null until loaded
  const [notice, setNotice] = useState('')
  const navigate = useNavigate()

  useEffect(() => {
    let left = false // an answer that comes after the page was left is ignored
    listConversations().then(
      (loaded) => !left && setChats(loaded),
      (error) => !left && setNotice(errorText(error)),
    )
    return () => {
      left = true
    }
  }, [])

  async function handleRetry() {
    setNotice('')
    try {
      setChats(await listConversations())
    } catch (error) {
      setNotice(errorText(error))
    }
  }

  /** The chat page loads the saved Conversation. If a Turn is running, it waits for that first. */
  function handleOpen(id: string) {
    saveConversationId(id)
    void navigate('/')
  }

  return (
    <>
      <Header />
      <main className="mx-auto max-w-xl px-4 py-8">
        <h1 className="text-3xl font-bold">Your chats</h1>
        <p className="mt-1 text-ink-soft">
          Open one to read it again or to go on with it. Your Cart stays as it is now.
        </p>
        {!chats && !notice && <p className="mt-8">Loading…</p>}
        <p role="alert" className={notice ? 'notice mt-8' : ''}>
          {notice}
        </p>
        {notice && (
          <button type="button" className="button-quiet mt-3" onClick={() => void handleRetry()}>
            Load your chats again
          </button>
        )}
        {chats?.length === 0 && (
          <p className="mt-8">
            You have no chats yet.{' '}
            <Link to="/" className="text-link">
              Ask Genie for something to eat
            </Link>
          </p>
        )}
        {chats && chats.length > 0 && (
          <ul className="mt-8 divide-y divide-line border-y border-line">
            {chats.map((chat) => (
              <li key={chat.conversation_id}>
                <button
                  type="button"
                  className="w-full px-3 py-3 text-left transition-colors duration-150 hover:bg-shade active:bg-shade"
                  onClick={() => handleOpen(chat.conversation_id)}
                >
                  <span className="block truncate font-semibold">{chat.first_message}</span>
                  <span className="block text-sm text-ink-soft tabular-nums">
                    {dayAndTime(chat.last_message_at, new Date())}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </main>
    </>
  )
}
