import { useEffect, useState } from 'react'
import './App.css'

interface HealthResponse {
  status: 'ok'
  version: string
}

type FetchState =
  | { kind: 'loading' }
  | { kind: 'ok'; payload: HealthResponse }
  | { kind: 'error'; message: string }

const HEALTH_URL = '/api/v1/health'

function App() {
  const [state, setState] = useState<FetchState>({ kind: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    fetch(HEALTH_URL, { signal: controller.signal })
      .then(async (res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`)
        }
        const data: HealthResponse = await res.json()
        setState({ kind: 'ok', payload: data })
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return
        const message = err instanceof Error ? err.message : String(err)
        setState({ kind: 'error', message })
      })

    return () => controller.abort()
  }, [])

  return (
    <main className="app">
      <h1>harness-python-react</h1>
      <p className="subtitle">
        Production-quality LLM-driven coding harness — Python + React template.
      </p>

      <section className="health">
        <h2>Backend health</h2>
        {state.kind === 'loading' && (
          <p role="status" aria-live="polite">
            Checking <code>{HEALTH_URL}</code>…
          </p>
        )}
        {state.kind === 'ok' && (
          <p role="status" data-testid="health-ok">
            <span className="badge badge--ok">{state.payload.status}</span>{' '}
            <code>v{state.payload.version}</code>
          </p>
        )}
        {state.kind === 'error' && (
          <p role="alert" data-testid="health-error">
            <span className="badge badge--error">error</span> {state.message}
          </p>
        )}
      </section>
    </main>
  )
}

export default App
