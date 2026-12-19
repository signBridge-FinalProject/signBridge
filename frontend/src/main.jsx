import { Login, login, logout, requireSession } from './session'
import { createRoot } from 'react-dom/client'
import { replace, createBrowserRouter, createRoutesFromElements, Route, RouterProvider } from 'react-router'
import '@fontsource-variable/atkinson-hyperlegible-next/wght.css'
import '@fontsource-variable/bricolage-grotesque/wght.css'
import './styles.css'
import { Layout } from './Layout'
import { Home, KeyboardGuide, InstallGuide, NotFound } from './pages'
import { CaptureHarness, QuickPhrases, SignToVoice, TwoWay, VoiceToSign } from './screens'

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(error => {
      console.warn('Offline setup failed.', error)
    })
  })
}

const router = createBrowserRouter(createRoutesFromElements(
  <Route element={<Layout />}>
    <Route path="giris" element={<Login />} action={login} />
    <Route path="cikis" loader={() => replace("/")} action={logout} />
    <Route id="demo" loader={requireSession} shouldRevalidate={() => true}>
      <Route index element={<Home />} />
      <Route path="isaretten-sese" element={<SignToVoice />} />
      <Route path="sesten-isarete" element={<VoiceToSign />} />
      <Route path="iki-yonlu" element={<TwoWay />} />
      <Route path="hizli-ifadeler" element={<QuickPhrases />} />
      <Route path="dahili/kayit" element={<CaptureHarness />} />
    </Route>
    <Route path="klavye" element={<KeyboardGuide />} />
    <Route path="kurulum" element={<InstallGuide />} />
    <Route path="*" element={<NotFound />} />
  </Route>
))

window.addEventListener('pageshow', event => {
  if (event.persisted) router.revalidate()
})
window.addEventListener('storage', event => {
  if (event.key === 'signbridge-logout') router.revalidate()
})

createRoot(document.getElementById('root')).render(<RouterProvider router={router} />)
