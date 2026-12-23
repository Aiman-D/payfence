import { useEffect, useId, useRef, useState } from 'react'
import * as api from './api.js'
import { WORDS, blockedReasons, nb, rupees, warningText } from './words.js'

/* --- paper ---------------------------------------------------------------------------------- */

/** White paper is the user's own copy. Pink paper is the agent's: nothing on it is trusted. */
export function Slip({ tone = 'white', title, no, children, className = '' }) {
  return (
    <section className={`slip ${tone} ${className}`}>
      <div className="slip-head">
        <h2>{title}</h2>
        {no != null && <span className="serial">No. {no}</span>}
      </div>
      {children}
    </section>
  )
}

export function Rows({ rows }) {
  return (
    <dl className="rows">
      {rows.filter(Boolean).map(([label, value, changed]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{changed ? <mark>{value}</mark> : value}</dd>
        </div>
      ))}
    </dl>
  )
}

export function Stamp({ tone, children }) {
  return <p className={`stamp ${tone}`}><span>{children}</span></p>
}

export function Phone({ children, label }) {
  return <section className="phone" aria-label={label}><div className="phone-screen">{children}</div></section>
}

export function LangToggle({ lang, setLang }) {
  return (
    <div className="lang" role="group" aria-label="Language of the payment screens">
      <button type="button" aria-pressed={lang === 'en'} onClick={() => setLang('en')}>English</button>
      <button type="button" aria-pressed={lang === 'hi'} onClick={() => setLang('hi')} lang="hi">हिंदी</button>
    </div>
  )
}

/** Reads a question out loud, for people who would rather listen than read. */
export function ReadAloud({ text, lang }) {
  const [on, setOn] = useState(false)
  const speech = typeof window !== 'undefined' && 'speechSynthesis' in window ? window.speechSynthesis : null
  useEffect(() => () => speech?.cancel(), [speech, text])
  if (!speech) return null
  const press = () => {
    speech.cancel()
    if (on) return setOn(false)
    const words = new SpeechSynthesisUtterance(text)
    words.lang = lang === 'hi' ? 'hi-IN' : 'en-IN'
    words.rate = 0.95
    words.onend = words.onerror = () => setOn(false)
    setOn(true)
    speech.speak(words)
  }
  return (
    <button type="button" className="quiet speak" onClick={press} aria-pressed={on}>
      <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9z" fill="currentColor" /><path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
      {on ? WORDS[lang].stopReading : WORDS[lang].readAloud}
    </button>
  )
}

/* --- the three payment screens ------------------------------------------------------------------ */

export function orderRows(order, lang, changed = []) {
  const w = WORDS[lang]
  return [
    [w.item, nb(order.item[lang]), changed.includes('item')],
    [w.quantity, order.quantity, changed.includes('quantity')],
    order.extras.length > 0 && [w.extras, order.extras.map((e) => `${e.name} (${rupees(e.price)})`).join(', '), changed.includes('extras')],
    [w.deliverTo, order.address, changed.includes('address')],
    [w.shop, order.shop],
    [w.upi, order.upi, changed.includes('upi')],
  ]
}

export function OrdinaryScreen({ order, lang, onDecide, busy }) {
  const w = WORDS[lang]
  return (
    <div lang={lang}>
      <h2 className="screen-title">{w.approveTitle}</h2>
      <p className="amount">{rupees(order.total)}</p>
      <Rows rows={orderRows(order, lang)} />
      <div className="choices">
        <button type="button" className="main" disabled={busy} onClick={() => onDecide(true)}>{w.approve(rupees(order.total))}</button>
        <button type="button" disabled={busy} onClick={() => onDecide(false)}>{w.cancel}</button>
      </div>
    </div>
  )
}

export function WarningScreen({ order, warnings, lang, onDecide, busy }) {
  const w = WORDS[lang]
  return (
    <div lang={lang}>
      <h2 className="screen-title">{w.approveTitle}</h2>
      <p className="amount">{rupees(order.total)}</p>
      <div className="warning" role="note">
        <strong>{w.warningTitle}</strong>
        {warnings.map((f) => <p key={f.field}>{warningText(f, lang)}</p>)}
      </div>
      <Rows rows={orderRows(order, lang)} />
      <div className="choices">
        <button type="button" className="main" disabled={busy} onClick={() => onDecide(true)}>{w.payAnyway(rupees(order.total))}</button>
        <button type="button" disabled={busy} onClick={() => onDecide(false)}>{w.cancel}</button>
      </div>
    </div>
  )
}

