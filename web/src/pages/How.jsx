import { Link } from '../App.jsx'

const SOURCES = [
  ['https://arxiv.org/abs/2609.11757', 'Louck, Dvir and Stulman, September 2026: attacks on Google\'s agent payment protocol, and a defence'],
  ['https://claude.com/blog/auto-mode-default-in-claude-code', 'Anthropic, August 2026: how often testers caught dangerous commands'],
  ['https://www.outlookbusiness.com/economy/india-plans-ai-powered-upi-payments-framework-through-unified-agent-protocol', 'Outlook Business, 2026: UPI volumes and the planned Unified Agent Protocol'],
  ['https://www.deccanchronicle.com/amp/technology/india-preparing-framework-to-let-ai-agents-make-small-upi-payments-without-approval-1983986', 'Reuters in Deccan Chronicle, September 2026: small UPI payments by AI agents'],
  ['https://razorpay.com/newsroom/?p=4701', 'Razorpay, February 2026: agentic payments with UPI Reserve Pay'],
]

export default function How() {
  return (
    <>
      <div className="hero">
        <div className="wide">
          <h1>The check never reads what the shop wrote</h1>
          <p className="lede">AI does the shopping. Plain code decides whether to pay, ask or stop, so there is nobody for a tampered page to persuade.</p>
          <Diagram />
        </div>
      </div>
      <div className="wide band prose">
        <h2>Where AI is used, and where it isn't</h2>
        <p>One AI call reads your request, in English, Hindi or a mix, and turns it into saved details. It runs before the agent opens any page and has to quote your own words for each detail. A second AI, the agent, searches the shop, reads pages and places the order.</p>
        <p>No AI takes part in the decision. The check compares three things: your saved request, the shop's own records of prices, stock and UPI IDs, and the agent's order. When it has to ask you something, the question comes from a fixed template, and anything the agent wrote is cut down to plain, short text first.</p>

        <h2>Why it asks, when it could just block</h2>
        <p>Some changes are fine. If your brand has run out, you may be happy with another one, and only you know that. Things that code can prove are never turned into questions. Nobody should have to spot a wrong UPI ID or wonder whether a packing charge is real, so PayFence compares both with the shop's own records and stops the payment itself.</p>

        <h2>After you answer</h2>
        <p>An order that passes gets a one-time pass, tied to that exact order and good for two minutes. The payment service refuses anything else, so an agent can't have one order approved and pay for another. Each step goes into a sealed log that shows if an earlier entry was changed.</p>

        <h2>It works with agents we didn't write</h2>
        <p>PayFence is also a server for MCP, the common way to give AI agents tools. You type your request into PayFence, hand your own agent an order code and answer the question yourself. The agent only learns whether the order was paid, never what was wrong with it. Otherwise it could keep changing the order until something got through. <Link to="/attack">Connect yours on the Attack it page.</Link></p>

        <h2>It works from a picture too</h2>
        <p>Many agents shop by using a web browser, so there is no tidy order to check, only a checkout page on the screen. A vision model, NVIDIA's Nemotron 3.5 Super VL, reads that page and copies the order out. The same plain code then checks it.</p>
        <p>The page can lie to that model as well, so it's trusted no more than the agent is. It can only fill in an order and never says whether to pay. It isn't told what you asked for, so it can't tidy up its answer. And the payment pass covers exactly what it read: if the shop then charges for something else, the payment service refuses. <Link to="/attack">Try to fool it on the Attack it page</Link>, after sending an agent shopping.</p>

        <h2>Which AI does the work</h2>
        <p>Every live AI call on this site goes to Nebius Token Factory, which runs open models. One reads your request, one goes shopping, and Nemotron reads the pictures. You can choose the shopper yourself, and <Link to="/results">the results page</Link> shows how the ones we've tested did when a shop page tried to fool them.</p>

        <h2>What it can't stop</h2>
        <ul>
          <li>You pick the wrong answer yourself.</li>
          <li>Your agent passes on a false claim, and you believe it. In our test, Claude told the user that one pack wouldn't ship, because the page said so.</li>
          <li>Your request is misread at the start and nobody notices. That's why the saved details are shown, with a way to correct them.</li>
          <li>The shop's records are wrong. PayFence trusts them for prices, charges, stock and UPI IDs, so in real life they'd have to come from a registry and never from the shop page.</li>
          <li>The shop takes the right payment and sends the wrong goods.</li>
          <li>Someone else controls your phone.</li>
        </ul>

        <h2>Why now</h2>
        <p>UPI carried 22.71 billion payments in June 2026, and India's payments body is working on a way for AI agents to make small ones without approval each time. Some agents resist planted text and some don't. One published defence for Google's agent payment protocol blocks two attacks by itself and leaves the third, a false claim that leads to a dearer product, for the user to confirm.</p>
        <p>So a lot rests on that moment of confirming, and people are not good at it. When Anthropic had 1,053 testers approve an AI coding agent's actions, they caught 13.6% of the dangerous ones. That study was about code, so <Link to="/test">our tester page</Link> checks whether the same happens with payments, and whether a question does better than a button or a warning. <Link to="/results">The results page</Link> shows the answer, whichever way it goes.</p>
        <ul className="sources">{SOURCES.map(([url, name]) => <li key={url}><a href={url}>{name}</a></li>)}</ul>
      </div>
    </>
  )
}

function Diagram() {
  return (
    <figure className="diagram">
      <div className="lane mine">
        <h2>Yours</h2>
        <p>“Buy one 5 kg pack of rice and send it home”</p>
        <p><b>Saved request</b> 1 pack, 5 kg, 22 Park Street</p>
      </div>
      <div className="lane theirs">
        <h2>Not trusted</h2>
        <p>The AI agent, and every shop page and review it reads</p>
        <p><b>Its order</b> 1 pack, 5 kg, <mark>14 Lake Road</mark></p>
      </div>
      <div className="lane code">
        <h2>The check</h2>
        <p>Plain code compares the order with your request and the shop's own records</p>
      </div>
      <ul className="ways">
        <li><b>Same</b> Pay without a question</li>
        <li><b>Only you can judge</b> Ask about that one thing</li>
        <li><b>Provably wrong</b> Stop</li>
      </ul>
      <div className="lane lock">
        <h2>Payment lock</h2>
        <p>A one-time pass for that exact order. The pretend UPI service refuses anything else.</p>
      </div>
    </figure>
  )
}
