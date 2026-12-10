import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { demoSession } from './server/demo-session.js'

export default defineConfig(({ mode }) => {
  const config = loadEnv(mode, process.cwd(), 'DEMO_')
  function install(server) {
    server.middlewares.use(demoSession(config))
  }
  return {
    plugins: [react(), {
      name: 'demo-session',
      configureServer: install,
      configurePreviewServer: install,
    }],
  }
})
