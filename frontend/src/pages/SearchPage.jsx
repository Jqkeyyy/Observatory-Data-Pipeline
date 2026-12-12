import { useEffect, useRef, useState } from 'react'
import { Footer, Navbar } from '../components'
import './SearchPage.css'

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
  lockedTags = [], // checked tags that can't be unchecked (students can't remove tags)
}) {
  const [filterText, setFilterText] = useState('')
  const selectedSet = new Set(selectedTags.map(normalizeTag).filter(Boolean))
  const lockedSet = new Set(lockedTags.map(normalizeTag).filter(Boolean))
  const canClear = selectedTags.some((t) => !lockedSet.has(normalizeTag(t)))
  const query = filterText.trim().toLowerCase()

  const visibleOptions = options.filter((opt) => {
    const norm = normalizeTag(opt)
    const label = formatTagLabel(norm, labelMap).toLowerCase()
    return norm.includes(query) || label.includes(query)
  })

  function toggleTag(tagValue) {
    const norm = normalizeTag(tagValue)
    if (!norm || lockedSet.has(norm)) return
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
        {canClear && (
          <button
            type="button"
            className="link-button"
            disabled={disabled}
            onClick={() => onChange(selectedTags.filter((t) => lockedSet.has(normalizeTag(t))))}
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
            const locked = lockedSet.has(norm)
            return (
              <label
                key={norm}
                className="sidebar-tag-item"
                title={locked ? 'Only admins can remove tags' : undefined}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={disabled || locked}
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

// The parent gives this a key made of the image id and its tags,
// so the form starts fresh whenever another image opens or the tags are saved.
// canRemove: admins can uncheck tags; everyone else can only add them (the server enforces this too).
function TagAdder({ image, availableTags, labelMap, onUpdated, canRemove }) {
  const [selectedTags, setSelectedTags] = useState(() =>
    Array.from(new Set((image?.tags ?? []).map(normalizeTag).filter(Boolean)))
  )
  const [customTag, setCustomTag] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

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
      setError(canRemove
        ? 'Check a new tag, uncheck a tag to remove it, or enter a custom tag.'
        : 'Check a new tag or enter a custom tag.')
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

      onUpdated(data.tags ?? nextTags) // new tags give this form a new key, which resets it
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
        lockedTags={canRemove ? [] : existingNormalized}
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

  const [total, setTotal] = useState(0)
  const [searchError, setSearchError] = useState('')
  const [tags, setTags] = useState(() => tagChoices.map(normalizeTag))
  const [page, setPage] = useState(0)
  const [filtersOpen, setFiltersOpen] = useState(false)

  const labelMap = new Map(tagChoices.map((t) => [normalizeTag(t), t]))
  const isAdmin = user?.role === 'admin'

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
    fetch('/api/tags')
      .then((res) => res.json())
      .then((data) => {
        const presetNormalized = tagChoices.map(normalizeTag)
        const apiTags = Array.isArray(data) ? data.map((t) => normalizeTag(t.tag)) : []
        setTags(Array.from(new Set([...presetNormalized, ...apiTags])).filter(Boolean))
      })
      .catch((err) => console.error('Could not load tags:', err))
  }, [])

  // The server does all the filtering, so a search covers the whole archive, not just the newest pictures
  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams({ limit: perPage, offset: page * perPage })
    const keyword = filters.keyword.trim()
    if (keyword) params.set('q', keyword)
    if (filters.startDate) params.set('night_from', filters.startDate)
    if (filters.endDate) params.set('night_to', filters.endDate)
    filters.tags.forEach((tag) => params.append('tag', tag)) // images must have every selected tag

    fetch(`/api/images?${params}`, { signal: controller.signal })
      .then(async (res) => {
        const data = await res.json().catch(() => null)
        // e.g. "night_from must be on or before night_to"
        if (!res.ok) throw new Error(data?.error || `Server said ${res.status}`)
        return { data, headerTotal: Number(res.headers.get('X-Total-Count')) }
      })
      .then(({ data, headerTotal }) => {
        setSearchError('')
        setTotal(headerTotal)
        setPageImages(Array.isArray(data) ? data.map(mapImage) : [])
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        console.error('Could not load images:', err)
        setSearchError(err.message || 'Could not load images.')
        setTotal(0)
        setPageImages([])
      })

    return () => controller.abort()
  }, [page, filters])

  const totalPages = Math.ceil(total / perPage)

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

  return (
    <div className="search-page">
      <Navbar />

      <div className={`archive-layout${filtersOpen ? ' filters-open' : ' filters-collapsed'}`}>
        <aside className={`controls${filtersOpen ? '' : ' is-collapsed'}`}>
          <button
            type="button"
            className="filter-toggle"
            aria-expanded={filtersOpen}
            aria-controls="search-filter-options"
            aria-label={filtersOpen ? 'Hide search filters' : 'Show search filters'}
            onClick={() => setFiltersOpen((open) => !open)}
          >
            <svg className="filter-toggle-icon" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M4 6h6m4 0h6M4 12h2m4 0h10M4 18h10m4 0h2" />
              <circle cx="12" cy="6" r="2" />
              <circle cx="8" cy="12" r="2" />
              <circle cx="16" cy="18" r="2" />
            </svg>
            <span className="filter-toggle-label">Filters</span>
            <svg
              className={`filter-toggle-chevron${filtersOpen ? ' is-open' : ''}`}
              viewBox="0 0 16 16"
              aria-hidden="true"
            >
              <path d="m3.5 6 4.5 4 4.5-4" />
            </svg>
          </button>
          <div className="filter-options" id="search-filter-options">
            <div className="filter-group">
              <label htmlFor="keywordSearch">Keyword</label>
              <input
                id="keywordSearch"
                type="search"
                placeholder="Search by keyword"
                value={keywordInput}
                onChange={(e) => setKeywordInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    applySearch()
                    setFiltersOpen(false)
                  }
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
              <button
                type="button"
                onClick={() => {
                  applySearch()
                  setFiltersOpen(false)
                }}
              >
                Search
              </button>

              <button type="button" className="secondary" onClick={clearAllFilters}>Reset</button>
            </div>
          </div>
        </aside>

        <main className="archive-main">
          <ul className="results">
            {pageImages.map((image) => (
              <li key={image.id ?? image.url}>
                <button type="button" onClick={() => open(image)}>
                  <img
                    src={image.url}
                    alt={image.name}
                    loading="lazy"   
                  />
                </button>
              </li>
            ))}
          </ul>

          <div className="results-footer">
            <div className="results-meta">
              {searchError
                ? <span className="tag-error" role="alert">{searchError}</span>
                : <span>{total} image{total === 1 ? '' : 's'}</span>}
            </div>

            <div className="pager">
              <button type="button" disabled={page === 0} onClick={() => setPage(page - 1)}>Prev</button>
              {pageNumbers.map((number) => (
                <button type="button" key={number} className={number === page ? 'on' : ''} onClick={() => setPage(number)}>
                  {number + 1}
                </button>
              ))}
              <button type="button" disabled={page >= totalPages - 1} onClick={() => setPage(page + 1)}>Next</button>
            </div>
          </div>
        </main>
      </div>

      <dialog ref={dialog} onClick={() => dialog.current.close()}>
        {big && (
            <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="modal-top">
              {big.original_url && (
                <a className="download" href={big.original_url} download>
                  Download Original 4K
                </a>
              )}
              <button
                type="button"
                className="secondary modal-close"
                aria-label="Close"
                onClick={() => dialog.current.close()}
              >
                ×
              </button>
            </div>


            <div className={`modal-body${user || isAdmin ? ' has-sidebar' : ''}`}>
              {(user || isAdmin) && (
                <aside className="modal-sidebar">
                  {user && (
                    <div className="modal-sidebar-section">
                      <h3>Add Tags</h3>
                      <TagAdder
                        key={`${big.id}:${(big.tags ?? []).join(',')}`}
                        image={big}
                        canRemove={isAdmin}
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
                <img src={big.original_url || big.url} alt={big.name} />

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
      <Footer />
    </div>
  )
}

export default Search