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
const perPage = 25
const pendingReviewTag = 'pending-review'

function formatTagLabel(tag, labelMap) {
  const norm = normalizeTag(tag)
  if (norm === pendingReviewTag) return 'Under review'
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
  customTag,
  onCustomTagChange,
  lockedTags = [],
}) {
  const [filterText, setFilterText] = useState('')
  const selectedSet = new Set(selectedTags.map(normalizeTag).filter(Boolean))
  const lockedSet = new Set(lockedTags.map(normalizeTag).filter(Boolean))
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
            onClick={() => onChange(selectedTags.filter((tag) => lockedSet.has(normalizeTag(tag))))}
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
        aria-label={onCustomTagChange ? 'Edit image tags' : 'Filter by tags'}
      >
        {visibleOptions.length === 0 ? (
          <div className="sidebar-tag-empty">No matching tags</div>
        ) : (
          visibleOptions.map((opt) => {
            const norm = normalizeTag(opt)
            const checked = selectedSet.has(norm)
            return (
              <label
                key={norm}
                className="sidebar-tag-item"
              >
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={disabled || lockedSet.has(norm)}
                  onChange={() => toggleTag(norm)}
                />
                <span>{formatTagLabel(norm, labelMap)}</span>
              </label>
            )
          })
        )}
        {onCustomTagChange && (
          <div className="sidebar-tag-custom">
            <input
              type="text"
              className="sidebar-tag-custom-input"
              aria-label="Optional custom tag"
              value={customTag}
              onChange={(e) => onCustomTagChange(e.target.value)}
              placeholder="Optional custom tag..."
              disabled={disabled}
            />
          </div>
        )}
      </div>
    </div>
  )
}

// The parent gives this a key made of the image id, title, and tags,
// so the form starts fresh whenever another image opens or changes are saved.
function TagAdder({ image, availableTags, labelMap, onUpdated, canEditTags, canRemoveTags }) {
  const currentTitle = image.title || image.name || ''
  const [title, setTitle] = useState(currentTitle)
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

  const hasTagChanges = canEditTags && (
    nextTags.length !== existingNormalized.length ||
    nextTags.some((t, idx) => t !== existingNormalized[idx])
  )
  const nextTitle = title.trim()
  const hasTitleChanges = nextTitle !== currentTitle
  const hasChanges = hasTagChanges || hasTitleChanges

  const allOptions = Array.from(
    new Set([
      ...(availableTags ?? []).map(normalizeTag).filter(Boolean),
      ...existingNormalized,
    ])
  )

  async function handleSaveChanges(e) {
    e.preventDefault()
    if (!hasChanges || !nextTitle) return

    setSaving(true)
    setError('')

    try {
      const updates = {}
      if (hasTitleChanges) updates.title = nextTitle
      if (canEditTags && hasTagChanges) updates.tags = nextTags

      const res = await fetch(`/api/images/${image.id}`, {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updates),
      })

      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        throw new Error(data.error || data.detail || `Request failed (${res.status})`)
      }

      onUpdated(data)
    } catch (err) {
      setError(err.message || 'Could not save image changes.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="tag-form" onSubmit={handleSaveChanges}>
      <label className="image-title-label" htmlFor={`image-title-${image.id}`}>Image title</label>
      <input
        id={`image-title-${image.id}`}
        type="text"
        className="tag-custom-input"
        placeholder="Enter an image title..."
        value={title}
        onChange={(e) => {
          setTitle(e.target.value)
          setError('')
        }}
        disabled={saving}
      />

      {canEditTags && (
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
          customTag={customTag}
          lockedTags={canRemoveTags ? [] : existingNormalized}
          onCustomTagChange={(value) => {
            setCustomTag(value)
            setError('')
          }}
        />
      )}

      <button type="submit" className="tag-submit" disabled={saving || !hasChanges || !nextTitle}>
        {saving ? 'Saving...' : 'Save changes'}
      </button>

      {error && <span className="tag-error" role="alert">{error}</span>}
    </form>
  )
}

