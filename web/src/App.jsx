import { createContext, useContext, useEffect, useState } from 'react'
import { isPreview, onWaiting } from './api.js'
import Attack from './pages/Attack.jsx'
import How from './pages/How.jsx'
import Results from './pages/Results.jsx'
import Test from './pages/Test.jsx'
import Try from './pages/Try.jsx'

const PAGES = [
  { path: '/', name: 'Try it', page: Try },
  { path: '/attack', name: 'Attack it', page: Attack },
  { path: '/test', name: 'Take the test', page: Test },
  { path: '/results', name: 'Results', page: Results },
  { path: '/how', name: 'How it works', page: How },
]

const REPOSITORY = import.meta.env.VITE_REPOSITORY

// The preview is one file with no server behind it, so its pages live after the # instead.
const BASE = import.meta.env.BASE_URL.replace(/\/$/, '')
const here = () => (isPreview ? `/${window.location.hash.slice(1)}` : window.location.pathname.slice(BASE.length).replace(/\/+$/, '') || '/')
const href = (path) => (isPreview ? `#${path.slice(1)}` : BASE + path)

const Place = createContext({ path: '/', go: () => {} })
export const usePlace = () => useContext(Place)

export function Link({ to, children, ...rest }) {
  const { path, go } = usePlace()
  const follow = (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button) return
    event.preventDefault()
    go(to)
  }
  return <a href={href(to)} aria-current={path === to ? 'page' : undefined} onClick={follow} {...rest}>{children}</a>
}

function Waking() {
  const [shown, setShown] = useState(false)
  useEffect(() => {
    let timer
    const stop = onWaiting((waiting) => {
      clearTimeout(timer)
      if (waiting) timer = setTimeout(() => setShown(true), 1200)
      else setShown(false)
    })
    return () => {
      clearTimeout(timer)
      stop()
    }
  }, [])
  return shown && <p className="waking" role="status">The server was asleep. It's waking up now, which takes about a minute.</p>
}

export default function App() {
  const [path, setPath] = useState(here)
  const [lang, setLang] = useState('en')
  useEffect(() => {
    const moved = () => setPath(here())
    window.addEventListener('popstate', moved)
    window.addEventListener('hashchange', moved)
    return () => {
      window.removeEventListener('popstate', moved)
      window.removeEventListener('hashchange', moved)
    }
  }, [])
  const go = (to) => {
    if (isPreview) window.location.hash = to.slice(1)
    else window.history.pushState(null, '', href(to))
    setPath(to)
    window.scrollTo(0, 0)
  }
  const current = PAGES.find((p) => p.path === path) ?? PAGES[0]
  // People who arrive through the tester link should see the test and nothing else.
  const testerLink = !isPreview && current.path === '/test' && new URLSearchParams(window.location.search).has('k')
  useEffect(() => {
    document.title = testerLink ? 'Would you notice a wrong order?' : current.path === '/' ? 'PayFence' : `${current.name} | PayFence`
  }, [current, testerLink])
  const Page = current.page
  return (
    <Place.Provider value={{ path: current.path, go }}>
      {!testerLink && (
        <header className="top">
          <Link to="/" className="brand" aria-label="PayFence, first page">PayFence</Link>
          <nav aria-label="Pages">
            {PAGES.map((p) => <Link key={p.path} to={p.path}>{p.name}</Link>)}
          </nav>
        </header>
      )}
      <main><Page key={current.path} lang={lang} setLang={setLang} /></main>
      {!testerLink && <Waking />}
      {!testerLink && (
        <footer>
          <p>A student project for ForgeHacks, December 2026. Every shop, product, address and payment here is made up.</p>
          {REPOSITORY && <p><a href={REPOSITORY}>Read the code</a></p>}
        </footer>
      )}
    </Place.Provider>
  )
}