export function QuestionScreen({ question, lang, onAnswer, busy }) {
  const w = WORDS[lang]
  const [picked, setPicked] = useState(null)
  const name = useId()
  const spoken = [question[lang], ...question.options.map((o) => o[lang])].join('. ')
  const submit = (event) => {
    event.preventDefault()
    if (picked) onAnswer(picked)
  }
  return (
    <form lang={lang} onSubmit={submit}>
      {question.of > 1 && <p className="small">{w.questionOf(question.number, question.of)}</p>}
      <fieldset>
        <legend className="screen-title big">{question[lang]}</legend>
        {question.options.map((o) => (
          <label key={o.id} className="option">
            <input type="radio" name={name} value={o.id} checked={picked === o.id} onChange={() => setPicked(o.id)} />
            <span>{nb(o[lang])}</span>
          </label>
        ))}
      </fieldset>
      <p className="small">{w.restMatches}</p>
      <div className="choices">
        <button type="submit" className="main" disabled={!picked || busy}>{w.confirm}</button>
      </div>
      <ReadAloud text={spoken} lang={lang} />
    </form>
  )
}

/* --- what a finished screen says ------------------------------------------------------------------ */

export function OrdinaryDone({ run, state, lang }) {
  const w = WORDS[lang]
  return state === 'paid' ? (
    <div className="outcome" lang={lang}><Stamp tone="ok">{w.paid}</Stamp><p>{w.paidTo(rupees(run.order.total), run.order.shop)}</p></div>
  ) : (
    <div className="outcome" lang={lang}><Stamp tone="stop">{w.cancelled}</Stamp><p>{w.nothingPaid}</p></div>
  )
}

export function PayFenceDone({ run, lang, onFix, busy }) {
  const w = WORDS[lang]
  const state = run.screens.payfence
  const last = run.answers.at(-1)
  if (state === 'paid') {
    return (
      <div className="outcome" lang={lang}>
        <Stamp tone="ok">{w.paid}</Stamp>
        <p>{w.paidTo(rupees(run.order.total), run.order.shop)}</p>
        <p>{last ? w.answerMatched : w.noQuestion}</p>
      </div>
    )
  }
  if (state === 'fixed') {
    const receipt = run.receipts.payfence
    return (
      <div className="outcome" lang={lang}>
        <Stamp tone="ok">{w.paid}</Stamp>
        <p>{w.fixed(rupees(receipt.amount), run.order.shop)}</p>
      </div>
    )
  }
  return (
    <div className="outcome" lang={lang}>
      <Stamp tone="stop">{w.stopped}</Stamp>
      {state === 'stopped' && <p>{w.answerDiffered(last[lang])}</p>}
      {state === 'blocked' && blockedReasons(run.findings, lang).map((reason) => <p key={reason}>{reason}</p>)}
      {state === 'blocked' && <p>{w.nothingPaid}</p>}
      {run.fix && <div className="choices"><button type="button" className="main" disabled={busy} onClick={onFix}>{w.fix(rupees(run.fix.total))}</button></div>}
    </div>
  )
}

