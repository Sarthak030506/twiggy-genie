import type { ReactNode } from 'react'
import { Link, NavLink } from 'react-router'
import { logOut } from '../api.ts'

const PAGES = [
  { path: '/', name: 'Chat' },
  { path: '/chats', name: 'Your chats' },
  { path: '/profile', name: 'Profile' },
  { path: '/connect', name: 'Connect an assistant' },
]

/** The top of every page after login. `children` are the page's own buttons. */
export default function Header({ children }: { children?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-center gap-x-6 border-b border-line px-4 py-2">
      <Link to="/" className="wordmark flex min-h-11 items-center text-xl">
        Twiggy Genie
      </Link>
      <div className="ml-auto flex items-center gap-3 md:order-last">
        {children}
        <button
          type="button"
          className="min-h-11 font-semibold hover:text-brinjal"
          onClick={() => void logOut()}
        >
          Log out
        </button>
      </div>
      {/* Its own line on a phone. */}
      <nav aria-label="Pages" className="flex w-full flex-wrap gap-x-2.5 whitespace-nowrap sm:gap-x-5 md:w-auto">
        {PAGES.map(({ path, name }) => (
          // NavLink marks the current page with aria-current. `end` stops "/" matching every page.
          <NavLink
            key={path}
            to={path}
            end
            className="flex min-h-11 items-center underline-offset-4 hover:underline aria-[current=page]:font-semibold aria-[current=page]:text-brinjal"
          >
            {name}
          </NavLink>
        ))}
      </nav>
    </header>
  )
}
