import { useEffect, useRef, useState } from 'react'
import './ArchiveUpload.css'

const MIN_PREVIEW_PIXELS = 960 * 540
const MAX_UPLOAD_IMAGES = 100
const MAX_UPLOAD_BYTES = 2_500_000_000
const MAX_IMAGE_BYTES = 256 * 1024 * 1024
const JPEG_EXTENSION = /\.jpe?g$/i
const ZIP_EXTENSION = /\.zip$/i

function ArchiveUpload({ onUploaded }) {
  const fileInput = useRef(null)
  const selectionVersion = useRef(0)
  const fallbackTimer = useRef(null)
  const [files, setFiles] = useState([])
  const [fallbackCapturedAt, setFallbackCapturedAt] = useState('')
  const [needsFallback, setNeedsFallback] = useState(false)
  const [busy, setBusy] = useState(false)
  const [validating, setValidating] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [lowResolutionFiles, setLowResolutionFiles] = useState([])
  const [qualityWarningIsPostUpload, setQualityWarningIsPostUpload] = useState(false)
  const [isDragging, setIsDragging] = useState(false)

  useEffect(() => () => {
    if (fallbackTimer.current) clearTimeout(fallbackTimer.current)
  }, [])

  async function selectFiles(fileList) {
    const currentSelection = ++selectionVersion.current
    const selectedFiles = Array.from(fileList)
    if (fallbackTimer.current) clearTimeout(fallbackTimer.current)
    if (fileInput.current) fileInput.current.value = ''
    setFiles([])
    setFallbackCapturedAt('')
    setNeedsFallback(false)
    setValidating(false)
    setError('')
    setMessage('')
    setLowResolutionFiles([])
    setQualityWarningIsPostUpload(false)
    if (!selectedFiles.length) {
      return
    }

    if (selectedFiles.length > MAX_UPLOAD_IMAGES) {
      setError('Select at most 100 images per upload.')
      return
    }
    if (selectedFiles.reduce((total, file) => total + file.size, 0) > MAX_UPLOAD_BYTES) {
      setError('The upload must be smaller than 2.5 GB.')
      return
    }

    const zipFiles = selectedFiles.filter((file) => ZIP_EXTENSION.test(file.name))
    if (zipFiles.length) {
      if (selectedFiles.length !== 1) {
        setError('Select one ZIP archive or one or more JPG images, not both.')
        return
      }
      setFiles(selectedFiles)
      await uploadSelected(selectedFiles, '')
      return
    }

    const invalidFiles = selectedFiles.filter((file) => !JPEG_EXTENSION.test(file.name))
    if (invalidFiles.length) {
      setError('Only JPG/JPEG images or a single ZIP archive are accepted.')
      return
    }
    if (selectedFiles.some((file) => file.size > MAX_IMAGE_BYTES)) {
      setError('Each JPG must be at most 256 MiB.')
      return
    }

    setValidating(true)
    const lowResolution = []
    for (const file of selectedFiles) {
      let bitmap
      try {
        bitmap = await createImageBitmap(file)
      } catch {
        if (currentSelection === selectionVersion.current) {
          setError(`${file.name} could not be read as a JPG image.`)
          setValidating(false)
        }
        return
      }

      try {
        if (bitmap.width * bitmap.height < MIN_PREVIEW_PIXELS) {
          lowResolution.push(file.name)
        }
      } finally {
        bitmap.close()
      }
      if (currentSelection !== selectionVersion.current) return
    }

    if (currentSelection !== selectionVersion.current) return
    setFiles(selectedFiles)
    setLowResolutionFiles(lowResolution)
    setValidating(false)
    await uploadSelected(selectedFiles, '')
  }

  async function uploadSelected(selectedFiles, fallbackTime) {
    if (!selectedFiles.length || busy) return

    const formData = new FormData()
    if (ZIP_EXTENSION.test(selectedFiles[0].name)) {
      formData.append('archive', selectedFiles[0])
    } else {
      selectedFiles.forEach((file) => formData.append('images', file))
      if (fallbackTime) formData.append('fallback_captured_at', fallbackTime)
    }

    setBusy(true)
    setError('')
    setMessage('')
    try {
      const response = await fetch('/api/sessions/jobs/admin-upload', {
        method: 'POST',
        credentials: 'same-origin',
        body: formData,
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) {
        if (data.error?.includes('no EXIF capture time')) {
          setNeedsFallback(true)
          setError('Some JPGs have no EXIF capture time. Choose a fallback date and time to continue.')
          return
        }
        throw new Error(data.error || `Upload failed (${response.status})`)
      }

      setMessage(data.message || `Uploaded ${data.images_added} images.`)
      setFiles([])
      setFallbackCapturedAt('')
      setNeedsFallback(false)
      setLowResolutionFiles(data.low_resolution_images || [])
      setQualityWarningIsPostUpload(true)
      if (fileInput.current) fileInput.current.value = ''
      onUploaded?.()
    } catch (uploadError) {
      setError(uploadError.message || 'Could not upload the selected files.')
    } finally {
      setBusy(false)
    }
  }

  function handleFallbackChange(event) {
    const value = event.target.value
    setFallbackCapturedAt(value)
    if (fallbackTimer.current) clearTimeout(fallbackTimer.current)
    if (!needsFallback || !value) return

    fallbackTimer.current = setTimeout(() => uploadSelected(files, value), 500)
  }

  return (
    <div className="archive-upload">
      <input
        ref={fileInput}
        className="archive-upload-input"
        type="file"
        accept=".jpg,.jpeg,.zip,image/jpeg,application/zip"
        multiple
        aria-label="Choose JPG images or a ZIP archive"
        disabled={busy || validating}
        onChange={(event) => selectFiles(event.target.files ?? [])}
      />
      <button
        type="button"
        className={`archive-upload-dropzone${isDragging ? ' drag-over' : ''}`}
        disabled={busy || validating}
        onClick={() => fileInput.current?.click()}
        onDragOver={(event) => {
          event.preventDefault()
          if (!busy && !validating) setIsDragging(true)
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) setIsDragging(false)
        }}
        onDrop={(event) => {
          event.preventDefault()
          setIsDragging(false)
          if (!busy && !validating) selectFiles(event.dataTransfer.files)
        }}
      >
        <strong>
          {busy ? 'Uploading...' : validating ? 'Checking JPGs...' : 'Drop JPGs or a ZIP here'}
        </strong>
        <span>or click to browse (up to 100 images and 2.5 GB per upload)</span>
      </button>

      {files.length > 0 && (
        <p className="archive-upload-selection">
          {ZIP_EXTENSION.test(files[0].name)
            ? files[0].name
            : `${files.length} JPG${files.length === 1 ? '' : 's'} selected`}
        </p>
      )}

      {lowResolutionFiles.length > 0 && (
        <p className="archive-upload-warning" role="status">
          Potentially low resolution (below 960×540 equivalent): {lowResolutionFiles.join(', ')}.
          {qualityWarningIsPostUpload
            ? ' These images may appear soft at full size.'
            : ' Upload is still allowed.'}
        </p>
      )}

      {needsFallback && files.length > 0 && !ZIP_EXTENSION.test(files[0].name) && (
        <label className="archive-upload-fallback">
          Fallback capture date/time
          <input
            type="datetime-local"
            value={fallbackCapturedAt}
            disabled={busy}
            onChange={handleFallbackChange}
          />
          <small>Upload will continue automatically after you choose a date and time.</small>
        </label>
      )}

      {busy && <p className="archive-upload-message" role="status">Uploading files...</p>}
      {error && <p className="archive-upload-error" role="alert">{error}</p>}
      {message && <p className="archive-upload-message" role="status">{message}</p>}
    </div>
  )
}

export default ArchiveUpload
