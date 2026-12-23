// Stands in for ../api.js on the copy of the website that GitHub Pages serves. That copy is always up, but the server
// behind it falls asleep when nobody visits and needs about a minute to wake. So the ready-made orders use answers saved
// from the real server when this copy was built (see bench/export_preview.py), and everything else waits for the server.
import * as live from '../../src/api.js'
import * as saved from '../preview/api.js'

export const isPreview = false
export const { ApiError, server } = live

const PATIENCE = 4 * 60_000
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
const asleep = (error) => error instanceof ApiError && [0, 502, 503, 504].includes(error.status)

let awake = false
let waking = null
let waiting = 0
const watchers = new Set()

/** Knocks until the server answers. The first knock is what wakes it. */
function wake() {
  waking ??= (async () => {
    const until = Date.now() + PATIENCE
    for (;;) {
      try {
        await live.getHealth()
        awake = true
        return
      } catch (error) {
        if (Date.now() > until) throw error
        await pause(2000)
      }
    }
  })().finally(() => { waking = null })
  return waking
}
const count = (change) => {
  waiting += change
  watchers.forEach((tell) => tell(waiting > 0))
}
/** Does something that needs the server, once it's up. */
async function up(ask) {
  if (awake) {
    try {
      return await ask()
    } catch (error) {
      if (!asleep(error)) throw error
      awake = false // it fell asleep while this page was open
    }
  }
  count(1)
  try {
    await wake()
  } finally {
    count(-1)
  }
  return ask()
}

/** Tells the page when a visitor is waiting for the server to wake up. */
export function onWaiting(tell) {
  watchers.add(tell)
  tell(waiting > 0)
  return () => watchers.delete(tell)
}

const either = (name) => (run, ...rest) => (run.key ? saved[name](run, ...rest) : up(() => live[name](run, ...rest)))
export const decide = either('decide')
export const answer = either('answer')
export const fix = either('fix')
export const swap = either('swap')
export const getLog = either('getLog')
export const getRun = (id) => up(() => live.getRun(id))

/** Answers at once. If that was from the saved answers, `later` gets the server's own once it's up. */
export async function getStart(later) {
  if (awake) return live.getStart()
  const first = await saved.getStart()
  wake().then(live.getStart).then(later, () => {})
  return first
}

export function startRun(options, onEvent) {
  const readyMade = options.scenario && !options.text && ['scripted', 'recorded'].includes(options.agent)
  return readyMade ? saved.startRun(options, onEvent) : up(() => live.startRun(options, onEvent))
}

/** The attack test is saved with the website. How many testers there are is something only the server knows. */
export async function getResults(early) {
  if (!awake) early?.({ testers: null, attacks: (await saved.getResults()).attacks })
  return up(live.getResults)
}

// Without a tester code it's a practice round. Those aren't counted, so they don't need the server.
let practice = true
export function startStudy(code, lang) {
  practice = !code
  return practice ? saved.startStudy(code, lang) : up(() => live.startStudy(code, lang))
}
export const answerStudy = (...given) => (practice ? saved.answerStudy(...given) : up(() => live.answerStudy(...given)))
export const finishStudy = (...given) => (practice ? saved.finishStudy(...given) : up(() => live.finishStudy(...given)))

wake().catch(() => {})
