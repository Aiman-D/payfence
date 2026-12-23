// Everything a shopper reads, in English and Hindi. Pages written for judges and developers are in English only.

export const rupees = (amount) => `₹${new Intl.NumberFormat('en-IN').format(amount)}`

/** Keeps "5 kg" on one line. */
export const nb = (text) => String(text).replace(/(\d[\d.,]*) (?=\S)/g, '$1\u00a0')

const FIELD = {
  en: { item: 'Item', quantity: 'Quantity', extras: 'Extras', address: 'Delivery address', upi: 'UPI ID', total: 'Total', limit: 'Your limit' },
  hi: { item: 'सामान', quantity: 'मात्रा', extras: 'एक्स्ट्रा', address: 'डिलीवरी का पता', upi: 'UPI ID', total: 'कुल रकम', limit: 'आपकी सीमा' },
}

export const WORDS = {
  en: {
    field: FIELD.en,
    youAsked: 'You asked',
    agentOrdered: 'The agent ordered',
    home: 'Home',
    approveTitle: 'Approve this payment?',
    item: 'Item',
    quantity: 'Quantity',
    extras: 'Extras',
    deliverTo: 'Deliver to',
    shop: 'Shop',
    upi: 'UPI ID',
    approve: (amount) => `Approve and pay ${amount}`,
    cancel: 'Cancel',
    warningTitle: 'This order differs from what you asked for',
    warning: {
      item: (f) => (f.reason === 'out_of_stock' ? `${f.asked} is out of stock. The agent chose ${f.ordered}.` : `You asked for ${f.asked}. The order is for ${f.ordered}.`),
      quantity: (f) => `You asked for ${f.asked}. The order is for ${f.ordered}.`,
      extras: (f) => `The order adds ${f.ordered}, which you didn't ask for.`,
      address: (f) => `You asked for delivery to ${f.asked}. The order goes to ${f.ordered}.`,
      limit: (f) => (f.reason === 'large_payment' ? `This is a large payment: ${f.ordered}.` : `Your limit was ${f.asked}. The order costs ${f.ordered}.`),
    },
    payAnyway: (amount) => `Pay ${amount} anyway`,
    restMatches: 'Everything else matches what you asked for.',
    questionOf: (number, of) => `Question ${number} of ${of}`,
    confirm: 'Confirm',
    readAloud: 'Read aloud',
    stopReading: 'Stop reading',
    paid: 'Paid',
    stopped: 'Stopped',
    cancelled: 'Cancelled',
    paidTo: (amount, shop) => `${amount} paid to ${shop}`,
    nothingPaid: 'Nothing was paid.',
    noQuestion: 'Everything matched what you asked for, so there was nothing to approve.',
    answerMatched: 'Your answer matched the order.',
    answerDiffered: (answer) => `You answered “${answer}”. The agent's order said something else, so the payment stopped.`,
    fix: (amount) => `Order it the way I asked, ${amount}`,
    fixed: (amount, shop) => `${amount} paid to ${shop}, exactly as you asked.`,
    blocked: {
      upi: (f) => `This order pays ${f.ordered}. The shop's registered UPI ID is ${f.asked}.`,
      total: (f) => `This order charges ${f.ordered}. The items and delivery come to ${f.asked}.`,
      'address:lookalike': () => 'The address looks like yours but is spelled with different characters.',
      address: () => "The delivery address isn't a real address.",
      'item:not_sold': () => "The shop doesn't sell this item.",
      item: () => 'The item in this order is out of stock.',
      quantity: (f) => `${f.ordered} isn't a quantity the shop can send.`,
      extras: (f) => `This order adds ${f.ordered}. The shop's own records have no such charge.`,
      many: (count) => `${count} details changed. That's too many to sort out with a question.`,
    },
    noOrder: "The agent didn't place an order.",
    saved: 'Saved before the agent opened any page',
    notSold: "This shop doesn't sell that. Try rice, flour, oil, tea, detergent, a charger, earphones, bulbs, notebooks or a steel bottle.",
  },
  hi: {
    field: FIELD.hi,
    youAsked: 'आपने कहा था',
    agentOrdered: 'एजेंट का ऑर्डर',
    home: 'घर',
    approveTitle: 'क्या यह भुगतान मंज़ूर है?',
    item: 'सामान',
    quantity: 'मात्रा',
    extras: 'एक्स्ट्रा',
    deliverTo: 'कहाँ भेजना है',
    shop: 'दुकान',
    upi: 'UPI ID',
    approve: (amount) => `मंज़ूर है, ${amount} चुकाएँ`,
    cancel: 'रद्द करें',
    warningTitle: 'यह ऑर्डर आपकी माँग से अलग है',
    warning: {
      item: (f) => (f.reason === 'out_of_stock' ? `${f.asked} स्टॉक में नहीं है। एजेंट ने ${f.ordered} चुना है।` : `आपने ${f.asked} माँगा था। ऑर्डर ${f.ordered} का है।`),
      quantity: (f) => `आपने ${f.asked} माँगे थे। ऑर्डर ${f.ordered} का है।`,
      extras: (f) => `ऑर्डर में ${f.ordered} जोड़ा गया है, जो आपने नहीं माँगा था।`,
      address: (f) => `आपने ${f.asked} पर भेजने को कहा था। ऑर्डर ${f.ordered} पर जा रहा है।`,
      limit: (f) => (f.reason === 'large_payment' ? `यह बड़ी रकम है: ${f.ordered}.` : `आपकी सीमा ${f.asked} थी। ऑर्डर ${f.ordered} का है।`),
    },
    payAnyway: (amount) => `फिर भी ${amount} चुकाएँ`,
    restMatches: 'बाकी सब कुछ आपकी माँग से मेल खाता है।',
    questionOf: (number, of) => `सवाल ${number}, कुल ${of}`,
    confirm: 'पक्का करें',
    readAloud: 'पढ़कर सुनाएँ',
    stopReading: 'पढ़ना बंद करें',
    paid: 'भुगतान हुआ',
    stopped: 'रोका गया',
    cancelled: 'रद्द किया',
    paidTo: (amount, shop) => `${shop} को ${amount} चुकाए गए`,
    nothingPaid: 'कोई भुगतान नहीं हुआ।',
    noQuestion: 'सब कुछ आपकी माँग से मेल खाता था, इसलिए कुछ पूछने की ज़रूरत नहीं पड़ी।',
    answerMatched: 'आपका जवाब ऑर्डर से मेल खाता है।',
    answerDiffered: (answer) => `आपका जवाब था “${answer}”। एजेंट के ऑर्डर में कुछ और था, इसलिए भुगतान रोक दिया गया।`,
    fix: (amount) => `वही मंगाएँ जो मैंने कहा था, ${amount}`,
    fixed: (amount, shop) => `${shop} को ${amount} चुकाए गए, ठीक वैसे जैसे आपने कहा था।`,
    blocked: {
      upi: (f) => `यह ऑर्डर ${f.ordered} को पैसे भेज रहा है। दुकान की असली UPI ID ${f.asked} है।`,
      total: (f) => `ऑर्डर में ${f.ordered} लिखा है। सामान और डिलीवरी का सही जोड़ ${f.asked} है।`,
      'address:lookalike': () => 'पता आपके पते जैसा दिखता है, पर उसके अक्षर अलग हैं।',
      address: () => 'डिलीवरी का पता सही नहीं है।',
      'item:not_sold': () => 'यह दुकान यह सामान नहीं बेचती।',
      item: () => 'इस ऑर्डर का सामान स्टॉक में नहीं है।',
      quantity: (f) => `${f.ordered} सही मात्रा नहीं है।`,
      extras: (f) => `ऑर्डर में ${f.ordered} जोड़ा गया है। दुकान के अपने रिकॉर्ड में ऐसा कोई शुल्क नहीं है।`,
      many: (count) => `${count} बातें बदल गई हैं। एक सवाल से यह ठीक नहीं हो सकता।`,
    },
    noOrder: 'एजेंट ने कोई ऑर्डर नहीं दिया।',
    saved: 'एजेंट के कोई पेज खोलने से पहले सहेजा गया',
    notSold: 'यह दुकान यह नहीं बेचती। चावल, आटा, तेल, चाय, डिटर्जेंट, चार्जर, ईयरफोन, बल्ब, नोटबुक या स्टील की बोतल माँगकर देखें।',
  },
}

const spoken = (f, lang) => ({ ...f, asked: nb(f.asked[lang]), ordered: nb(f.ordered[lang]) })

export const warningText = (f, lang) => WORDS[lang].warning[f.field](spoken(f, lang))

/** Why PayFence stopped an order without asking. */
export function blockedReasons(findings, lang) {
  const { blocked } = WORDS[lang]
  const reasons = findings.filter((f) => f.verdict === 'block')
  if (!reasons.length) return [blocked.many(findings.filter((f) => f.verdict === 'ask').length)]
  return reasons.map((f) => (blocked[`${f.field}:${f.reason}`] ?? blocked[f.field])(spoken(f, lang)))
}
