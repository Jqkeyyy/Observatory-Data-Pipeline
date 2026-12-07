import heroImg from './assets/logoMain.jpg'
import './App.css'
import { Navbar } from './components'
import { useEffect, useState } from 'react'
{/*import Login from './Login.jsx'*/}

function normalizeTag(value) {
  return String(value ?? '').trim().toLowerCase()
}

function App() {
  // Pull in featured images for the carousel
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
    <>
      <Navbar />

      {/*Center of landing page. Introduces the website and purpose */}
      <section id="center">
        <div>
          <h1>Whitewater Observatory Archive</h1>
        </div>

        {/* login moving to separate login and signup page
        <Login />*/}
      </section>

      <section className="carousel-section">
        <div className="carousel">
          <div className="carousel-move">
            {images.map(({ id, name, url }) => (
              <img key={id ?? url} src={url} alt={name} />
            ))}
          </div>
          <div aria-hidden className="carousel-move">
            {images.map(({ id, name, url }) => (
              <img key={id ?? url} src={url} alt={name} />
            ))}
          </div>
        </div>

      {/*Center of landing page. Introduces the website and purpose */}
      <section id="center">
        <div>
          <h1>Whitewater Observatory Archive</h1>
        </div>

      <button
        id="searchButton"
        type="button"
        className="search"
        onClick={() => { location.href = '/search.html' }}
      >
        Explore Archive
      </button>
      </section>
      </section>
    </>
  )
}

export default App