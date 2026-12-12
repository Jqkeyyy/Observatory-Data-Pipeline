import { useEffect, useRef, useState } from 'react'
import { Navbar } from '../components'
import './HomePage.css'

function normalizeTag(value) {
  return String(value ?? '').trim().toLowerCase()
}

function formatDuration(seconds) {
  if (seconds < 60) return `${seconds} second${seconds === 1 ? '' : 's'}`
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes} minute${minutes === 1 ? '' : 's'}`

  const hours = Math.floor(minutes / 60)
  const remainingMinutes = minutes % 60
  const hourLabel = `${hours} hour${hours === 1 ? '' : 's'}`
  return remainingMinutes
    ? `${hourLabel} ${remainingMinutes} minute${remainingMinutes === 1 ? '' : 's'}`
    : hourLabel
}

function cancelDocumentScroll(animationFrame, isAnimating) {
  if (animationFrame.current !== null) {
    cancelAnimationFrame(animationFrame.current)
    animationFrame.current = null
  }
  isAnimating.current = false
}

function animateDocumentScroll(targetY, animationFrame, isAnimating) {
  cancelDocumentScroll(animationFrame, isAnimating)
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    window.scrollTo({ top: targetY, behavior: 'instant' })
    return
  }

  const startY = window.scrollY
  const startTime = performance.now()
  const duration = 950
  isAnimating.current = true

  function animate(now) {
    const progress = Math.min((now - startTime) / duration, 1)
    const eased = progress < 0.5
      ? 4 * progress ** 3
      : 1 - ((-2 * progress + 2) ** 3) / 2
    window.scrollTo({
      top: startY + (targetY - startY) * eased,
      behavior: 'instant',
    })

    if (progress < 1) {
      animationFrame.current = requestAnimationFrame(animate)
    } else {
      window.scrollTo({ top: targetY, behavior: 'instant' })
      animationFrame.current = null
      isAnimating.current = false
    }
  }

  animationFrame.current = requestAnimationFrame(animate)
}

function HomePage() {
  const [images, setImages] = useState([])
  const [upcomingSessions, setUpcomingSessions] = useState(null)
  const [upcomingError, setUpcomingError] = useState('')
  const [activeIndex, setActiveIndex] = useState(0)
  const [isPaused, setIsPaused] = useState(false)
  const [previewFallbackIds, setPreviewFallbackIds] = useState([])
  const [unavailableImageIds, setUnavailableImageIds] = useState([])
  const scrollAnimationFrame = useRef(null)
  const isScrollAnimating = useRef(false)

  useEffect(() => {
    let scrollEndTimer = null
    let previousScrollY = window.scrollY
    let lastScrollDirection = 'down'
    let crossedIntoUpcoming = false

    function cancelAnimation() {
      if (isScrollAnimating.current) {
        cancelDocumentScroll(scrollAnimationFrame, isScrollAnimating)
      }
    }

    function handleScroll() {
      const currentY = window.scrollY
      const upcoming = document.getElementById('upcoming-observations')
      if (!upcoming) return

      const upcomingY = currentY + upcoming.getBoundingClientRect().top
      if (currentY > previousScrollY) lastScrollDirection = 'down'
      else if (currentY < previousScrollY) lastScrollDirection = 'up'

      if (
        !isScrollAnimating.current &&
        previousScrollY < upcomingY &&
        currentY >= upcomingY
      ) {
        crossedIntoUpcoming = true
      }
      previousScrollY = currentY

      window.clearTimeout(scrollEndTimer)
      if (isScrollAnimating.current) return

      scrollEndTimer = window.setTimeout(() => {
        if (isScrollAnimating.current) return

        const scrollY = window.scrollY
        const sectionTop = scrollY + upcoming.getBoundingClientRect().top
        let targetY = null

        if (scrollY > 0 && scrollY < sectionTop) {
          const progress = scrollY / sectionTop
          targetY = lastScrollDirection === 'down'
            ? (progress >= 0.15 ? sectionTop : 0)
            : (progress <= 0.85 ? 0 : sectionTop)
        } else if (crossedIntoUpcoming && scrollY >= sectionTop) {
          targetY = sectionTop
        }
        crossedIntoUpcoming = false

        if (targetY !== null && Math.abs(targetY - scrollY) > 1) {
          animateDocumentScroll(targetY, scrollAnimationFrame, isScrollAnimating)
        }
      }, 140)
    }

    window.addEventListener('scroll', handleScroll, { passive: true })
    window.addEventListener('wheel', cancelAnimation, { passive: true })
    window.addEventListener('touchstart', cancelAnimation, { passive: true })
    window.addEventListener('keydown', cancelAnimation)

    return () => {
      window.clearTimeout(scrollEndTimer)
      window.removeEventListener('scroll', handleScroll)
      window.removeEventListener('wheel', cancelAnimation)
      window.removeEventListener('touchstart', cancelAnimation)
      window.removeEventListener('keydown', cancelAnimation)
      cancelDocumentScroll(scrollAnimationFrame, isScrollAnimating)
    }
  }, [])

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
    const controller = new AbortController()

    fetch('/api/sessions/jobs/upcoming', { signal: controller.signal })
      .then(async (res) => {
        const data = await res.json().catch(() => null)
        if (!res.ok) throw new Error(data?.error || `Server said ${res.status}`)
        if (!Array.isArray(data)) throw new Error('The server returned an invalid upcoming schedule.')
        return data
      })
      .then(setUpcomingSessions)
      .catch((err) => {
        if (err.name !== 'AbortError') {
          console.error('Could not load upcoming sessions:', err)
          setUpcomingError(err.message || 'Could not load upcoming sessions.')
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

  function scrollToUpcoming() {
    const target = document.getElementById('upcoming-observations')
    if (!target) return
    const targetY = window.scrollY + target.getBoundingClientRect().top
    animateDocumentScroll(targetY, scrollAnimationFrame, isScrollAnimating)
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

          <button
            className="home-section-cue"
            type="button"
            aria-label="Scroll to upcoming observations"
            onClick={scrollToUpcoming}
          >
            <span>Upcoming observations</span>
            <svg viewBox="0 0 20 20" aria-hidden="true">
              <path d="M10 3v13m-5-5 5 5 5-5" />
            </svg>
          </button>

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

        <section
          className="home-upcoming"
          id="upcoming-observations"
          aria-labelledby="home-upcoming-title"
        >
          <div className="home-upcoming-inner">
            <div className="home-upcoming-heading">
              <h2 id="home-upcoming-title">Upcoming observations</h2>
            </div>

            {upcomingSessions === null ? (
              <p className="home-upcoming-message" role={upcomingError ? 'alert' : 'status'}>
                {upcomingError || 'Loading upcoming observations...'}
              </p>
            ) : upcomingSessions.length === 0 ? (
              <p className="home-upcoming-message">
                No upcoming sessions are scheduled right now. Check back soon.
              </p>
            ) : (
              <ol className="home-upcoming-list">
                {upcomingSessions.map((session, index) => {
                  const scheduledAt = new Date(session.scheduled_for)
                  const dateLabel = scheduledAt.toLocaleDateString(undefined, {
                    weekday: 'long',
                    month: 'long',
                    day: 'numeric',
                  })
                  const timeLabel = scheduledAt.toLocaleTimeString(undefined, {
                    hour: 'numeric',
                    minute: '2-digit',
                  })

                  return (
                    <li className="home-upcoming-card" key={session.scheduled_for}>
                      <span className="home-upcoming-number">{String(index + 1).padStart(2, '0')}</span>
                      <div>
                        <p className="home-upcoming-card-label">Observation</p>
                        <time dateTime={session.scheduled_for}>
                          <strong>{dateLabel}</strong>
                          <span>{timeLabel}</span>
                        </time>
                        <p className="home-upcoming-duration">
                          About {formatDuration(session.duration_seconds)}
                        </p>
                      </div>
                    </li>
                  )
                })}
              </ol>
            )}
          </div>
        </section>
      </main>
    </div>
  )
}

export default HomePage
