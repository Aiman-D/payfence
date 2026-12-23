// Talks to the Python server. The preview swaps this file for preview/api.js, and the copy on GitHub Pages for site/api.js.

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

const SERVER = import.meta.env.VITE_SERVER ?? '' // empty when the server sent this page itself

export const isPreview = false
export const server = SERVER || window.location.origin
export const onWaiting = () => () => {}

async function send(path, body) {
  const options = body === undefined ? {} : {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  }
  let response
  try {
    response = await fetch(`${SERVER}/api${path}`, options)
  } catch {
    throw new ApiError(0, 'No connection')
  }
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}))
    throw new ApiError(response.status, typeof detail === 'string' ? detail : 'Something in that request was not valid')
  }
  return response
}

const json = async (path, body) => (await send(path, body)).json()

export const getHealth = () => json('/health')
export const getStart = () => json('/start')
export const getResults = () => json('/results')
export const getRun = (id) => json(`/runs/${id}`)
export const decide = (run, screen, pay) => json(`/runs/${run.id}/decide`, { screen, pay })
export const answer = (run, option) => json(`/runs/${run.id}/answer`, { option })
export const fix = (run) => json(`/runs/${run.id}/fix`, {})
export const swap = (run) => json(`/runs/${run.id}/swap`, {})
export const getLog = (run) => json(`/runs/${run.id}/log`)

export const startStudy = (code, lang) => json('/study', { code, lang })
export const answerStudy = (session, n, choice, ms) => json(`/study/${session}/answer`, { n, choice, ms })
export const finishStudy = (session) => json(`/study/${session}/finish`, {})

/** Start a run and call onEvent for each thing the agent does. */
export async function startRun(options, onEvent) {
  const response = await send('/runs', options)
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let waiting = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) return
    waiting += value
    const events = waiting.split('\n\n')
    waiting = events.pop()
    for (const event of events) onEvent(JSON.parse(event.replace(/^data: /, '')))
  }
}
