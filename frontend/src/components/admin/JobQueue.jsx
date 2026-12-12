import { useEffect, useState } from 'react'

const queueTabs = {
  Upcoming: ['running', 'pending'],
  Done: ['completed', 'error'],
}

function formatSeconds(seconds) {
  if (seconds % 3600 === 0) return `${seconds / 3600}h`
  if (seconds % 60 === 0) return `${seconds / 60}m`
  return `${seconds}s`
}

function JobQueue({ refreshKey, onScheduleSession, readOnly = false }) {
  const [jobs, setJobs] = useState(null)
  const [archives, setArchives] = useState(null)
  const [error, setError] = useState('')
  const [queueTab, setQueueTab] = useState('Upcoming')
  const [page, setPage] = useState(1)
  const [downloadingJob, setDownloadingJob] = useState(null)
  const [refreshing, setRefreshing] = useState(false)
  const pageSize = 11

  function loadJobs() {
    return fetch('/api/sessions/jobs')
      .then((res) => (res.ok ? res.json() : Promise.reject(res)))
      .then(setJobs)
      .catch(() => setError("Couldn't load the queue. Try refreshing the page."))
  }

  function loadArchives() {
    return fetch('/api/sessions/jobs/archives')
      .then((res) => (res.ok ? res.json() : Promise.reject(res)))
      .then(setArchives)
      .catch(() => setError("Couldn't load stored session archives. Try refreshing the page."))
  }

  useEffect(() => {
    loadJobs()
    loadArchives()
  }, [refreshKey])

  async function refreshQueue() {
    setError('')
    setRefreshing(true)
    setPage(1)
    try {
      await Promise.all([loadJobs(), loadArchives()])
    } finally {
      setRefreshing(false)
    }
  }

  async function cancelJob(job) {
    if (!confirm(`Cancel job #${job.id}?`)) return
    setError('')
    const res = await fetch(`/api/sessions/jobs/${job.id}`, { method: 'DELETE' })
    if (!res.ok) {
      const body = await res.json().catch(() => null)
      return setError(body?.error || 'Something went wrong. Try again.')
    }
    loadJobs()
  }

  async function downloadFile(downloadKey, endpoint, fallbackFilename) {
    setError('')
    setDownloadingJob(downloadKey)
    try {
      const res = await fetch(endpoint)
      if (!res.ok) {
        const body = await res.json().catch(() => null)
        throw new Error(body?.description || body?.error || 'Could not download the session archive.')
      }

      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      const disposition = res.headers.get('Content-Disposition') || ''
      const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1]
      link.download = filename || fallbackFilename
      document.body.appendChild(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (downloadError) {
      setError(downloadError.message || 'Could not download the session archive.')
    } finally {
      setDownloadingJob(null)
    }
  }

  function downloadJob(job) {
    return downloadFile(
      `job-${job.id}`,
      `/api/sessions/jobs/${job.id}/download`,
      `session_${job.id}.zip`,
    )
  }

  function downloadStoredArchive(archive) {
    return downloadFile(
      `archive-${archive.id}`,
      `/api/sessions/jobs/archives/${archive.id}/download`,
      `session_${archive.id}.zip`,
    )
  }

  const jobsInTab = (jobs ?? [])
    .filter((job) => queueTabs[queueTab].includes(job.status))
    .sort((left, right) => Number(right.status === 'running') - Number(left.status === 'running'))
  const archivedJobIds = new Set((archives ?? []).flatMap((archive) => archive.job_ids))
  const archiveItems = (archives ?? [])
    .map((archive) => ({ type: 'archive', id: `archive-${archive.id}`, archive }))
  const jobItems = jobsInTab
    .filter((job) => !archivedJobIds.has(job.id))
    .map((job) => ({ type: 'job', id: `job-${job.id}`, job }))
  const isDoneTab = queueTab === 'Done'
  const queueItems = isDoneTab
    ? [...archiveItems, ...jobItems].sort((left, right) => {
      const leftDate = left.archive?.night_of || left.job?.completed_at || left.job?.started_at || left.job?.created_at || ''
      const rightDate = right.archive?.night_of || right.job?.completed_at || right.job?.started_at || right.job?.created_at || ''
      return rightDate.localeCompare(leftDate)
    })
    : jobsInTab.map((job) => ({ type: 'job', id: `job-${job.id}`, job }))
  const pageCount = Math.ceil(queueItems.length / pageSize)
  const visibleRows = queueItems.slice((page - 1) * pageSize, page * pageSize)

  return (
    <section className="admin-section queue" aria-label="Session queue">
      <div className="queue-heading">
        {!readOnly && (
          <button type="button" onClick={onScheduleSession}>
            Schedule New Session
          </button>
        )}
        <button type="button" onClick={refreshQueue} disabled={refreshing}>
          {refreshing ? 'Refreshing...' : 'Refresh'}
        </button>
      </div>
      <div className="queue-tabs" role="tablist">
        {Object.keys(queueTabs).map((tab) => (
          <button
            key={tab}
            type="button"
            role="tab"
            aria-selected={queueTab === tab}
            onClick={() => {
              setQueueTab(tab)
              setPage(1)
            }}
          >
            {tab}
          </button>
        ))}
      </div>
      {error && <p className="admin-error" role="alert">{error}</p>}
      <div className="queue-list" role="tabpanel" aria-label={queueTab}>
        <table className="users">
          <thead>
            <tr>
              <th>ID</th>
              <th>Status</th>
              <th>{isDoneTab ? 'Date' : 'Starts'}</th>
              {isDoneTab ? (
                <th>Images</th>
              ) : (
                <>
                  <th>Length</th>
                  <th>Every</th>
                </>
              )}
              <th></th>
            </tr>
          </thead>
          <tbody>
            {jobs === null || (isDoneTab && archives === null) ? (
              <tr><td colSpan={isDoneTab ? 5 : 6} className="queue-empty">Loading jobs...</td></tr>
            ) : queueItems.length === 0 ? (
              <tr><td colSpan={isDoneTab ? 5 : 6} className="queue-empty">No {queueTab.toLowerCase()} jobs.</td></tr>
            ) : (
              visibleRows.map((item) => {
                if (item.type === 'archive') {
                  const archive = item.archive
                  const downloadKey = `archive-${archive.id}`
                  return (
                    <tr key={item.id}>
                      <td>Session archive #{archive.id}</td>
                      <td><span className="status-badge available">Available</span></td>
                      <td>{archive.night_of || '—'}</td>
                      <td>{archive.image_count ?? 0}</td>
                      <td className="row-actions">
                        <button
                          type="button"
                          disabled={downloadingJob === downloadKey}
                          onClick={() => downloadStoredArchive(archive)}
                        >
                          {downloadingJob === downloadKey ? 'Downloading...' : 'Download ZIP'}
                        </button>
                      </td>
                    </tr>
                  )
                }

                const job = item.job
                const downloadKey = `job-${job.id}`
                return (
                  <tr key={item.id}>
                    <td>#{job.id}</td>
                    <td>
                      <span className={`status-badge ${job.status}`}>
                        {job.status === 'running' ? 'Current' : job.status}
                      </span>
                    </td>
                    <td>
                      {job.scheduled_for
                        ? new Date(job.scheduled_for).toLocaleString()
                        : job.started_at
                          ? new Date(job.started_at).toLocaleString()
                          : 'Immediate'}
                    </td>
                    {isDoneTab ? (
                      <td>—</td>
                    ) : (
                      <>
                        <td>{formatSeconds(job.duration_seconds)}</td>
                        <td>{formatSeconds(job.interval_seconds)}</td>
                      </>
                    )}
                    <td className="row-actions">
                      {!readOnly && job.status === 'pending' && (
                        <button type="button" className="danger" onClick={() => cancelJob(job)}>
                          Cancel
                        </button>
                      )}
                      {job.status === 'completed' && (
                        <button
                          type="button"
                          disabled={downloadingJob === downloadKey}
                          onClick={() => downloadJob(job)}
                        >
                          {downloadingJob === downloadKey ? 'Downloading...' : 'Download ZIP'}
                        </button>
                      )}
                    </td>
                  </tr>
                )
              })
            )}
          </tbody>
        </table>
      </div>
      {jobs !== null && queueItems.length > 0 && (
        <div className="queue-pagination">
          <span>
            Showing {(page - 1) * pageSize + 1}–{Math.min(page * pageSize, queueItems.length)} of {queueItems.length}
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
    </section>
  )
}

export default JobQueue
