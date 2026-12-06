import logoImg from '../assets/observlogo.png'
import AuthLinks from '../AuthLinks.jsx'
import './Navbar.css'

function Navbar() {
  return (
    <nav className="navbar" aria-label="Main navigation">
      <a className="nav-logo" href="/" aria-label="Whitewater Observatory home">
        <img src={logoImg} className="nav-logo-img" alt="UWW Observatory logo" />
        Whitewater Observatory
      </a>

      <div className="nav-links">
        <a id="Home" href="/">Home</a>
        <a id="Search" href="/search.html">Search</a>
        <AuthLinks />
      </div>
    </nav>
  )
}

export default Navbar
