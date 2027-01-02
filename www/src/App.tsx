import { useCallback, useEffect, useState } from 'react'
import { Link, Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom'
import { SITE_NAME } from '../../src/site'
import { LookupModal, Omnibar, ShortcutsModal, SpeedDial, useActions, useHotkeysContext, type SpeedDialAction } from 'use-kbd'
import { GitHubIcon, ThemeIcon } from './components/icons'
import { Search } from './components/Search'
import AreaPage from './pages/AreaPage'
import CardsPage from './pages/CardsPage'
import ChangesPage from './pages/ChangesPage'
import FindPage from './pages/FindPage'
import Home from './pages/Home'
import PersonPage from './pages/PersonPage'
import { useQuery } from '@tanstack/react-query'
import { Loading, PageErrorBoundary } from './components/bits'
import { personQuery, useAreas } from './lib/api'

export const REPO = 'https://github.com/hudcostreets/electeds'

const THEMES = ['system', 'light', 'dark']

function useTheme() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme ?? 'system')
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('theme', theme)
  }, [theme])
  const cycle = useCallback(() => setTheme(t => THEMES[(THEMES.indexOf(t) + 1) % THEMES.length]), [])
  return { theme, cycle }
}

/** People's pages were at `/people/<id>`. */
function OldPersonPath() {
  const { id = '' } = useParams()
  const { search, hash } = useLocation()
  return <Navigate to={`/${id}${search}${hash}`} replace />
}

/**
 * An area's page (`/nj/hudson`; `/nj` and `/port-district` at the top), else a person's (`/declan-oscanlon`): no one's
 * page path is a top-level area's (`electeds/paths.py`).
 */
function PathPage() {
  const path = decodeURIComponent(useLocation().pathname).replace(/^\/+|\/+$/g, '')
  const top = !path.includes('/')
  const areas = useAreas()
  // Fetch the person while the list of areas loads: most top-level paths are people's.
  useQuery({ ...personQuery(path), enabled: top && !areas.data })
  if (!top || areas.error) return <AreaPage />
  if (!areas.data) return <Loading />
  return areas.data.areas.some(a => a.path === path) ? <AreaPage /> : <PersonPage slug={path} />
}

export default function App() {
  const navigate = useNavigate()
  const { pathname, search } = useLocation()
  const { theme, cycle } = useTheme()
  const { openOmnibar } = useHotkeysContext()
  useEffect(() => {
    window.scrollTo(0, 0)  // returns a promise in newer browsers, which React would call as the effect's cleanup
  }, [pathname])

  const go = (label: string, key: string, path: string) =>
    ({ label, group: 'Go to', defaultBindings: [`g ${key}`], handler: () => navigate(path) })
  useActions({
    'nav:home': go('Home', 'h', '/'),
    'nav:find': go('Look up an address', 'a', '/find'),
    'nav:nj': go('New Jersey', 'n', '/nj'),
    'nav:hudson': go('Hudson County', 'u', '/nj/hudson'),
    'nav:changes': go('Recent changes', 'c', '/changes'),
    'theme:cycle': { label: 'Cycle theme', group: 'View', defaultBindings: ['shift+t'], handler: cycle },
  })
  const actions: SpeedDialAction[] = [
    { key: 'github', label: 'GitHub', icon: <GitHubIcon />, href: REPO },
    { key: 'theme', label: `Theme: ${theme} (Shift+T)`, icon: <ThemeIcon />, onClick: cycle },
  ]

  return (
    <>
      <header className="site">
        <Link to="/" className="brand">{SITE_NAME}</Link>
        <nav>
          <Link to="/find">Look up</Link>
          <Link to="/nj">New Jersey</Link>
          <Link to="/nj/hudson">Hudson</Link>
          <Link to="/changes">Changes</Link>
        </nav>
        <button type="button" className="search" onClick={openOmnibar}>
          Search <span className="wide">places and people <kbd>⌘K</kbd></span>
        </button>
      </header>
      <main>
        <PageErrorBoundary resetKey={`${pathname}${search}`}>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/cards" element={<CardsPage />} />
            <Route path="/changes" element={<ChangesPage />} />
            <Route path="/find" element={<FindPage />} />
            <Route path="/people/:id" element={<OldPersonPath />} />
            <Route path="*" element={<PathPage />} />
          </Routes>
        </PageErrorBoundary>
      </main>
      <footer className="site">
        <p>
          Compiled by <a href="https://hudcostreets.org">Hudson County Complete Streets</a> from government rosters, election results and news reports, listed on each official’s page.
          {' '}See something wrong? <a href={`${REPO}/issues/new`}>Report it</a>.
        </p>
        <p>Data: <a href={`${REPO}#endpoints`}>JSON API</a> · <a href={`${REPO}/tree/main/data`}>source files</a></p>
      </footer>
      <Search />
      <Omnibar placeholder="Search places and people…" />
      <ShortcutsModal editable />
      <LookupModal />
      <SpeedDial actions={actions} chevronMode="badge" />
    </>
  )
}
