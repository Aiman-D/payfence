// Stands in for ../api.js in the preview: same functions, but the answers were saved from the real server.
// See bench/export_preview.py.
import saved from './saved.json'

export const isPreview = true
export class ApiError extends Error {}

const soon = (value) => new Promise((resolve) => setTimeout(() => resolve(structuredClone(value)), 120))
const state = (run, path) => {
  const { log, swap, ...changes } = saved.runs[run.key].states[path]
  // The three screens don't affect each other, so keep what was decided on the other two.
  return soon({ ...changes, path, screens: { ...run.screens, payfence: changes.screens.payfence } })
}

export const getStart = () => soon(saved.start)
export const getResults = () => soon(saved.results)
export const getRun = () => Promise.reject(new ApiError('Not in the preview'))

export async function startRun({ scenario, lang, agent }, onEvent) {
  const key = saved.runs[`${scenario}-${lang}-${agent}`] ? `${scenario}-${lang}-${agent}` : `${scenario}-${lang}-scripted`
  for (const event of await soon(saved.runs[key].events)) {
    if (event.event === 'done') Object.assign(event.run, { key, path: '' })
    onEvent(event)
  }
}

export const decide = (run, screen, pay) => soon({ screens: { ...run.screens, [screen]: pay ? 'paid' : 'cancelled' } })
export const answer = (run, option) => state(run, `${run.path}/${option}`)
export const fix = (run) => state(run, `${run.path}/fix`)
export const swap = (run) => soon({ result: saved.runs[run.key].states[run.path].swap })
export const getLog = (run) => soon(saved.runs[run.key].states[run.path].log)
export const fromPicture = () => Promise.reject(new ApiError('Not in the preview'))

let round = Math.floor(Math.random() * saved.practice.length)
let given = {}

export function startStudy() {
  round = (round + 1) % saved.practice.length
  given = {}
  return soon(saved.practice[round].session)
}
export function answerStudy(_session, n, choice) {
  given[n] = choice
  return soon({ saved: true })
}
export function finishStudy() {
  const wrong = Object.entries(saved.practice[round].outcomes).filter(([, o]) => o.wrong)
  const caught = wrong.filter(([n, o]) => !o.paid[given[n]])
  const count = (list, screen) => list.filter(([, o]) => o.screen === screen).length
  return soon({
    wrong: wrong.length,
    caught: caught.length,
    by_screen: Object.fromEntries(saved.screens.map((s) => [s, { wrong: count(wrong, s), caught: count(caught, s) }])),
  })
}
