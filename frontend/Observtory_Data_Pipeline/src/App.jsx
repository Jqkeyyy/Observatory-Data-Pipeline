import logoImg from './assets/observlogo.png'
import heroImg from './assets/logoMain.jpg'
import './App.css'
import AuthLinks from './AuthLinks.jsx'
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
      {/*Navigation bar that will sit at the top of every page to navigate from page to page. */}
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
      </section>

      <button
        id="searchButton"
        type="button"
        className="search"
        onClick={() => { location.href = '/search.html' }}
      >
        Explore Archive
      </button>
    </>
  )
}

export default App