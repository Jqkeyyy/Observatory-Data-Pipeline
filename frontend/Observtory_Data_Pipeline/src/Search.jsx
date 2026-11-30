import logoImg from './assets/observlogo.png'
import { useEffect, useRef, useState } from 'react'
import './Search.css'
import AuthLinks from './AuthLinks.jsx'

const tagChoices = ['Featured', 'Moon', 'Star', 'Planet', 'Nebula']

// Images per page. The server sends one page at a time, so this works however many images there are.
const perPage = 24

function normalizeTag(value) {
  return value.trim().toLowerCase()
}

function TagAdder({ image, onUpdated }) {
  const [selectedTag, setSelectedTag] = useState('')
  const [customTag, setCustomTag] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setSelectedTag('')
    setCustomTag('')
    setError('')
  }, [image?.id])

  const rawTag = selectedTag === 'Other' ? customTag : selectedTag
  const normalizedNewTag = normalizeTag(rawTag)

  async function handleAddTag(e) {
    e.preventDefault()
    if (!normalizedNewTag) {
      setError('Pick a preset tag or enter a custom tag.')
      return
    }

    const nextTags = Array.from(
      new Set([...(image.tags ?? []).map(normalizeTag).filter(Boolean), normalizedNewTag])
    ).sort()

    setSaving(true)
    setError('')

    try {
      const res = await fetch(`/api/images/${image.id}`, {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tags: nextTags }),
      })

      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        throw new Error(data.error || data.detail || `Request failed (${res.status})`)
      }

      onUpdated(data.tags ?? nextTags)
      setSelectedTag('')
      setCustomTag('')
    } catch (err) {
      setError(err.message || 'Could not add tag.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="tag-form" onSubmit={handleAddTag}>
      <select
        className="tag-select"
        value={selectedTag}
        onChange={(e) => {
          setSelectedTag(e.target.value)
          setError('')
        }}
        disabled={saving}
      >
        <option value="" disabled>Choose a tag</option>
        {tagChoices.map((t) => (
          <option key={t} value={t}>{t}</option>
        ))}
        <option value="Other">Custom tag...</option>
      </select>

      {selectedTag === 'Other' && (
        <input
          type="text"
          className="tag-custom-input"
          value={customTag}
          onChange={(e) => {
            setCustomTag(e.target.value)
            setError('')
          }}
          placeholder="Custom tag"
          disabled={saving}
          autoFocus
        />
      )}

      <button type="submit" className="tag-submit" disabled={saving || !normalizedNewTag}>
        {saving ? 'Adding...' : 'Add tag'}
      </button>

      {error && <span className="tag-error" role="alert">{error}</span>}
    </form>
  )
}

function mapImage(img) {
  return {
    id: img.id,
    name: `${img.target} ${img.night_of}`,
    url: img.url,
    original_url: img.original_url,
    tags: [].concat(img.tags ?? []),
  }
}

