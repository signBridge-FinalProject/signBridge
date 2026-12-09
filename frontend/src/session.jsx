import { Form, replace, useActionData, useNavigation } from 'react-router'

const endpoint = '/api/demo/session'

export async function requireSession({ request }) {
  try {
    const response = await fetch(endpoint, { cache: 'no-store', signal: request.signal })
    if (response.status === 204) return null
    if (response.status === 401) return replace('/giris')
  } catch (error) {
    if (request.signal.aborted) throw error
  }
  return replace('/giris?durum=baglanti')
}

export async function login({ request }) {
  const fields = await request.formData()
  try {
    const result = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(Object.fromEntries(fields)),
    })
    if (result.status === 204) return replace('/')
    if (result.status === 401) return 'Kullanıcı adı veya parola hatalı.'
  } catch { /* Show the same availability message when offline. */ }
  return 'Giriş yapılamadı. Bağlantıyı ve demo hesabı ayarlarını kontrol edin.'
}

export async function logout() {
  try {
    const result = await fetch(endpoint, { method: 'DELETE' })
    if (result.status === 204) {
      // Other open tabs must discard protected UI as well.
      try { localStorage.setItem('signbridge-logout', crypto.randomUUID()) } catch { /* Storage can be disabled. */ }
      return replace('/giris')
    }
  } catch { /* Keep the session visible until the server confirms logout. */ }
  return 'Çıkış tamamlanamadı. Bağlantıyı kontrol edip yeniden deneyin.'
}

export function Login() {
  const error = useActionData()
  const pending = useNavigation().state !== 'idle'
  return (
    <article className="article login">
      <h1 tabIndex={-1}>Demo hesabına giriş</h1>
      <Form method="post" replace>
        <label>Kullanıcı adı<input name="username" autoComplete="username" required /></label>
        <label>Parola<input type="password" name="password" autoComplete="current-password" required /></label>
        {error && <p role="alert">{error}</p>}
        {!error && new URLSearchParams(window.location.search).get('durum') === 'baglanti' &&
          <p role="status">Oturumu doğrulamak için bağlantınızı kontrol edin.</p>}
        <button className="button primary" disabled={pending}>Giriş yap</button>
      </Form>
    </article>
  )
}
