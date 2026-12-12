import AuthLinks from './AuthLinks.jsx'
import './Navbar.css'

function Navbar() {
  const isHomePage = location.pathname === '/' || location.pathname === '/index.html'

  return (
    <nav className="navbar" aria-label="Main navigation">
      <div className="nav-links">
        {!isHomePage && <a id="Home" href="/">Home</a>}
        {location.pathname !== '/search.html' && <a id="Gallery" href="/search.html">Gallery</a>}
        <AuthLinks />
      </div>
    </nav>
  )
}

export default Navbar
