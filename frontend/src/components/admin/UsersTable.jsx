import { useEffect, useState } from 'react'

function UsersTable({ me }) {
  const [users, setUsers] = useState(null)
  const [error, setError] = useState('')
  const [page, setPage] = useState(1)
  const pageSize = 10

  useEffect(() => {
    fetch('/api/users')
      .then((res) => (res.ok ? res.json() : Promise.reject(res)))
      .then(setUsers)
      .catch(() => setError("Couldn't load users. Try refreshing the page."))
  }, [])

  async function errorFrom(res) {
    const body = await res.json().catch(() => null)
    return body?.error || 'Something went wrong. Try again.'
  }

  async function changeRole(user, role) {
    const question = role === 'admin'
      ? `Make ${user.name} an admin? They'll be able to manage users, sessions, and archive content.`
      : role === 'student'
        ? `Make ${user.name} a student contributor? They'll be able to upload images and edit archive content, but not delete images or manage users.`
        : user.role === 'admin'
          ? `Remove admin access from ${user.name}?`
          : `Remove student contributor access from ${user.name}?`
    if (!confirm(question)) return
    setError('')
    const res = await fetch(`/api/users/${user.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ role }),
    })
    if (!res.ok) return setError(await errorFrom(res))
    const updated = await res.json()
    setUsers((list) => list.map((u) => (u.id === updated.id ? updated : u)))
  }

  async function deleteUser(user) {
    if (!confirm(`Delete ${user.email}? They can sign in again later as a normal user.`)) return
    setError('')
    const res = await fetch(`/api/users/${user.id}`, { method: 'DELETE' })
    if (!res.ok) return setError(await errorFrom(res))
    const remainingUsers = users.filter((u) => u.id !== user.id)
    setUsers(remainingUsers)
    if (page > 1 && (page - 1) * pageSize >= remainingUsers.length) {
      setPage(page - 1)
    }
  }

  const pageCount = users ? Math.ceil(users.length / pageSize) : 0
  const visibleUsers = users?.slice((page - 1) * pageSize, page * pageSize) ?? []

  return (
    <>
      {error && <p className="admin-error" role="alert">{error}</p>}
      {users === null ? (
        !error && <p className="admin-note">Loading users...</p>
      ) : (
        <div className="users-list">
          <table className="users">
            <thead>
              <tr>
                <th>Name</th>
                <th>Email</th>
                <th>Role</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {visibleUsers.map((user) => {
                const isMe = user.id === me.id
                const locked = isMe || user.permanent_admin
                const nameCharacters = Array.from(user.name)
                const displayName = nameCharacters.length > 10
                  ? `${nameCharacters.slice(0, 9).join('')}…`
                  : user.name
                return (
                  <tr key={user.id}>
                    <td title={user.name}>
                      {displayName}{isMe && ' (you)'}
                      {user.permanent_admin && <span className="user-tag">Permanent admin</span>}
                    </td>
                    <td>{user.email}</td>
                    <td>
                      <select
                        value={user.role}
                        disabled={locked}
                        title={
                          isMe ? "You can't change your own role"
                            : user.permanent_admin ? "Permanent admins are set on the server, not here"
                            : undefined
                        }
                        onChange={(e) => changeRole(user, e.target.value)}
                      >
                        <option value="user">User</option>
                        <option value="student">Student</option>
                        <option value="admin">Admin</option>
                      </select>
                    </td>
                    <td className="row-actions">
                      {!locked && (
                        <button
                          type="button"
                          className="danger"
                          disabled={user.role === 'admin'}
                          title={user.role === 'admin' ? 'Change their role to User or Student first' : undefined}
                          onClick={() => deleteUser(user)}
                        >
                          Delete
                        </button>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      {users && pageCount > 1 && (
        <div className="queue-pagination">
          <span>
            Showing {(page - 1) * pageSize + 1}–{Math.min(page * pageSize, users.length)} of {users.length}
          </span>
          <div>
            <button type="button" disabled={page === 1} onClick={() => setPage((current) => current - 1)}>
              Previous
            </button>
            <span>Page {page} of {pageCount}</span>
            <button
              type="button"
              disabled={page === pageCount}
              onClick={() => setPage((current) => current + 1)}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </>
  )
}

export default UsersTable