function Search() {
  const dialog = useRef(null)
  const [user, setUser] = useState(null)
  const [big, setBig] = useState(null)
  const [removingTag, setRemovingTag] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')

  const [pageImages, setPageImages] = useState([])
  const [fillImages, setFillImages] = useState([])
  const [serverCursor, setServerCursor] = useState(0)
  const [exhaustedServer, setExhaustedServer] = useState(false)
  const [brokenUrls, setBrokenUrls] = useState(() => new Set())

  const [total, setTotal] = useState(0)
  const [tags, setTags] = useState([])
  const [page, setPage] = useState(0)
  const [tag, setTag] = useState('')

  const isAdmin = user?.role === 'admin'

  function markBroken(url) {
    if (!url) return
    setBrokenUrls((prev) => {
      if (prev.has(url)) return prev
      const next = new Set(prev)
      next.add(url)
      return next
    })
  }

  // Current signed-in user (null when logged out)
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/auth/me', { signal: controller.signal, credentials: 'same-origin' })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => setUser(data))
      .catch((err) => err.name !== 'AbortError' && console.error('Could not check session:', err))

    return () => controller.abort()
  }, [])

  // Every tag in use, for the filter dropdown
  useEffect(() => {
    fetch('/api/tags')
      .then((res) => res.json())
      .then((data) => setTags(data.map((t) => t.tag)))
      .catch((err) => console.error('Could not load tags:', err))
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const baseOffset = page * perPage
    const params = new URLSearchParams({ limit: perPage, offset: baseOffset })
    if (tag) params.set('tag', tag)

    setFillImages([])
    setServerCursor(baseOffset)
    setExhaustedServer(false)

    fetch(`/api/images?${params}`, { signal: controller.signal })
      .then((res) => {
        if (!res.ok) throw new Error(`server said ${res.status}`)
        setTotal(Number(res.headers.get('X-Total-Count')))
        return res.json()
      })
      .then((data) => {
        const items = Array.isArray(data) ? data.map(mapImage) : []
        setPageImages(items)
        setServerCursor(baseOffset + items.length)
        if (items.length < perPage) {
          setExhaustedServer(true)
        }
      })
      .catch((err) => err.name !== 'AbortError' && console.error('Could not load images:', err))

    return () => controller.abort()
  }, [page, tag])

  const combined = [...pageImages, ...fillImages]
  const visibleImages = combined
    .filter((image) => !brokenUrls.has(image.url))
    .slice(0, perPage)

  const brokenLoadedCount = combined.filter((image) => brokenUrls.has(image.url)).length
  const adjustedTotal = Math.max(0, total - brokenLoadedCount)
  const totalPages = Math.ceil(adjustedTotal / perPage)

  useEffect(() => {
    if (pageImages.length === 0) return
    if (visibleImages.length >= perPage) return
    if (exhaustedServer || serverCursor >= total) return

    const controller = new AbortController()
    const params = new URLSearchParams({ limit: perPage, offset: serverCursor })
    if (tag) params.set('tag', tag)

    fetch(`/api/images?${params}`, { signal: controller.signal })
      .then((res) => (res.ok ? res.json() : []))
      .then((data) => {
        const batch = Array.isArray(data) ? data.map(mapImage) : []
        if (batch.length === 0) {
          setExhaustedServer(true)
          return
        }
        setServerCursor((prev) => prev + batch.length)
        if (batch.length < perPage) {
          setExhaustedServer(true)
        }
        setFillImages((prev) => {
          const seen = new Set([...pageImages.map((i) => i.id), ...prev.map((i) => i.id)])
          const unique = batch.filter((img) => !seen.has(img.id))
          return unique.length ? [...prev, ...unique] : prev
        })
      })
      .catch((err) => err.name !== 'AbortError' && console.error('Could not top up page:', err))

    return () => controller.abort()
  }, [pageImages.length, visibleImages.length, exhaustedServer, serverCursor, total, tag, pageImages])

  let firstNumber = page - 2
  if (firstNumber > totalPages - 5) {
    firstNumber = totalPages - 5
  }
  if (firstNumber < 0) {
    firstNumber = 0
  }

  const pageNumbers = []
  for (let i = firstNumber; i < firstNumber + 5 && i < totalPages; i++) {
    pageNumbers.push(i)
  }

  function open(image) {
    setBig(image)
    setRemovingTag('')
    setConfirmDelete(false)
    setDeleteError('')
    dialog.current.showModal()
  }

  function handleImageTagsUpdated(imageId, updatedTags) {
    setBig((prev) => (prev && prev.id === imageId ? { ...prev, tags: updatedTags } : prev))
    setPageImages((prev) =>
      prev.map((img) => (img.id === imageId ? { ...img, tags: updatedTags } : img))
    )
    setFillImages((prev) =>
      prev.map((img) => (img.id === imageId ? { ...img, tags: updatedTags } : img))
    )
    setTags((prev) => Array.from(new Set([...prev, ...updatedTags])).sort())
  }

  async function handleRemoveTag(imageId, currentTags, tagToRemove) {
    if (!isAdmin || removingTag) return

    const nextTags = (currentTags ?? [])
      .map(normalizeTag)
      .filter((t) => t && t !== normalizeTag(tagToRemove))

    setRemovingTag(tagToRemove)
    setDeleteError('')

    try {
      const res = await fetch(`/api/images/${imageId}`, {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tags: nextTags }),
      })

      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        throw new Error(data.error || data.detail || `Could not remove tag (${res.status})`)
      }

      handleImageTagsUpdated(imageId, data.tags ?? nextTags)
    } catch (err) {
      setDeleteError(err.message || 'Could not remove tag.')
    } finally {
      setRemovingTag('')
    }
  }

  async function handleConfirmDelete() {
    if (!big || deleting) return
    setDeleting(true)
    setDeleteError('')

    try {
      const res = await fetch(`/api/images/${big.id}`, {
        method: 'DELETE',
        credentials: 'same-origin',
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        throw new Error(data.error || data.detail || `Delete failed (${res.status})`)
      }

      setPageImages((prev) => prev.filter((img) => img.id !== big.id))
      setFillImages((prev) => prev.filter((img) => img.id !== big.id))
      setTotal((prev) => Math.max(0, prev - 1))
      setConfirmDelete(false)
      setBig(null)
      dialog.current.close()
    } catch (err) {
      setDeleteError(err.message || 'Could not delete image.')
    } finally {
      setDeleting(false)
    }
  }

  const originalBroken = !big?.original_url || brokenUrls.has(big.original_url)
  const thumbBroken = !big?.url || brokenUrls.has(big.url)

  return (
    <>
      {/* Navigation bar that will sit at the top of every page to navigate from page to page. */}
      <nav className="navbar">
        <div className="nav-logo">
          <img src={logoImg} className="nav-logo-img" alt="UWW Observatory logo" />
          Whitewater Observatory
        </div>

        <div className="nav-links">
          <a id="Home" href="/">Home</a>
          <a id="Search" href="/search.html">Search</a>
          <AuthLinks />
        </div>
      </nav>

      <div className="controls">
        <input type="search" placeholder="Search" />
        <input type="date" id="startDate" />
        <input type="date" id="endDate" />
        <input type="time" id="timeframeStart" />
        <input type="time" id="timeframeEnd" />
        <select value={tag} onChange={(e) => { setTag(e.target.value); setPage(0) }}>
          <option value="">All tags</option>
          {tags.map((t) => <option key={t}>{t}</option>)}
        </select>
        <button type="button">Search</button>
      </div>

      <ul className="results">
        {visibleImages.map((image) => (
          <li key={image.id ?? image.url}>
            <button type="button" onClick={() => open(image)}>
              <img
                src={image.url}
                alt={image.name}
                onError={() => markBroken(image.url)}
              />
            </button>
          </li>
        ))}
      </ul>

      <div className="pager">
        <button type="button" disabled={page === 0} onClick={() => setPage(page - 1)}>Prev</button>
        {pageNumbers.map((number) => (
          <button type="button" key={number} className={number === page ? 'on' : ''} onClick={() => setPage(number)}>
            {number + 1}
          </button>
        ))}
        <button type="button" disabled={page >= totalPages - 1} onClick={() => setPage(page + 1)}>Next</button>
      </div>

      <dialog ref={dialog} onClick={() => dialog.current.close()}>
        {big && (
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            {!originalBroken && (
              <a className="download" href={big.original_url} download>
                Download Original 4K
              </a>
            )}

            {!originalBroken ? (
              <img
                src={big.original_url}
                alt={big.name}
                onError={() => markBroken(big.original_url)}
              />
            ) : !thumbBroken ? (
              <img
                src={big.url}
                alt={big.name}
                onError={() => markBroken(big.url)}
              />
            ) : null}

            <div className="current-tags">
              {big.tags?.length ? (
                big.tags.map((t) => (
                  <span key={t} className="tag-chip">
                    <span>{t}</span>
                    {isAdmin && (
                      <button
                        type="button"
                        className="tag-remove"
                        aria-label={`Remove ${t} tag`}
                        disabled={removingTag === t}
                        onClick={() => handleRemoveTag(big.id, big.tags, t)}
                      >
                        ×
                      </button>
                    )}
                  </span>
                ))
              ) : (
                <span className="tag-empty">No tags yet</span>
              )}
            </div>

            {(user || isAdmin) && (
              <div className="modal-toolbar">
                <div className="modal-toolbar-left">
                  {user && (
                    <TagAdder
                      image={big}
                      onUpdated={(updatedTags) => handleImageTagsUpdated(big.id, updatedTags)}
                    />
                  )}
                </div>

                {isAdmin && (
                  <div className="modal-toolbar-right">
                    {!confirmDelete ? (
                      <button
                        type="button"
                        className="danger"
                        onClick={() => {
                          setDeleteError('')
                          setConfirmDelete(true)
                        }}
                      >
                        Delete image
                      </button>
                    ) : (
                      <div className="delete-confirm">
                        <span className="confirm-label">Delete this image?</span>
                        <button
                          type="button"
                          className="danger"
                          disabled={deleting}
                          onClick={handleConfirmDelete}
                        >
                          {deleting ? 'Deleting...' : 'Confirm'}
                        </button>
                        <button
                          type="button"
                          className="secondary"
                          disabled={deleting}
                          onClick={() => {
                            setConfirmDelete(false)
                            setDeleteError('')
                          }}
                        >
                          Cancel
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {deleteError && <p className="tag-error" role="alert">{deleteError}</p>}
          </div>
        )}
      </dialog>
    </>
  )
}

export default Search