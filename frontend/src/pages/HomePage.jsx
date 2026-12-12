import { useEffect, useState } from 'react'
import { Navbar } from '../components'
import './HomePage.css'

function normalizeTag(value) {
  return String(value ?? '').trim().toLowerCase()
}

function HomePage() {
  const [images, setImages] = useState([])
  const [activeIndex, setActiveIndex] = useState(0)
  const [isPaused, setIsPaused] = useState(false)
  const [previewFallbackIds, setPreviewFallbackIds] = useState([])
  const [unavailableImageIds, setUnavailableImageIds] = useState([])

  useEffect(() => {
    const controller = new AbortController()

    fetch('/api/images?tag=featured&limit=10&offset=0', { signal: controller.signal })
      .then((res) => {
        if (!res.ok) throw new Error(`Server said ${res.status}`)
        return res.json()
      })
      .then((data) => {
        if (!Array.isArray(data)) {
          setImages([])
          return
        }

        const featured = data.filter((img) =>
          Array.isArray(img.tags) && img.tags.some((tag) => normalizeTag(tag) === 'featured')
        )
        setImages(
          featured.slice(0, 10).map((img) => ({
            id: img.id,
            name: img.title || [img.target, img.night_of].filter(Boolean).join(' · '),
            url: img.url,
            originalUrl: img.original_url,
          }))
        )
      })
      .catch((err) => {
        if (err.name !== 'AbortError') {
          console.error('Could not load featured images:', err)
        }
      })

    return () => controller.abort()
  }, [])

  useEffect(() => {
    const motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)')
    const updateMotionPreference = () => setIsPaused(motionPreference.matches)

    updateMotionPreference()
    motionPreference.addEventListener('change', updateMotionPreference)
    return () => motionPreference.removeEventListener('change', updateMotionPreference)
  }, [])

  useEffect(() => {
    if (images.length < 2 || isPaused) return undefined

    const intervalId = window.setInterval(() => {
      setActiveIndex((index) => (index + 1) % images.length)
    }, 12000)

    return () => window.clearInterval(intervalId)
  }, [images.length, isPaused])

  const activeImage = images[activeIndex]
  const usesPreview = activeImage && previewFallbackIds.includes(activeImage.id)
  const imageUrl = activeImage
    ? (usesPreview ? activeImage.url : activeImage.originalUrl || activeImage.url)
    : null
  const activeImageUnavailable = activeImage && unavailableImageIds.includes(activeImage.id)

  function handleImageError() {
    if (
      activeImage.originalUrl &&
      imageUrl === activeImage.originalUrl &&
      activeImage.url !== activeImage.originalUrl
    ) {
      setPreviewFallbackIds((ids) => [...new Set([...ids, activeImage.id])])
      return
    }

    setUnavailableImageIds((ids) => [...new Set([...ids, activeImage.id])])
  }

  return (
    <div className="home-page">
      <Navbar />
      <main className="home-main">
        <section className="home-hero" aria-label="Featured observatory images">
          <div className="home-hero-media" aria-hidden="true">
            {activeImage && !activeImageUnavailable && (
              <img
                key={`${activeImage.id}-${imageUrl}`}
                className="home-hero-image"
                src={imageUrl}
                alt=""
                onError={handleImageError}
              />
            )}
          </div>
          <div className="home-hero-content">
            <p className="home-hero-kicker">
              <span aria-hidden="true" />
              UW-Whitewater Observatory
            </p>
            <h1 className="home-hero-title">
              Campus research,
              <span>open to everyone.</span>
            </h1>
            <p className="home-hero-description">
              Explore UW Whitewater's campus observatory activities and telescope observations.
            </p>
            <a className="home-hero-cta" href="/search.html">
              Explore Gallery
              <span aria-hidden="true">→</span>
            </a>
          </div>

          {activeImage && (
            <div className="home-hero-caption" aria-live="polite">
              <span>Featured observation</span>
              <strong>{activeImage.name || 'Whitewater Observatory'}</strong>
            </div>
          )}

          {images.length > 1 && (
            <div className="home-hero-controls" aria-label="Featured image controls">
              <div className="home-hero-indicators">
                {images.map((image, index) => (
                  <button
                    key={image.id ?? image.url}
                    className={`home-hero-indicator${index === activeIndex ? ' is-active' : ''}`}
                    type="button"
                    aria-label={`Show featured image ${index + 1} of ${images.length}`}
                    aria-pressed={index === activeIndex}
                    onClick={() => setActiveIndex(index)}
                  >
                    <span />
                  </button>
                ))}
              </div>
              <button
                className="home-hero-toggle"
                type="button"
                onClick={() => setIsPaused((paused) => !paused)}
                aria-label={isPaused ? 'Resume image rotation' : 'Pause image rotation'}
              >
                {isPaused ? 'Play' : 'Pause'}
              </button>
            </div>
          )}
        </section>
      </main>
    </div>
  )
}

export default HomePage
