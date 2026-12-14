import { signOut, useCurrentUser } from '../auth.js'

function AuthLinks({ pathname, currentUrl }) {
  const user = useCurrentUser()
  const isSignInPage = pathname === '/signin.html'

  if (user === undefined) return null // still checking, so the nav doesn't flash "Sign In"

  if (user === null) {
    if (isSignInPage) return null

    // Come back to this page after signing in.
    const href = `/signin.html?next=${encodeURIComponent(currentUrl)}`
    return <a id="signIn" href={href}>Sign In</a>
  }

  return (
    <>
      {user.role === 'admin' && pathname !== '/admin.html' && <a id="Admin" href="/admin.html">Admin</a>}
      {user.role === 'student' && pathname !== '/admin.html' && <a id="Sessions" href="/admin.html">Sessions</a>}
      <span className="nav-user-name">{user.name}</span>
      <a
        id="signOut"
        href="/"
        onClick={(e) => {
          e.preventDefault()
          signOut()
        }}
      >
        Sign Out
      </a>
    </>
  )
}

export default AuthLinks
