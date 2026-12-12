import { signOut, useCurrentUser } from '../auth.js'

// Goes inside <div className="nav-links">. Shows "Sign In" when signed out,
// or the person's name, an Admin link (admins only) and "Sign Out" when signed in.
function AuthLinks() {
  const user = useCurrentUser()
  const isSignInPage = location.pathname === '/signin.html'

  if (user === undefined) return null // still checking, so the nav doesn't flash "Sign In"

  if (user === null) {
    if (isSignInPage) return null

    // Come back to this page after signing in.
    const here = location.pathname + location.search
    const href = `/signin.html?next=${encodeURIComponent(here)}`
    return <a id="signIn" href={href}>Sign In</a>
  }

  return (
    <>
      {user.role === 'admin' && location.pathname !== '/admin.html' && <a id="Admin" href="/admin.html">Admin</a>}
      {user.role === 'student' && location.pathname !== '/admin.html' && <a id="Sessions" href="/admin.html">Sessions</a>}
      <span style={{ color: 'white' }}>{user.name}</span>
      <a
        id = "SignOut"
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
