import { useEffect, useState } from 'react'

const pendingReviewTag = 'pending-review'

function PendingReviewCount() {
  const [count, setCount] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()

    async function loadCount() {
      try {
        const response = await fetch(
          `/api/images?tag=${encodeURIComponent(pendingReviewTag)}&limit=1&offset=0`,
          { credentials: 'same-origin', signal: controller.signal },
        )
        const body = await response.json().catch(() => null)
        if (!response.ok) {
          throw new Error(body?.error || 'Could not load the under-review image count.')
        }

        const total = response.headers.get('X-Total-Count')
        if (total === null || !/^\d+$/.test(total)) {
          throw new Error('The server did not return a valid under-review image count.')
        }
        setCount(Number(total))
        setError('')
      } catch (loadError) {
        if (loadError.name !== 'AbortError') {
          setError(loadError.message || 'Could not load the under-review image count.')
        }
      }
    }

    loadCount()
    return () => controller.abort()
  }, [])

  return (
    <div className="pending-review-count" role="group" aria-label="Images under review">
      <div className="database-storage-reading">
        <span>Images Pending Review</span>

        <strong aria-live="polite">
          {count === null ? (error ? 'Unavailable' : 'Loading...') : count.toLocaleString()}
        </strong>
      </div>
      {error && <p className="pending-review-error" role="alert">{error}</p>}
    </div>
  )
}

export default PendingReviewCount
