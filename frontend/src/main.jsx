import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'

const pageLoaders = {
  home: () => import('./pages/HomePage.jsx'),
  search: () => import('./pages/SearchPage.jsx'),
  admin: () => import('./pages/AdminPage.jsx'),
  signin: () => import('./pages/SignInPage.jsx'),
}

async function mountPage() {
  const root = document.querySelector('[data-page]')
  if (!root) throw new Error('Missing page root with a data-page attribute')

  const loadPage = pageLoaders[root.dataset.page]
  if (!loadPage) throw new Error(`Unknown page: ${root.dataset.page}`)

  const { default: Page } = await loadPage()
  createRoot(root).render(
    <StrictMode>
      <Page />
    </StrictMode>,
  )
}

mountPage()
