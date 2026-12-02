import './App.css'
import { Navbar } from './components/index.js'
import { useEffect, useState } from 'react'

function normalizeTag(value) {
  return String(value ?? '').trim().toLowerCase()
}

function App() {
  const [images, setImages] = useState([])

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
          Array.isArray(img.tags) && img.tags.some((t) => normalizeTag(t) === 'featured')
        )
        setImages(
          featured.slice(0, 10).map((img) => ({
            id: img.id,
            name: `${img.target ?? ''} - ${img.night_of ?? ''}`.trim(),
            url: img.url,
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

  return (
    <div className="landing-hero">
      <div className="hero-bg-carousel" aria-hidden="true">
        <div className="carousel">
          <div className="carousel-move">
            {images.map(({ id, name, url }) => (
              <img key={id ?? url} src={url} alt={name} />
            ))}
          </div>
          <div className="carousel-move">
            {images.map(({ id, name, url }) => (
              <img key={`dup-${id ?? url}`} src={url} alt="" />
            ))}
          </div>
        </div>
      </div>

      <div className="hero-scrim" aria-hidden="true" />

      <div className="hero-foreground">
        <Navbar />

        <main className="hero-content">
          {/* Center of landing page. Introduces the website and purpose */}
          <section id="center">
            <h1>Whitewater Observatory Archive</h1>
          </section>

          <button
            id="searchButton"
            type="button"
            className="search"
            onClick={() => { location.href = '/explore.html' }}
          >
            Explore Archive
          </button>
        </main>
      </div>
    </div>
  )
}

export default App