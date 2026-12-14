import { useEffect, useState } from 'react'

function formatDatabaseSize(bytes) {
  const units = ['B', 'KB', 'MB', 'GB', 'TB', 'PB']
  let size = bytes
  let unitIndex = 0
  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024
    unitIndex += 1
  }
  return `${size.toFixed(unitIndex === 0 ? 0 : 2)} ${units[unitIndex]}`
}

function DatabaseStorage() {
  const [sizeBytes, setSizeBytes] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    fetch('/api/admin/database-size')
      .then(async (res) => {
        const body = await res.json().catch(() => null)
        if (!res.ok) throw new Error(body?.error || 'Could not load database size.')
        return body
      })
      .then((body) => {
        if (active) {
          setSizeBytes(body.size_bytes)
          setError('')
        }
      })
      .catch((requestError) => {
        if (active) setError(requestError.message || 'Could not load database size.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [])

  return (
    <div className="database-storage" role="group" aria-label="Database size">
      <div className="database-storage-reading">
        <span>Total Storage</span>
        <strong aria-live="polite">
          {sizeBytes === null ? (loading ? 'Loading...' : 'Unavailable') : formatDatabaseSize(sizeBytes)}
        </strong>
      </div>
      {error && <p className="admin-error" role="alert">{error}</p>}
    </div>
  )
}

export default DatabaseStorage
