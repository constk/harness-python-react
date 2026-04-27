/**
 * Typed SSE client primitive — POST + ReadableStream consumer.
 *
 * `EventSource` is GET-only, so any backend that ships a `POST /chat` (or
 * any POST that returns text/event-stream) needs this fetch + ReadableStream
 * pattern. Parses canonical SSE `event: <type>\ndata: <json>\n\n` blocks,
 * normalises CRLF -> LF, and dispatches each block via the `onEvent`
 * callback. Caller-supplied AbortSignal cancels the stream.
 *
 * The function is generic over the parsed event payload type — pass the
 * union of event shapes your endpoint emits and TypeScript flows narrowing
 * to your `onEvent` handler.
 */

const BASE = '/api/v1'

/** Minimum shape every SSE event payload must carry. */
export interface SseEvent {
  /** SSE `event:` field, copied onto the JSON payload if absent. */
  event_type?: string
}

export interface SendMessageRequest {
  session_id: string
  message: string
}

export interface CreateSessionResponse {
  session_id: string
  created_at: string
  message_count: number
}

export class SseError extends Error {
  readonly status?: number

  constructor(message: string, status?: number) {
    super(message)
    this.name = 'SseError'
    this.status = status
  }
}

/** Create a new chat session via the backend's `/sessions` endpoint. */
export async function createSession(): Promise<CreateSessionResponse> {
  const res = await fetch(`${BASE}/sessions`, { method: 'POST' })
  if (!res.ok) {
    throw new SseError(`Failed to create session: ${res.status}`, res.status)
  }
  return (await res.json()) as CreateSessionResponse
}

/**
 * POST a chat message and consume the SSE stream.
 *
 * Generic param `TEvent` is the parsed payload shape — typically a
 * discriminated union keyed off `event_type`.
 */
export async function sendMessage<TEvent extends SseEvent>(
  body: SendMessageRequest,
  onEvent: (event: TEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })

  if (!res.ok) {
    const detail = await res.text()
    throw new SseError(`Chat failed (${res.status}): ${detail}`, res.status)
  }
  if (!res.body) {
    throw new SseError('Chat response has no body — cannot consume SSE stream.')
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  function processBlock(block: string): void {
    if (!block.trim()) return

    let eventType = ''
    let dataStr = ''
    for (const line of block.split('\n')) {
      const trimmed = line.trim()
      if (trimmed.startsWith('event:')) {
        eventType = trimmed.slice(6).trim()
      } else if (trimmed.startsWith('data:')) {
        dataStr = trimmed.slice(5).trim()
      }
    }
    if (!dataStr) return

    try {
      const data = JSON.parse(dataStr) as TEvent
      if (!data.event_type && eventType) {
        ;(data as SseEvent).event_type = eventType
      }
      onEvent(data)
    } catch (err) {
      // Console-level visibility for malformed payloads — never throw past
      // the boundary so a single bad chunk doesn't kill the stream.
      console.warn('[SSE] Failed to parse:', dataStr, err)
    }
  }

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      buffer = buffer.replace(/\r\n/g, '\n')

      let sepIdx: number
      while ((sepIdx = buffer.indexOf('\n\n')) !== -1) {
        processBlock(buffer.slice(0, sepIdx))
        buffer = buffer.slice(sepIdx + 2)
      }
    }
    processBlock(buffer)
  } finally {
    reader.releaseLock()
  }
}
