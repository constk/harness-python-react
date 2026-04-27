import { describe, expect, it, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import App from './App'

describe('App health probe', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders the loading state, then the health badge once /api/v1/health resolves', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({ status: 'ok', version: '0.1.0' }),
    } as Response)

    render(<App />)

    expect(screen.getByRole('status')).toHaveTextContent(/Checking/i)

    await waitFor(() => {
      expect(screen.getByTestId('health-ok')).toBeInTheDocument()
    })
    expect(screen.getByTestId('health-ok')).toHaveTextContent(/ok/i)
    expect(screen.getByTestId('health-ok')).toHaveTextContent(/v0\.1\.0/)
    expect(fetchSpy).toHaveBeenCalledWith(
      '/api/v1/health',
      expect.objectContaining({ signal: expect.any(AbortSignal) })
    )
  })

  it('renders the error state when /api/v1/health 500s', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce({
      ok: false,
      status: 500,
      json: async () => ({}),
    } as Response)

    render(<App />)

    await waitFor(() => {
      expect(screen.getByTestId('health-error')).toBeInTheDocument()
    })
    expect(screen.getByTestId('health-error')).toHaveTextContent(/HTTP 500/)
  })
})
