import AuthLinks from './AuthLinks.jsx'
import './Navbar.css'

function Navbar() {
  const pathname = window.location.pathname
  const isHomePage = pathname === '/' || pathname === '/index.html'
  const isGalleryPage = pathname === '/search.html'
  const currentUrl = pathname + window.location.search

  return (
    <nav className="navbar" aria-label="Main navigation">
      <div className="nav-links">
        {!isHomePage && <a id="Home" href="/">Home</a>}
        {!isGalleryPage && <a id="Gallery" href="/search.html">Gallery</a>}
        <AuthLinks pathname={pathname} currentUrl={currentUrl} />
      </div>
    </nav>
  )
}

export default Navbar
