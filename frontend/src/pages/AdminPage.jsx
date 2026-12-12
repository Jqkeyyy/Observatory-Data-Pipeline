import { useEffect, useState } from 'react'
import './AdminPage.css'
import { useCurrentUser } from '../auth.js'
import { DatabaseStorage, Footer, JobQueue, Navbar, ScheduleSession, UsersTable } from '../components'

function Admin() {
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [successMsg, setSuccessMsg] = useState('')
  const me = useCurrentUser()

  useEffect(() => {
    if (me === null) location.replace('/signin.html?next=/admin.html')
  }, [me])

  if (!me) {
    return (
      <>
        <Navbar />
        <Footer />
      </>
    )
  }

  if (me.role !== 'admin') {
    return (
      <>
        <Navbar />
        <main className="admin-content">
          <h1 className="admin-title">Admins only</h1>
          <p className="admin-note">
            You're signed in as {me.email}, which isn't an admin account.
            Ask a professor or another admin to change your role.
          </p>
          <a className="admin-link" href="/">Back to home</a>
        </main>
        <Footer />
      </>
    )
  }

  return (
    <>
      <Navbar />
      <main className="admin-content">
        <div className="admin-columns">
          <section className="admin-section">
            <h2>Users</h2>
            <UsersTable me={me} />
          </section>

          <div className="admin-stack">
            <div className="session-controls">
              <section className="admin-section sessions">
                <h2>Observatory Sessions</h2>
                <button
                  type="button"
                  onClick={() => {
                    setIsModalOpen(true)
                    setSuccessMsg('')
                  }}
                >
                  Schedule New Session
                </button>
                {successMsg && <p className="success-msg">{successMsg}</p>}
              </section>

              <div className="database-storage-divider">
                <DatabaseStorage />
              </div>
            </div>

            <JobQueue refreshKey={successMsg} />
          </div>
        </div>
      </main>

      <ScheduleSession
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onSuccess={setSuccessMsg}
      />
      <Footer />
    </>
  )
}

export default Admin
