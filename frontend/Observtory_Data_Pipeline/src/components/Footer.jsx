// Copyright (C) 2026 University of Wisconsin Whitewater
// SPDX-License-Identifier: GPL-3.0-only
// See LICENSE in the project root for license terms.

import './Footer.css'

const repositoryUrl = 'https://github.com/Jqkeyyy/Observatory-Data-Pipeline'
const licenseUrl = `${repositoryUrl}/blob/main/LICENSE`

function Footer() {
  return (
    <footer className="site-footer">
      <p>Copyright (C) 2026 University of Wisconsin Whitewater.</p>
      <p>
        No warranty is provided. You may redistribute under the terms of{' '}
        <a href={licenseUrl}>GPL-3.0-only</a>.
      </p>
      <nav className="site-footer-links" aria-label="Project links">
        <a href={licenseUrl}>License</a>
        <a href={repositoryUrl}>Source code</a>
      </nav>
    </footer>
  )
}

export default Footer
