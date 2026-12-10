import './Footer.css'

const licenseUrl = 'https://github.com/Jqkeyyy/Observatory-Data-Pipeline/blob/main/Licenses/LICENSE'

function Footer() {
  return (
    <footer className="site-footer">
      <p>Copyright (C) 2026 University of Wisconsin Whitewater.</p>
      <p>
        You may redistribute under the terms of {'  '}
        <a href={licenseUrl}>GPL-3.0-only</a>.
      </p>
      <nav className="site-footer-links" aria-label="Project links">
        <a href={licenseUrl}>License</a>
      </nav>
    </footer>
  )
}

export default Footer