function mapImage(img) {
  const title = img.title ?? ''
  const target = img.target ?? ''
  const nightOf = img.night_of ?? ''
  return {
    id: img.id,
    title,
    target,
    night_of: nightOf,
    captured_at: img.captured_at ?? '',
    name: title || `${target} ${nightOf}`.trim(),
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
  const [imagesVersion, setImagesVersion] = useState(0)
  const [searchError, setSearchError] = useState('')
  const [tags, setTags] = useState(() => tagChoices.map(normalizeTag))
  const [page, setPage] = useState(0)
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [selectionMode, setSelectionMode] = useState(false)
  const [selectedImageIds, setSelectedImageIds] = useState([])
  const [bulkBusy, setBulkBusy] = useState(false)
  const [bulkError, setBulkError] = useState('')
  const [bulkMessage, setBulkMessage] = useState('')
  const [confirmBulkDelete, setConfirmBulkDelete] = useState(false)

  const labelMap = new Map(tagChoices.map((t) => [normalizeTag(t), t]))
  const isAdmin = user?.role === 'admin'
  const isContributor = isAdmin || user?.role === 'student'
  const isShowingPendingReview = filters.tags.includes(pendingReviewTag)

  function clearSelection() {
    setSelectionMode(false)
    setSelectedImageIds([])
    setBulkError('')
    setBulkMessage('')
    setConfirmBulkDelete(false)
  }

  function applySearch(nextTagsOverride) {
    const activeTags = Array.isArray(nextTagsOverride) ? nextTagsOverride : tagsInput
    clearSelection()
    setPage(0)
    setFilters({
      keyword: keywordInput,
      startDate: startDateInput,
      endDate: endDateInput,
      tags: activeTags,
    })
  }

  function clearAllFilters() {
    clearSelection()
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
  }, [page, filters, imagesVersion])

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

  function handleImageUpdated(imageId, updatedImage) {
    const updatedTags = [].concat(updatedImage.tags ?? [])
    const updatedTitle = updatedImage.title ?? ''
    const updateImage = (image) => ({
      ...image,
      title: updatedTitle,
      name: updatedTitle || `${image.target ?? ''} ${image.night_of ?? ''}`.trim(),
      tags: updatedTags,
    })
    setBig((prev) => (prev && prev.id === imageId ? updateImage(prev) : prev))
    setPageImages((prev) =>
      prev.map((img) => (img.id === imageId ? updateImage(img) : img))
    )
    setTags((prev) => Array.from(new Set([...prev, ...updatedTags.map(normalizeTag)])).filter(Boolean))
  }

  function toggleSelectionMode() {
    if (!isContributor) return
    if (selectionMode) {
      clearSelection()
      return
    }
    setSelectionMode(true)
    setSelectedImageIds([])
    setBulkError('')
    setBulkMessage('')
  }

  function toggleImageSelection(imageId) {
    setBulkError('')
    setBulkMessage('')
    setConfirmBulkDelete(false)
    if (selectedImageIds.includes(imageId)) {
      setSelectedImageIds((current) => current.filter((id) => id !== imageId))
      return
    }
    if (selectedImageIds.length >= 200) {
      setBulkError('You can select up to 200 images at a time.')
      return
    }
    setSelectedImageIds((current) => [...current, imageId])
  }

  function togglePageSelection() {
    const pageIds = pageImages.map((image) => image.id)
    const pageIsSelected = pageIds.length > 0 && pageIds.every((id) => selectedImageIds.includes(id))
    const nextSelection = new Set(selectedImageIds)

    if (pageIsSelected) {
      pageIds.forEach((id) => nextSelection.delete(id))
    } else {
      pageIds.forEach((id) => nextSelection.add(id))
    }

    if (nextSelection.size > 200) {
      setBulkError('You can select up to 200 images at a time.')
      return
    }

    setSelectedImageIds(Array.from(nextSelection))
    setBulkError('')
    setBulkMessage('')
    setConfirmBulkDelete(false)
  }

  async function handleBulkAddTags() {
    const addTags = Array.from(new Set(tagsInput.map(normalizeTag).filter(Boolean))).sort()
    if (!isContributor || !addTags.length || !selectedImageIds.length || bulkBusy) return

    setBulkBusy(true)
    setBulkError('')
    setBulkMessage('')
    try {
      const res = await fetch('/api/images/bulk', {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ image_ids: selectedImageIds, add_tags: addTags }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        throw new Error(data.error || data.detail || `Could not add tag (${res.status})`)
      }
      if (!Array.isArray(data.updated_ids) || data.updated_ids.length !== selectedImageIds.length) {
        throw new Error('The server did not confirm all selected images were updated.')
      }

      const updatedIds = new Set(data.updated_ids)
      setPageImages((current) => current.map((image) => {
        if (!updatedIds.has(image.id)) return image
        return {
          ...image,
          tags: Array.from(new Set([...(image.tags ?? []).map(normalizeTag), ...addTags])).sort(),
        }
      }))
      setBulkMessage(
        `Added ${addTags.length} tag${addTags.length === 1 ? '' : 's'} to ` +
        `${data.updated_ids.length} selected image${data.updated_ids.length === 1 ? '' : 's'}.`
      )
    } catch (err) {
      setBulkError(err.message || 'Could not add the tag to selected images.')
    } finally {
      setBulkBusy(false)
    }
  }

  async function handleBulkApprove() {
    if (!isAdmin || !selectedImageIds.length || bulkBusy) return

    setBulkBusy(true)
    setBulkError('')
    setBulkMessage('')
    try {
      const res = await fetch('/api/images/bulk/approve', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ image_ids: selectedImageIds }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        throw new Error(data.error || data.detail || `Could not approve selected images (${res.status})`)
      }
      if (!Array.isArray(data.approved_ids) || data.approved_ids.length !== selectedImageIds.length) {
        throw new Error('The server did not confirm all selected images were approved.')
      }

      setSelectedImageIds([])
      setConfirmBulkDelete(false)
      setBulkMessage(`Approved ${data.approved_ids.length} image${data.approved_ids.length === 1 ? '' : 's'}.`)
      setImagesVersion((current) => current + 1)
    } catch (err) {
      setBulkError(err.message || 'Could not approve selected images.')
    } finally {
      setBulkBusy(false)
    }
  }

  async function handleBulkDelete() {
    if (!isAdmin || !selectedImageIds.length || bulkBusy) return

    const deletingIds = [...selectedImageIds]
    const deletingSet = new Set(deletingIds)
    const currentPageWillBeEmpty = pageImages.length > 0 &&
      pageImages.every((image) => deletingSet.has(image.id))
    setBulkBusy(true)
    setBulkError('')
    setBulkMessage('')
    try {
      const res = await fetch('/api/images/bulk', {
        method: 'DELETE',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ image_ids: deletingIds }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        throw new Error(data.error || data.detail || `Could not delete selected images (${res.status})`)
      }
      if (!Array.isArray(data.deleted_ids) || data.deleted_ids.length !== deletingIds.length) {
        throw new Error('The server did not confirm all selected images were deleted.')
      }

      const deletedIds = new Set(data.deleted_ids)
      setPageImages((current) => current.filter((image) => !deletedIds.has(image.id)))
      setTotal((current) => Math.max(0, current - data.deleted_ids.length))
      setSelectedImageIds([])
      setConfirmBulkDelete(false)
      setBulkMessage(`Deleted ${data.deleted_ids.length} image${data.deleted_ids.length === 1 ? '' : 's'}.`)
      setImagesVersion((current) => current + 1)
      if (currentPageWillBeEmpty && page > 0) setPage(page - 1)
    } catch (err) {
      setBulkError(err.message || 'Could not delete selected images.')
    } finally {
      setBulkBusy(false)
    }
  }

  async function handleRemoveTag(imageId, currentTags, tagToRemove) {
    if (!isContributor || removingTag) return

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

      handleImageUpdated(imageId, { ...big, tags: data.tags ?? nextTags })
    } catch (err) {
      setDeleteError(err.message || 'Could not remove tag.')
    } finally {
      setRemovingTag('')
    }
  }

  async function handleConfirmDelete() {
    if (!isAdmin || !big || deleting) return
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

      <header className="archive-heading">
        <h1>Observatory Gallery</h1>
        <p>Browse and filter telescope observations from the archive.</p>
      </header>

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
                  if (e.key === 'Enter' && !selectionMode) {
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
                setBulkError('')
                setBulkMessage('')
                if (!selectionMode) applySearch(nextTags)
              }}
              labelMap={labelMap}
              maxHeight={320}
            />

            <div className="filter-actions">
              {isContributor && (
                <button
                  type="button"
                  className="secondary selection-mode-toggle"
                  disabled={bulkBusy}
                  onClick={toggleSelectionMode}
                >
                  {selectionMode ? 'Cancel selection' : 'Select images'}
                </button>
              )}
              <button
                type="button"
                disabled={selectionMode && (
                  bulkBusy || !selectedImageIds.length || !tagsInput.length
                )}
                onClick={() => {
                  if (selectionMode) {
                    handleBulkAddTags()
                    return
                  }
                  applySearch()
                  setFiltersOpen(false)
                }}
              >
                {selectionMode ? (bulkBusy ? 'Adding tags...' : 'Add tags') : 'Search'}
              </button>

              <button
                type="button"
                className="secondary"
                disabled={selectionMode && bulkBusy}
                onClick={clearAllFilters}
              >
                Reset
              </button>
            </div>
          </div>
        </aside>

        <main className="archive-main">
          {isContributor && selectionMode && (
            <div className="selection-controls">
              <div className="selection-toolbar">
                <button
                  type="button"
                  className="secondary selection-page-toggle"
                  disabled={bulkBusy || !pageImages.length}
                  onClick={togglePageSelection}
                >
                  {pageImages.length > 0 && pageImages.every((image) => selectedImageIds.includes(image.id))
                    ? 'Deselect page'
                    : 'Select page'}
                </button>
                <strong className="selection-count">{selectedImageIds.length} selected</strong>
                {selectedImageIds.length === 0 && (
                  <span className="selection-hint">Click images to select them</span>
                )}

                {isAdmin && isShowingPendingReview && selectedImageIds.length > 0 && (
                  <button
                    type="button"
                    className="secondary"
                    disabled={bulkBusy}
                    onClick={handleBulkApprove}
                  >
                    {bulkBusy ? 'Working...' : 'Approve selected'}
                  </button>
                )}

                {isAdmin && selectedImageIds.length > 0 && (
                  confirmBulkDelete ? (
                    <div className="bulk-delete-confirm">
                      <span>Delete {selectedImageIds.length} selected images?</span>
                      <button
                        type="button"
                        className="bulk-delete-button"
                        disabled={bulkBusy}
                        onClick={handleBulkDelete}
                      >
                        {bulkBusy ? 'Deleting...' : 'Confirm delete'}
                      </button>
                      <button
                        type="button"
                        className="selection-cancel"
                        disabled={bulkBusy}
                        onClick={() => setConfirmBulkDelete(false)}
                      >
                        Keep images
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      className="bulk-delete-button"
                      disabled={bulkBusy}
                      onClick={() => setConfirmBulkDelete(true)}
                    >
                      Delete selected
                    </button>
                  )
                )}
              </div>
              {bulkError && <p className="bulk-feedback error" role="alert">{bulkError}</p>}
              {bulkMessage && <p className="bulk-feedback" role="status">{bulkMessage}</p>}
            </div>
          )}

          <ul className="results">
            {pageImages.map((image) => (
              <li
                key={image.id ?? image.url}
                className={selectionMode && selectedImageIds.includes(image.id) ? 'is-selected' : ''}
              >
                <button
                  type="button"
                  aria-label={selectionMode
                    ? `${selectedImageIds.includes(image.id) ? 'Deselect' : 'Select'} image: ${image.name || 'Untitled image'}`
                    : `Open image: ${image.name || 'Untitled image'}`}
                  aria-pressed={selectionMode ? selectedImageIds.includes(image.id) : undefined}
                  onClick={() => {
                    if (selectionMode) toggleImageSelection(image.id)
                    else open(image)
                  }}
                >
                  <img
                    src={image.url}
                    alt=""
                    loading="lazy"   
                  />
                  {selectionMode && (
                    <span className="selection-indicator" aria-hidden="true">
                      {selectedImageIds.includes(image.id) ? '✓' : ''}
                    </span>
                  )}
                </button>
                <span className="result-title" title={image.name || 'Untitled image'}>
                  {image.name || 'Untitled image'}
                </span>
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

      <dialog
        ref={dialog}
        onClick={(event) => {
          const target = event.target
          const clickedContent = target instanceof Element &&
            target.closest('.modal-sidebar, .modal-viewer img, .tag-chip, .download, button, input, label, a')
          if (!clickedContent) dialog.current.close()
        }}
      >
        {big && (
            <div className="modal-content">
            <div className="modal-top">
              {big.original_url && (
                <a className="download" href={big.original_url} download>
                  Download Original 4K
                </a>
              )}
            </div>


            <div className={`modal-body${isAdmin ? ' has-sidebar' : ''}`}>
              {isContributor && (
                <aside className="modal-sidebar">
                  <div className="modal-sidebar-section">
                    <h3>Edit Image</h3>
                    <TagAdder
                      key={`${big.id}:${big.title ?? ''}:${(big.tags ?? []).join(',')}`}
                      image={big}
                      canEditTags={isContributor}
                      canRemoveTags={isAdmin}
                      availableTags={tags}
                      labelMap={labelMap}
                      onUpdated={(updatedImage) => handleImageUpdated(big.id, updatedImage)}
                    />
                  </div>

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