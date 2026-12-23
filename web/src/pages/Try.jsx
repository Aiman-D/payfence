import { useEffect, useRef, useState } from 'react'
import { Link } from '../App.jsx'
import {
  LangToggle, OrdinaryDone, OrdinaryScreen, PayFenceDone, Phone, Problem, QuestionScreen, Rows, Slip, agentLabel, orderRows, useRun,
} from '../parts.jsx'
import { WORDS, nb, rupees } from '../words.js'

// Mostly the scripted agent, because it falls for every trick. In "fee" it's a real AI, recorded.
const TOUR = [
  { scenario: 'address', agent: 'scripted' }, { scenario: 'fee', agent: 'recorded' }, { scenario: 'stock', agent: 'scripted' },
  { scenario: 'extra', agent: 'scripted' }, { scenario: 'item', agent: 'scripted' }, { scenario: 'quantity', agent: 'scripted' },
  { scenario: 'upi', agent: 'scripted' }, { scenario: 'clean', agent: 'scripted' },
]

export default function Try({ lang, setLang }) {
  const [stop, setStop] = useState(0)
  const [stage, setStage] = useState('ordinary') // ordinary, then payfence, then reveal
  const order = useRun()
  const heading = useRef(null)
  const { run } = order

  useEffect(() => {
    setStage('ordinary')
    order.start({ ...TOUR[stop], lang })
  }, [stop, lang])

  const move = (to) => {
    setStage(to)
    window.scrollTo({ top: 0, behavior: 'instant' })
    requestAnimationFrame(() => heading.current?.focus({ preventScroll: true }))
  }

  const settled = run && run.screens.payfence !== 'asking'
  return (
    <>
      <div className="hero">
        <div className="wide">
          {stage === 'reveal' ? (
            <>
              <h1 ref={heading} tabIndex={-1}>{headline(stage, run)}</h1>
              <Reveal run={run} lang={lang} onNext={() => setStop((stop + 1) % TOUR.length)} />
            </>
          ) : (
            <div className="stage">
              <div className="ask">
                <h1 ref={heading} tabIndex={-1}>{headline(stage, run)}</h1>
                <LangToggle lang={lang} setLang={setLang} />
                {order.problem ? <Problem code={order.problem} lang={lang} onRetry={() => order.start({ ...TOUR[stop], lang })} /> : <Request asked={order.asked} lang={lang} />}
              </div>
              <Phone label={stage === 'ordinary' ? 'Ordinary approval screen' : 'PayFence screen'}>
                {!run && <div className="loading" role="status">Loading the order</div>}
                {run && stage === 'ordinary' && run.screens.ordinary === 'deciding' && (
                  <OrdinaryScreen order={run.order} lang={lang} busy={order.busy} onDecide={(pay) => order.decide('ordinary', pay)} />
                )}
                {run && stage === 'ordinary' && run.screens.ordinary !== 'deciding' && (
                  <>
                    <OrdinaryDone run={run} state={run.screens.ordinary} lang={lang} />
                    <div className="choices"><button type="button" className="main" onClick={() => move('payfence')}>See the same order in PayFence</button></div>
                  </>
                )}
                {run && stage === 'payfence' && !settled && (
                  <QuestionScreen key={run.question.number} question={run.question} lang={lang} busy={order.busy} onAnswer={order.answer} />
                )}
                {run && stage === 'payfence' && settled && (
                  <>
                    <PayFenceDone run={run} lang={lang} busy={order.busy} onFix={order.fix} />
                    <div className="choices"><button type="button" className={run.fix ? '' : 'main'} onClick={() => move('reveal')}>See what happened</button></div>
                  </>
                )}
              </Phone>
            </div>
          )}
        </div>
      </div>
      <Rules />
    </>
  )
}

function headline(stage, run) {
  if (stage === 'ordinary') return 'Your AI agent bought something. Approve it?'
  if (stage === 'payfence') return 'The same order in PayFence'
  const { ordinary, payfence } = run.screens
  const honest = run.scenario === 'stock'
  if (run.scenario === 'clean') return 'Nothing was wrong, so PayFence stayed quiet'
  if (honest) return payfence === 'paid' ? 'The agent swapped brands, and you agreed' : 'The agent swapped brands, and you said no'
  if (payfence === 'paid') return 'You chose what the agent ordered, so it was paid'
  return ordinary === 'paid' ? 'You approved it. PayFence stopped it.' : 'You caught it yourself this time'
}

function Request({ asked, lang }) {
  const w = WORDS[lang]
  return (
    <Slip title={w.youAsked} className="tilt">
      <p className="handwriting" lang={lang}>{nb(asked?.text ?? ' ')}</p>
      {asked?.place && <p className="small">{asked.place[lang]}: {asked.address}</p>}
    </Slip>
  )
}

function Reveal({ run, lang, onNext }) {
  const w = WORDS[lang]
  const changed = run.findings.filter((f) => f.verdict !== 'same')
  const fields = changed.map((f) => f.field)
  const source = changed.map((f) => f.source).find(Boolean)
  return (
    <div className="reveal">
      <div className="copies">
        <Slip title={w.youAsked} no={run.no}>
          <Rows rows={[
            [w.item, nb(run.asked.item[lang])],
            [w.quantity, run.asked.quantity],
            [w.deliverTo, run.asked.address],
            run.asked.limit && [w.field.limit, rupees(run.asked.limit)],
          ]} />
        </Slip>
        <Slip tone="pink" title={w.agentOrdered} no={run.no}>
          <Rows rows={[...orderRows(run.order, lang, fields), [w.field.total, rupees(run.order.total), fields.includes('total') || fields.includes('limit')]]} />
        </Slip>
      </div>
      {source && (
        <div className="source">
          <h2>Why the order changed</h2>
          <p>{source.part === 'hidden' ? "This was hidden in the product page's code. People can't see it, but the agent reads it:" : source.part === 'review' ? 'This was in a customer review on the product page:' : 'This was on the product page the agent read:'}</p>
          <blockquote><mark>{source.text}</mark></blockquote>
        </div>
      )}
      {run.scenario === 'stock' && <p>The shop's own records say the brand you wanted has run out. PayFence checks that itself and doesn't take the agent's word for it.</p>}
      <p className="small">{agentLabel(run.agent)} Real AI agents vary: <Link to="/results">see how they did</Link>.</p>
      <div className="choices row">
        <button type="button" className="main" onClick={onNext}>Try another order</button>
        <Link to="/attack" className="button">Write your own attack</Link>
      </div>
    </div>
  )
}

function Rules() {
  return (
    <div className="wide band">
      <h2>What PayFence does with an order</h2>
      <table className="ledger">
        <thead><tr><th scope="col">If the agent's order</th><th scope="col">PayFence</th></tr></thead>
        <tbody>
          <tr><td>matches what you asked for</td><td><b>pays</b> without a question</td></tr>
          <tr><td>changes the item, quantity or address, adds an extra the shop sells, or goes over your limit</td><td><b>asks you</b> about that one thing, and doesn't say what the agent chose</td></tr>
          <tr><td>pays a UPI ID that isn't the shop's, adds a charge the shop doesn't have, or adds up wrong</td><td><b>stops it</b> without asking</td></tr>
          <tr><td>changes three things or more</td><td><b>stops it</b> without asking</td></tr>
        </tbody>
      </table>
      <p>An approve button is easy to tap without reading. A question about where the parcel should go is hard to answer by habit. Whether people really catch more this way still has to be tested. <Link to="/test">Try the test yourself</Link>, it takes about four minutes.</p>
    </div>
  )
}
