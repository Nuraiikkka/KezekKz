const ZONE = 'Asia/Almaty'

const WORDS = [
  ['понедельник', 'дүйсенбі'], ['вторник', 'сейсенбі'], ['среда', 'сәрсенбі'], ['четверг', 'бейсенбі'],
  ['пятница', 'жұма'], ['суббота', 'сенбі'], ['воскресенье', 'жексенбі'],
  ['января', 'қаңтар'], ['февраля', 'ақпан'], ['марта', 'наурыз'], ['апреля', 'сәуір'], ['мая', 'мамыр'],
  ['июня', 'маусым'], ['июля', 'шілде'], ['августа', 'тамыз'], ['сентября', 'қыркүйек'], ['октября', 'қазан'],
  ['ноября', 'қараша'], ['декабря', 'желтоқсан'],
  ['пн', 'дс'], ['вт', 'сс'], ['ср', 'ср'], ['чт', 'бс'], ['пт', 'жм'], ['сб', 'сб'], ['вс', 'жс'],
  ['янв', 'қаң'], ['фев', 'ақп'], ['мар', 'нау'], ['апр', 'сәу'], ['май', 'мам'], ['июн', 'мау'],
  ['июл', 'шіл'], ['авг', 'там'], ['сен', 'қыр'], ['окт', 'қаз'], ['ноя', 'қар'], ['дек', 'жел'],
]

const PATTERNS = WORDS.map(([from, to]) => [new RegExp(`(?<![а-яёА-ЯЁ])${from}(?![а-яёА-ЯЁ])`, 'g'), to])

function toKazakh(text) {
  let out = text.replace(/\s?г\.(?=,|\s|$)/g, '').replace(/ в (?=\d)/g, ' ')
  PATTERNS.forEach(([pattern, to]) => {
    out = out.replace(pattern, to)
  })
  return out
}

function wrap(name) {
  const original = Date.prototype[name]
  Date.prototype[name] = function patched(locales, options) {
    const opts = { timeZone: ZONE, ...(options || {}) }
    if (typeof locales === 'string' && locales.startsWith('kk')) {
      return toKazakh(original.call(this, 'ru-RU', opts))
    }
    return original.call(this, locales, opts)
  }
}

if (!Date.prototype.__almaty) {
  ;['toLocaleString', 'toLocaleDateString', 'toLocaleTimeString'].forEach(wrap)
  Object.defineProperty(Date.prototype, '__almaty', { value: true })
}

export function almatyHour(value) {
  return Number(new Date(value).toLocaleTimeString('en-GB', { hour: '2-digit', hour12: false }).slice(0, 2)) % 24
}

export function almatyDay(value) {
  return new Date(value).toLocaleDateString('sv-SE')
}
