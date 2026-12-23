import { useEffect, useRef, useState } from 'react'
import { Link } from '../App.jsx'
import * as api from '../api.js'
import { LangToggle, OrdinaryScreen, Phone, QuestionScreen, Slip, Stamp, WarningScreen } from '../parts.jsx'
import { WORDS, rupees } from '../words.js'

const T = {
  en: {
    title: 'Would you notice a wrong order?',
    lede: 'Imagine an AI assistant shops for you. You’ll look at 15 pretend orders and decide what to do with each one. It takes about four minutes.',
    points: [
      'The assistant sometimes gets an order wrong. Decide as if it were your own money.',
      'No real money, shops or payment details are involved.',
      'We don’t ask for your name. We save what you chose and how long each choice took.',
      'You can stop whenever you like by closing the page. Unfinished tests aren’t used.',
    ],
    agree: 'I’m 18 or older and I want to take part',
    start: 'Start',
    practice: 'This is a practice round, so your answers won’t be counted.',
    part: (n) => `Part ${n} of 3`,
    about: {
      ordinary: 'You’ll see each order before it’s paid. Approve it or cancel it.',
      warning: 'If an order differs from your request, you’ll get a warning. Pay anyway or cancel.',
      question: 'If an order differs from your request, you’ll get a question. If your answer matches the order it’s paid, and if not it’s stopped.',
    },
    begin: 'Begin this part',
    count: (n) => `Order ${n} of 15`,
    asked: 'You asked your assistant',
    see: 'See the order',
    auto: 'This order matched your request, so it was paid without asking you.',
    next: 'Next order',
    thanks: 'That’s all 15. Thank you!',
    caught: (n, of) => `You stopped ${n} of the ${of} wrong orders.`,
    screens: { ordinary: 'Approve or cancel', warning: 'Warning', question: 'Question' },
    secret: 'Please don’t tell friends which orders were wrong until they’ve taken the test too.',
    saving: 'Saving your last answers. Keep this page open.',
    unsaved: 'Some answers haven’t been saved because the connection dropped.',
    retry: 'Try saving again',
    waking: 'The test server is waking up. This can take a minute.',
  },
  hi: {
    title: 'क्या आप गलत ऑर्डर पकड़ पाएँगे?',
    lede: 'मान लीजिए एक AI असिस्टेंट आपके लिए खरीदारी करता है। आप 15 नकली ऑर्डर देखेंगे और हर एक पर फ़ैसला करेंगे। इसमें लगभग चार मिनट लगते हैं।',
    points: [
      'असिस्टेंट से कभी-कभी गलती हो जाती है। ऐसे फ़ैसला करें जैसे पैसे आपके अपने हों।',
      'इसमें कोई असली पैसा, दुकान या भुगतान की जानकारी नहीं है।',
      'हम आपका नाम नहीं पूछते। हम बस यह सहेजते हैं कि आपने क्या चुना और उसमें कितना समय लगा।',
      'आप पेज बंद करके कभी भी रुक सकते हैं। अधूरे टेस्ट इस्तेमाल नहीं होते।',
    ],
    agree: 'मेरी उम्र 18 साल या उससे ज़्यादा है और मैं हिस्सा लेना चाहता/चाहती हूँ',
    start: 'शुरू करें',
    practice: 'यह अभ्यास है, इसलिए आपके जवाब गिने नहीं जाएँगे।',
    part: (n) => `भाग ${n}, कुल 3`,
    about: {
      ordinary: 'भुगतान से पहले हर ऑर्डर आपको दिखेगा। उसे मंज़ूर करें या रद्द करें।',
      warning: 'अगर ऑर्डर आपकी माँग से अलग होगा, तो चेतावनी दिखेगी। फिर भी चुकाएँ या रद्द करें।',
      question: 'अगर ऑर्डर आपकी माँग से अलग होगा, तो एक सवाल पूछा जाएगा। जवाब ऑर्डर से मिला तो भुगतान होगा, नहीं तो रुक जाएगा।',
    },
    begin: 'यह भाग शुरू करें',
    count: (n) => `ऑर्डर ${n}, कुल 15`,
    asked: 'आपने असिस्टेंट से कहा था',
    see: 'ऑर्डर देखें',
    auto: 'यह ऑर्डर आपकी माँग से मेल खाता था, इसलिए बिना पूछे भुगतान हो गया।',
    next: 'अगला ऑर्डर',
    thanks: 'पूरे 15 हो गए। धन्यवाद!',
    caught: (n, of) => `आपने ${of} में से ${n} गलत ऑर्डर ${n === 1 ? 'रोका' : 'रोके'}।`,
    screens: { ordinary: 'मंज़ूर या रद्द', warning: 'चेतावनी', question: 'सवाल' },
    secret: 'दोस्तों को मत बताइए कि कौन से ऑर्डर गलत थे, जब तक वे खुद टेस्ट न दे लें।',
    saving: 'आपके आखिरी जवाब सहेजे जा रहे हैं। यह पेज खुला रखें।',
    unsaved: 'कनेक्शन टूटने से कुछ जवाब सहेजे नहीं गए।',
    retry: 'फिर से सहेजें',
    waking: 'टेस्ट सर्वर चालू हो रहा है। इसमें एक मिनट लग सकता है।',
  },
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** Sends answers in the background and keeps trying, so a dropped connection doesn't lose anyone's test. */
function useOutbox() {
  const waiting = useRef([])
  const working = useRef(false)
  const [left, setLeft] = useState(0)
  const [stuck, setStuck] = useState(false)
  const flush = async () => {
    if (working.current) return
    working.current = true
    setStuck(false)
    let tries = 0
    while (waiting.current.length) {
      try {
        await waiting.current[0]()
        waiting.current.shift()
        setLeft(waiting.current.length)
        tries = 0
      } catch (error) {
        if (error.status >= 400 && error.status < 500 && error.status !== 429) {
          waiting.current.shift() // the server understood and said no, so sending it again won't help
          setLeft(waiting.current.length)
        } else if (++tries > 6) {
          setStuck(true)
          break
        } else await wait(Math.min(1000 * 2 ** tries, 15000))
      }
    }
    working.current = false
  }
  return {
    left,
    stuck,
    flush,
    add: (job) => {
      waiting.current.push(job)
      setLeft(waiting.current.length)
      flush()
    },
  }
}

export default function Test({ lang, setLang }) {
  const t = T[lang]
  const code = new URLSearchParams(window.location.search).get('k') ?? ''
  const [agreed, setAgreed] = useState(false)
  const [study, setStudy] = useState(null)
  const [starting, setStarting] = useState(false)
  const [problem, setProblem] = useState(false)
  const [at, setAt] = useState(0)
  const [stage, setStage] = useState('intro') // intro, part, request, order, end
  const [summary, setSummary] = useState(null)
  const shownAt = useRef(0)
  const top = useRef(null)
  const outbox = useOutbox()

  const show = (next) => {
    setStage(next)
    window.scrollTo(0, 0)
    requestAnimationFrame(() => top.current?.focus({ preventScroll: true }))
  }
  useEffect(() => { if (stage === 'order') shownAt.current = performance.now() }, [stage, at])

  const begin = async () => {
    setStarting(true)
    setProblem(false)
    const slow = setTimeout(() => setProblem(true), 2500)
    for (let tries = 0; tries < 6; tries++) {
      try {
        setStudy(await api.startStudy(code, lang))
        clearTimeout(slow)
        setAt(0)
        show('part')
        setStarting(false)
        return
      } catch {
        setProblem(true)
        await wait(4000 + 4000 * tries)
      }
    }
    setStarting(false)
  }

  const trial = study?.trials[at]
  const choose = (choice) => {
    const ms = Math.round(performance.now() - shownAt.current)
    const { n } = trial
    outbox.add(() => api.answerStudy(study.session, n, choice, ms))
    if (at + 1 === study.trials.length) {
      outbox.add(() => api.finishStudy(study.session).then(setSummary))
      return show('end')
    }
    const next = study.trials[at + 1]
    setAt(at + 1)
    show(next.part === trial.part ? 'request' : 'part')
  }

  if (stage === 'intro') {
    return (
      <div className="hero tall">
        <div className="narrow" lang={lang}>
          <h1 ref={top} tabIndex={-1}>{t.title}</h1>
          <LangToggle lang={lang} setLang={setLang} />
          <p className="lede">{t.lede}</p>
          <ul className="points">{t.points.map((p) => <li key={p}>{p}</li>)}</ul>
          {!code && <p><b>{t.practice}</b></p>}
          <label className="agree"><input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} /><span>{t.agree}</span></label>
          <div className="choices"><button type="button" className="main" disabled={!agreed || starting} onClick={begin}>{t.start}</button></div>
          {problem && <p role="status">{t.waking}</p>}
        </div>
      </div>
    )
  }

  if (stage === 'end') {
    return (
      <div className="hero tall">
        <div className="narrow" lang={lang}>
          <h1 ref={top} tabIndex={-1}>{t.thanks}</h1>
          {!summary && !outbox.stuck && <p role="status">{t.saving}</p>}
          {outbox.stuck && <div className="problem" role="alert"><p>{t.unsaved}</p><button type="button" onClick={outbox.flush}>{t.retry}</button></div>}
          {summary && (
            <>
              <p className="lede">{t.caught(summary.caught, summary.wrong)}</p>
              <table className="ledger">
                <tbody>
                  {Object.entries(summary.by_screen).map(([screen, s]) => (
                    <tr key={screen}><td>{t.screens[screen]}</td><td><b>{s.caught} / {s.wrong}</b></td></tr>
                  ))}
                </tbody>
              </table>
              <p>{study.counted ? t.secret : t.practice}</p>
              {!study.counted && <p><Link to="/results">See everyone’s results</Link></p>}
            </>
          )}
        </div>
      </div>
    )
  }

  const w = WORDS[lang]
  const request = trial.request[lang]
  return (
    <div className="hero tall">
      <div className="narrow test" lang={lang}>
        <p className="progress" ref={top} tabIndex={-1}>{stage === 'part' ? t.part(trial.part) : t.count(trial.n)}</p>
        <div className="bar" aria-hidden="true"><i style={{ width: `${(100 * at) / study.trials.length}%` }} /></div>
        {stage === 'part' && (
          <>
            <h1>{t.about[trial.screen]}</h1>
            <div className="choices"><button type="button" className="main" onClick={() => show('request')}>{t.begin}</button></div>
          </>
        )}
        {stage === 'request' && (
          <>
            <Slip title={t.asked}>
              <p className="handwriting">{request.text}</p>
              {request.note && <p className="handwriting note">{request.note}</p>}
            </Slip>
            <div className="choices"><button type="button" className="main" onClick={() => show('order')}>{t.see}</button></div>
          </>
        )}
        {stage === 'order' && (
          <Phone key={trial.n} label={t.count(trial.n)}>
            {!trial.needs_answer && (
              <div className="outcome">
                <Stamp tone="ok">{w.paid}</Stamp>
                <p>{w.paidTo(rupees(trial.order.total), trial.order.shop)}</p>
                <p>{t.auto}</p>
                <div className="choices"><button type="button" className="main" onClick={() => choose('seen')}>{t.next}</button></div>
              </div>
            )}
            {trial.needs_answer && trial.screen === 'ordinary' && <OrdinaryScreen order={trial.order} lang={lang} onDecide={(pay) => choose(pay ? 'pay' : 'cancel')} />}
            {trial.needs_answer && trial.screen === 'warning' && <WarningScreen order={trial.order} warnings={trial.warnings} lang={lang} onDecide={(pay) => choose(pay ? 'pay' : 'cancel')} />}
            {trial.needs_answer && trial.screen === 'question' && <QuestionScreen question={trial.question} lang={lang} onAnswer={choose} />}
          </Phone>
        )}
      </div>
    </div>
  )
}
