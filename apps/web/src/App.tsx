import type { ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { getToken } from './api.ts'
import ChatPage from './pages/ChatPage.tsx'
import ChatsPage from './pages/ChatsPage.tsx'
import ConnectPage from './pages/ConnectPage.tsx'
import LoginPage from './pages/LoginPage.tsx'
import ProfilePage from './pages/ProfilePage.tsx'
import SignupPage from './pages/SignupPage.tsx'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route
          path="/"
          element={
            <LoggedIn>
              <ChatPage />
            </LoggedIn>
          }
        />
        <Route
          path="/chats"
          element={
            <LoggedIn>
              <ChatsPage />
            </LoggedIn>
          }
        />
        <Route
          path="/profile"
          element={
            <LoggedIn>
              <ProfilePage />
            </LoggedIn>
          }
        />
        <Route
          path="/connect"
          element={
            <LoggedIn>
              <ConnectPage />
            </LoggedIn>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

/** Shows a page only to someone with a Bearer Token. The server checks the token itself. */
function LoggedIn({ children }: { children: ReactNode }) {
  return getToken() ? children : <Navigate to="/login" replace />
}
