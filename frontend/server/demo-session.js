import { createHash, randomBytes, timingSafeEqual } from 'node:crypto'

const cookieName = 'signbridge_demo'
const lifetime = 4 * 60 * 60 * 1000
const digest = value => createHash('sha256').update(value).digest()

export function demoSession({ DEMO_USERNAME: username, DEMO_PASSWORD: password }) {
  const sessions = new Map()
  return async (req, res, next) => {
    if (req.url?.split('?')[0] !== '/api/demo/session') return next()
    res.setHeader('Cache-Control', 'no-store')
    const cookie = req.headers.cookie?.split(/;\s*/).find(value => value.startsWith(cookieName + '='))
    const token = cookie?.slice(cookieName.length + 1)
    const send = status => { res.writeHead(status); res.end() }
    const setCookie = value => {
      const secure = req.socket.encrypted ? '; Secure' : ''
      res.setHeader('Set-Cookie', cookieName + '=' + value + '; HttpOnly; SameSite=Strict; Path=/' + secure)
    }
    if (req.method === 'GET') return send(sessions.get(token) > Date.now() ? 204 : 401)
    if (!['POST', 'DELETE'].includes(req.method)) return send(405)
    const origin = req.headers.origin
    if (origin !== (req.socket.encrypted ? 'https://' : 'http://') + req.headers.host) return send(403)
    if (req.method === 'DELETE') {
      sessions.delete(token)
      setCookie('; Max-Age=0')
      return send(204)
    }
    if (!username || !password) return send(503)
    if (req.headers['content-type']?.split(';')[0] !== 'application/json') return send(415)
    try {
      const chunks = []
      let size = 0
      for await (const chunk of req) {
        size += chunk.length
        if (size > 8192) return send(413)
        chunks.push(chunk)
      }
      const input = JSON.parse(Buffer.concat(chunks).toString())
      if (input?.username !== username || typeof input.password !== 'string'
          || !timingSafeEqual(digest(input.password), digest(password))) return send(401)
      for (const [key, expires] of sessions) {
        if (expires <= Date.now()) sessions.delete(key)
      }
      sessions.delete(token)
      const fresh = randomBytes(32).toString('hex')
      sessions.set(fresh, Date.now() + lifetime)
      setCookie(fresh + '; Max-Age=' + lifetime / 1000)
      return send(204)
    } catch {
      return send(400)
    }
  }
}
