import logoImg from './assets/observlogo.png'
import { useEffect, useRef, useState } from 'react'
import './Search.css'
import AuthLinks from './AuthLinks.jsx'

const RAW_TAG_CHOICES = [
  'Featured',
  'Moon',
  'Star',
  'Planet',
  'Nebula',
  'Astronomy',
  'Earth',
  'Gamma-Ray Bursts',
  'The Solar System',
  'Asteroids',
  'Comets',
  'Dwarf Planets',
  'Moons',
  'Planets',
  'Jupiter',
  'Mars',
  'Neptune',
  'Saturn',
  'Uranus',
  'Venus',
  'The Kuiper Belt',
  'The Universe',
  'Black Holes',
  'Dark Matter',
  'Exoplanets',
  'ExoMoons',
  'Exoplanet Atmosphere',
  'Galaxies',
  'Active Galaxies',
  'Elliptical Galaxies',
  'Galaxy clusters',
  'Interacting Galaxies',
  'Irregular Galaxies',
  'Magellanic Clouds',
  'Quasars',
  'Spiral Galaxies',
  'The Milky Way',
  'Nebulae',
  'Absorption or Dark Nebulae',
  'Emission Nebulae',
  'Planetary Nebulae',
  'Reflection Nebulae',
  'Supernova Remnants',
  'Sensing the Universe & Multimessenger Astronomy',
  'Stars',
  'Binary Stars',
  'Brown Dwarfs',
  'Neutron Stars',
  'Pulsars',
  'Protostars',
  'Red Dwarfs',
  'Star Clusters',
  'Globular Clusters',
  'Open Clusters',
  'Supernovae',
  'White Dwarfs',
]

function normalizeTag(value) {
  return value.trim().toLowerCase()
}

const tagChoices = Array.from(
  new Map(
    RAW_TAG_CHOICES
      .map((t) => t.trim())
      .filter(Boolean)
      .map((t) => [normalizeTag(t), t])
  ).values()
)

// Images per page. The server sends one page at a time, so this works however many images there are.
const perPage = 24

function formatTagLabel(tag, labelMap) {
  const norm = normalizeTag(tag)
  if (labelMap.has(norm)) return labelMap.get(norm)
  return norm
    .split(/\s+/)
    .map((word) => (word ? word[0].toUpperCase() + word.slice(1) : ''))
    .join(' ')
}

function ScrollableTagList({
  options,
  selectedTags,
  onChange,
  labelMap,
  disabled = false,
  maxHeight = 260,
}) {
  const [filterText, setFilterText] = useState('')
  const selectedSet = new Set(selectedTags.map(normalizeTag).filter(Boolean))
  const query = filterText.trim().toLowerCase()

  const visibleOptions = options.filter((opt) => {
    const norm = normalizeTag(opt)
    const label = formatTagLabel(norm, labelMap).toLowerCase()
    return norm.includes(query) || label.includes(query)
  })

  function toggleTag(tagValue) {
    const norm = normalizeTag(tagValue)
    if (!norm) return
    if (selectedSet.has(norm)) {
      onChange(selectedTags.filter((t) => normalizeTag(t) !== norm))
    } else {
      onChange([...selectedTags, norm])
    }
  }

  return (
    <div className="sidebar-tag-panel">
      <div className="sidebar-tag-header">
        <span>Tags ({selectedTags.length})</span>
        {selectedTags.length > 0 && (
          <button
            type="button"
            className="link-button"
            disabled={disabled}
            onClick={() => onChange([])}
          >
            Clear
          </button>
        )}
      </div>

      <input
        type="search"
        className="sidebar-tag-filter"
        placeholder="Filter tags..."
        value={filterText}
        onChange={(e) => setFilterText(e.target.value)}
        disabled={disabled}
      />

      <div
        className="sidebar-tag-scroll"
        style={{ maxHeight: `${maxHeight}px` }}
        role="group"
        aria-label="Filter by tags"
      >
        {visibleOptions.length === 0 ? (
          <div className="sidebar-tag-empty">No matching tags</div>
        ) : (
          visibleOptions.map((opt) => {
            const norm = normalizeTag(opt)
            const checked = selectedSet.has(norm)
            return (
              <label key={norm} className="sidebar-tag-item">
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={disabled}
                  onChange={() => toggleTag(norm)}
                />
                <span>{formatTagLabel(norm, labelMap)}</span>
              </label>
            )
          })
        )}
      </div>
    </div>
  )
}