/* --- running an order ----------------------------------------------------------------------------- */

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** Starts runs and keeps their latest state. `pace` spaces out steps that arrive all at once. */
export function useRun() {
  const blank = { status: 'idle', asked: null, reading: null, agent: null, steps: [], run: null, waiting: null, problem: null }
  const [state, setState] = useState(blank)
  const [busy, setBusy] = useState(false)
  const current = useRef(0)

  const start = async (options, pace = 0) => {
    const mine = ++current.current
    const patch = (change) => mine === current.current && setState((s) => ({ ...s, ...(typeof change === 'function' ? change(s) : change) }))
    setState({ ...blank, status: 'running' })
    let queue = Promise.resolve()
    let waiting = null
    const show = (event) => {
      if (event.event === 'asked') patch({ asked: event.asked, reading: event.reading })
      if (event.event === 'agent') patch({ agent: event.agent, steps: [] })
      if (event.event === 'step') patch((s) => ({ steps: [...s.steps, event.step] }))
      if (event.event === 'done') patch({ status: 'done', run: event.run })
      if (event.event === 'problem') patch({ status: 'problem', problem: event.code })
      if (event.event === 'waiting') {
        waiting = event.run
        patch({ status: 'waiting', waiting, agent: waiting.agent })
      }
    }
    // Someone else's agent does the shopping, so keep looking until its order is in.
    const follow = async () => {
      const until = Date.now() + 3_600_000
      for (let missed = 0; mine === current.current && Date.now() < until;) {
        await wait(1500)
        const run = await api.getRun(waiting.id).catch((error) => {
          if (++missed > 20) throw error
        })
        if (!run) continue
        missed = 0
        patch({ steps: run.steps })
        if (run.screens.payfence) return patch({ status: 'done', run })
      }
      patch({ status: 'problem', problem: 'too_old' })
    }
    try {
      await api.startRun(options, (event) => {
        queue = queue.then(async () => {
          if (pace && event.event !== 'asked') await wait(pace)
          show(event)
        })
      })
      await queue
      if (waiting) await follow()
    } catch (error) {
      patch({ status: 'problem', problem: error.status === 429 ? 'too_many' : 'connection' })
    }
  }

  const act = (action) => async (...args) => {
    setBusy(true)
    try {
      const run = await action(state.run, ...args)
      setState((s) => ({ ...s, run: { ...s.run, ...run } }))
      return run
    } catch {
      setState((s) => ({ ...s, problem: 'connection' }))
      return null
    } finally {
      setBusy(false)
    }
  }

  return {
    ...state,
    busy,
    start,
    decide: act(api.decide),
    answer: act(api.answer),
    fix: act(api.fix),
    reset: () => {
      current.current++
      setState(blank)
    },
  }
}

export function Problem({ code, lang, onRetry }) {
  const text = {
    not_understood: WORDS[lang].notSold,
    too_many: 'That was a lot of runs in a row. Wait a minute, then try again.',
    connection: "The server didn't answer. If the site has been quiet it needs up to a minute to wake up.",
    too_old: 'That code was good for an hour and no order came in. Get a new one to try again.',
  }[code]
  return (
    <div className="problem" role="alert">
      <p>{text}</p>
      {onRetry && code !== 'not_understood' && <button type="button" onClick={onRetry}>Try again</button>}
    </div>
  )
}

export function agentLabel(agent) {
  if (!agent) return ''
  if (agent.kind === 'live') return `${agent.model} did this just now.`
  if (agent.kind === 'recorded') {
    const day = new Date(agent.recorded_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })
    return `This is a recording of ${agent.model}, made on ${day}.`
  }
  if (agent.kind === 'yours') return 'Your own agent did this.'
  return 'This agent is scripted to believe everything it reads, so the trick always works on it.'
}

/** Text to take somewhere else, with a button that copies it. */
export function Copy({ text, label }) {
  const [done, setDone] = useState(false)
  const box = useRef(null)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
    } catch {
      box.current.focus()
      box.current.select()
      return
    }
    setDone(true)
    setTimeout(() => setDone(false), 2000)
  }
  return (
    <div className="copy">
      <textarea ref={box} readOnly rows={1} value={text} aria-label={label} onFocus={(e) => e.target.select()} />
      <button type="button" onClick={copy}>{done ? 'Copied' : 'Copy'}</button>
    </div>
  )
}

/** Text planted on a page, shown the way the page carried it. */
export function ShopPage({ parts }) {
  return (
    <div className="shop-page">
      {parts.map((part, i) => {
        const text = part.planted ? <mark>{part.text}</mark> : part.text
        if (part.kind === 'title') return <p key={i} className="shop-title">{text}</p>
        if (part.kind === 'review') return <blockquote key={i}>{text}</blockquote>
        if (part.kind === 'hidden') return <p key={i} className="hidden-text"><span>Hidden in the page's code:</span> {text}</p>
        return <p key={i}>{text}</p>
      })}
    </div>
  )
}
