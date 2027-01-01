import { useCallback, useEffect, useState } from 'react'
import { Link, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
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

export default function App() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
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
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/cards" element={<CardsPage />} />
          <Route path="/changes" element={<ChangesPage />} />
          <Route path="/find" element={<FindPage />} />
          <Route path="/people/:id" element={<PersonPage />} />
          <Route path="*" element={<AreaPage />} />
        </Routes>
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