function TagAdder({ image, availableTags, labelMap, onUpdated }) {
  const [selectedTags, setSelectedTags] = useState(() =>
    Array.from(new Set((image?.tags ?? []).map(normalizeTag).filter(Boolean)))
  )
  const [customTag, setCustomTag] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const imageTagKey = (image?.tags ?? []).map(normalizeTag).filter(Boolean).join('\0')

  useEffect(() => {
    setSelectedTags(Array.from(new Set((image?.tags ?? []).map(normalizeTag).filter(Boolean))))
    setCustomTag('')
    setError('')
  }, [image?.id, imageTagKey])

  const normalizedCustom = normalizeTag(customTag)
  const nextTags = Array.from(
    new Set([
      ...selectedTags.map(normalizeTag).filter(Boolean),
      ...(normalizedCustom ? [normalizedCustom] : []),
    ])
  ).sort()

  const existingNormalized = Array.from(
    new Set((image?.tags ?? []).map(normalizeTag).filter(Boolean))
  ).sort()

  const hasChanges =
    nextTags.length !== existingNormalized.length ||
    nextTags.some((t, idx) => t !== existingNormalized[idx])

  const allOptions = Array.from(
    new Set([
      ...(availableTags ?? []).map(normalizeTag).filter(Boolean),
      ...existingNormalized,
    ])
  )

  async function handleSaveTags(e) {
    e.preventDefault()
    if (!hasChanges) {
      setError('Check a new tag, uncheck a tag to remove it, or enter a custom tag.')
      return
    }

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
      setSelectedTags(Array.from(new Set((data.tags ?? nextTags).map(normalizeTag).filter(Boolean))))
      setCustomTag('')
    } catch (err) {
      setError(err.message || 'Could not update tags.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="tag-form" onSubmit={handleSaveTags}>
      <ScrollableTagList
        options={allOptions}
        selectedTags={selectedTags}
        onChange={(next) => {
          setSelectedTags(next)
          setError('')
        }}
        labelMap={labelMap}
        disabled={saving}
        maxHeight={160}
      />

      <input
        type="text"
        className="tag-custom-input"
        value={customTag}
        onChange={(e) => {
          setCustomTag(e.target.value)
          setError('')
        }}
        placeholder="Optional custom tag..."
        disabled={saving}
      />

      <button type="submit" className="tag-submit" disabled={saving || !hasChanges}>
        {saving ? 'Saving...' : 'Save tags'}
      </button>

      {error && <span className="tag-error" role="alert">{error}</span>}
    </form>
  )
}

function mapImage(img) {
  return {
    id: img.id,
    target: img.target ?? '',
    night_of: img.night_of ?? '',
    captured_at: img.captured_at ?? '',
    name: `${img.target ?? ''} ${img.night_of ?? ''}`.trim(),
    url: img.url,
    original_url: img.original_url,
    tags: [].concat(img.tags ?? []),
  }
}

function matchesSearch(image, { keyword, startDate, endDate, tags }) {
  if (Array.isArray(tags) && tags.length > 0) {
    const imageTagSet = new Set((image.tags ?? []).map(normalizeTag).filter(Boolean))
    const hasAllSelectedTags = tags.every((t) => imageTagSet.has(normalizeTag(t)))
    if (!hasAllSelectedTags) {
      return false
    }
  }

  const q = keyword.trim().toLowerCase()
  if (q) {
    const haystack = [
      image.target,
      image.night_of,
      image.name,
      ...(image.tags ?? []),
    ]
      .join(' ')
      .toLowerCase()
    if (!haystack.includes(q)) {
      return false
    }
  }

  if (startDate && image.night_of && image.night_of < startDate) {
    return false
  }
  if (endDate && image.night_of && image.night_of > endDate) {
    return false
  }

  return true
}

function Search() {
  const dialog = useRef(null)
  const [user, setUser] = useState(null)
  const [big, setBig] = useState(null)
  const [removingTag, setRemovingTag] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')

  // Draft sidebar inputs
  const [keywordInput, setKeywordInput] = useState('')
  const [startDateInput, setStartDateInput] = useState('')
  const [endDateInput, setEndDateInput] = useState('')
  const [tagsInput, setTagsInput] = useState([])

  // Active applied filters
  const [filters, setFilters] = useState({
    keyword: '',
    startDate: '',
    endDate: '',
    tags: [],
  })

  const [pageImages, setPageImages] = useState([])
  const [fillImages, setFillImages] = useState([])
  const [serverCursor, setServerCursor] = useState(0)
  const [exhaustedServer, setExhaustedServer] = useState(false)
  const [brokenUrls, setBrokenUrls] = useState(() => new Set())

  const [total, setTotal] = useState(0)
  const [tags, setTags] = useState([])
  const [page, setPage] = useState(0)

  const labelMap = new Map(tagChoices.map((t) => [normalizeTag(t), t]))
  const isAdmin = user?.role === 'admin'
  const hasClientFilter = Boolean(
    filters.keyword.trim() ||
    filters.tags.length > 1 ||
    (filters.startDate && filters.endDate && filters.startDate !== filters.endDate) ||
    (filters.startDate && !filters.endDate) ||
    (!filters.startDate && filters.endDate)
  )

  function applySearch(nextTagsOverride) {
    const activeTags = Array.isArray(nextTagsOverride) ? nextTagsOverride : tagsInput
    setPage(0)
    setFilters({
      keyword: keywordInput,
      startDate: startDateInput,
      endDate: endDateInput,
      tags: activeTags,
    })
  }

  function clearAllFilters() {
    setKeywordInput('')
    setStartDateInput('')
    setEndDateInput('')
    setTagsInput([])
    setPage(0)
    setFilters({
      keyword: '',
      startDate: '',
      endDate: '',
      tags: [],
    })
  }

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

  // Every tag in use, merged with preset tagChoices for selection
  useEffect(() => {
    const presetNormalized = tagChoices.map(normalizeTag)
    setTags(presetNormalized)

    fetch('/api/tags')
      .then((res) => res.json())
      .then((data) => {
        const apiTags = Array.isArray(data) ? data.map((t) => normalizeTag(t.tag)) : []
        setTags(Array.from(new Set([...presetNormalized, ...apiTags])).filter(Boolean))
      })
      .catch((err) => console.error('Could not load tags:', err))
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const exactSingleNight =
      filters.startDate && filters.endDate && filters.startDate === filters.endDate
        ? filters.startDate
        : ''

    // If keyword, multiple tags, or a multi-day/open-ended date range is active, pull a larger batch
    const fetchLimit = hasClientFilter ? 200 : perPage
    const baseOffset = hasClientFilter ? 0 : page * perPage
    const params = new URLSearchParams({ limit: fetchLimit, offset: baseOffset })
    if (filters.tags.length === 1) params.set('tag', filters.tags[0])
    if (exactSingleNight) params.set('night', exactSingleNight)

    setFillImages([])
    setServerCursor(baseOffset)
    setExhaustedServer(false)

    fetch(`/api/images?${params}`, { signal: controller.signal })
      .then((res) => {
        if (!res.ok) throw new Error(`server said ${res.status}`)
        const headerTotal = Number(res.headers.get('X-Total-Count'))
        return res.json().then((data) => ({ data, headerTotal }))
      })
      .then(({ data, headerTotal }) => {
        const items = Array.isArray(data) ? data.map(mapImage) : []
        const filtered = items.filter((img) => matchesSearch(img, filters))
        setTotal(hasClientFilter ? filtered.length : headerTotal)
        setPageImages(filtered)
        setServerCursor(baseOffset + items.length)
        if (items.length < fetchLimit) {
          setExhaustedServer(true)
        }
      })
      .catch((err) => err.name !== 'AbortError' && console.error('Could not load images:', err))

    return () => controller.abort()
  }, [page, filters, hasClientFilter])

  const combined = [...pageImages, ...fillImages]
  const pageStart = hasClientFilter ? page * perPage : 0
  const filteredVisible = combined.filter(
    (image) => !brokenUrls.has(image.url) && matchesSearch(image, filters)
  )
  const visibleImages = hasClientFilter
    ? filteredVisible.slice(pageStart, pageStart + perPage)
    : filteredVisible.slice(0, perPage)

  const brokenLoadedCount = combined.filter((image) => brokenUrls.has(image.url)).length
  const effectiveTotal = hasClientFilter ? filteredVisible.length : total
  const adjustedTotal = Math.max(0, effectiveTotal - brokenLoadedCount)
  const totalPages = Math.ceil(adjustedTotal / perPage)

  useEffect(() => {
    if (hasClientFilter) return
    if (pageImages.length === 0) return
    if (visibleImages.length >= perPage) return
    if (exhaustedServer || serverCursor >= total) return

    const controller = new AbortController()
    const exactSingleNight =
      filters.startDate && filters.endDate && filters.startDate === filters.endDate
        ? filters.startDate
        : ''
    const params = new URLSearchParams({ limit: perPage, offset: serverCursor })
    if (filters.tags.length === 1) params.set('tag', filters.tags[0])
    if (exactSingleNight) params.set('night', exactSingleNight)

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
  }, [
    hasClientFilter,
    pageImages,
    visibleImages.length,
    exhaustedServer,
    serverCursor,
    total,
    filters,
  ])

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
    setTags((prev) => Array.from(new Set([...prev, ...updatedTags.map(normalizeTag)])).filter(Boolean))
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

      <div className="archive-layout">
        <aside className="controls">
          <div className="filter-group">
            <label htmlFor="keywordSearch">Keyword</label>
            <input
              id="keywordSearch"
              type="search"
              placeholder="Search by keyword"
              value={keywordInput}
              onChange={(e) => setKeywordInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') applySearch()
              }}
            />
          </div>

          <div className="filter-group">
            <label htmlFor="startDate">Start Date</label>
            <input
              type="date"
              id="startDate"
              value={startDateInput}
              onChange={(e) => setStartDateInput(e.target.value)}
            />
          </div>

          <div className="filter-group">
            <label htmlFor="endDate">End Date</label>
            <input
              type="date"
              id="endDate"
              value={endDateInput}
              onChange={(e) => setEndDateInput(e.target.value)}
            />
          </div>

          <ScrollableTagList
            options={tags}
            selectedTags={tagsInput}
            onChange={(nextTags) => {
              setTagsInput(nextTags)
              applySearch(nextTags)
            }}
            labelMap={labelMap}
            maxHeight={320}
          />

          <div className="filter-actions">
            <button type="button" onClick={() => applySearch()}>Search</button>
            <button type="button" className="secondary" onClick={clearAllFilters}>Reset</button>
          </div>
        </aside>

        <main className="archive-main">
          <div className="results-meta">
            <span>{adjustedTotal} image{adjustedTotal === 1 ? '' : 's'}</span>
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
        </main>
      </div>

<dialog ref={dialog} onClick={() => dialog.current.close()}>
        {big && (
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            {!originalBroken && (
              <a className="download" href={big.original_url} download>
                Download Original 4K
              </a>
            )}

            <div className={`modal-body${user || isAdmin ? ' has-sidebar' : ''}`}>
              {(user || isAdmin) && (
                <aside className="modal-sidebar">
                  {user && (
                    <div className="modal-sidebar-section">
                      <h3>Add Tags</h3>
                      <TagAdder
                        image={big}
                        availableTags={tags}
                        labelMap={labelMap}
                        onUpdated={(updatedTags) => handleImageTagsUpdated(big.id, updatedTags)}
                      />
                    </div>
                  )}

                  {isAdmin && (
                    <div className="modal-sidebar-section modal-sidebar-admin">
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
                          <div className="delete-confirm-actions">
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
                        </div>
                      )}
                    </div>
                  )}
                </aside>
              )}

              <div className="modal-viewer">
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

                {deleteError && <p className="tag-error" role="alert">{deleteError}</p>}
              </div>
            </div>
          </div>
        )}
      </dialog>
    </>
  )
}

export default Search