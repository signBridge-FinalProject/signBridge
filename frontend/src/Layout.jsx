import { useLayoutEffect, useRef } from 'react'
import { NavLink, Outlet, useFetcher, useMatches, useLocation } from 'react-router'

export function Layout() {
  const signout = useFetcher()
  const demo = useMatches().some(route => route.id === 'demo')
  const { pathname } = useLocation()
  const previousPath = useRef(pathname)
  const main = useRef(null)

  useLayoutEffect(() => {
    const heading = main.current.querySelector('h1')
    document.title = heading.textContent + ' · SignBridge-TR'
    if (previousPath.current !== pathname) {
      heading.focus()
      window.scrollTo(0, 0)
    }
    previousPath.current = pathname
  }, [pathname])

  return (
    <>
      <a className="skip-link" href="#icerik" onClick={event => {
        // Keep the skip target out of history so Back restores the route heading.
        event.preventDefault()
        main.current.focus()
      }}>Ana içeriğe geç</a>
      <header className="masthead">
        <div className="wrap header-inner">
          <span className="wordmark"><img src="/icon-192.png" alt="" />SignBridge</span>
          <nav aria-label="Ana gezinme">
            <NavLink to="/" end>Başlangıç</NavLink>
            <NavLink to="/klavye">Klavye</NavLink>
            <NavLink to="/kurulum">Kurulum</NavLink>
            {demo && <signout.Form action="/cikis" method="post">
              <button className="nav-logout" disabled={signout.state !== 'idle'}>Çıkış yap</button>
            </signout.Form>}
          </nav>
        </div>
      </header>
      <main id="icerik" ref={main} tabIndex={-1} className="wrap">
        {demo && signout.data && <p role="alert">{signout.data}</p>}
        <Outlet />
      </main>
      <footer className="wrap footer"><span>SignBridge-TR</span>Yaşar Üniversitesi</footer>
    </>
  )
}
