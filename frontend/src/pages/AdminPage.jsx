import { useEffect, useState } from 'react'
import './AdminPage.css'
import { useCurrentUser } from '../auth.js'
import { ArchiveUpload, DatabaseStorage, Footer, JobQueue, Navbar, ScheduleSession, UsersTable } from '../components'

function Admin() {
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [successMsg, setSuccessMsg] = useState('')
  const [storageVersion, setStorageVersion] = useState(0)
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
            <div className="storage-upload-controls">
              <DatabaseStorage key={storageVersion} />
              <ArchiveUpload onUploaded={() => setStorageVersion((version) => version + 1)} />
            </div>

            <JobQueue
              refreshKey={successMsg}
              onScheduleSession={() => {
                setIsModalOpen(true)
                setSuccessMsg('')
              }}
            />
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
