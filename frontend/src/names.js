const WORD = /^\p{L}+(?:[-'’]\p{L}+)*$/u
const SHORT_SURNAMES = ['ю', 'и', 'о', 'э']

export function normalizeName(value) {
  return String(value || '').trim().replace(/\s+/g, ' ')
}

export function joinName(first, last) {
  return normalizeName(`${first} ${last}`)
}

export function splitName(full) {
  const words = normalizeName(full).split(' ').filter(Boolean)
  return { first: words[0] || '', last: words.slice(1).join(' ') }
}

function letters(word) {
  return (word.match(/\p{L}/gu) || []).length
}

export function fullNameOk(value) {
  const words = normalizeName(value).split(' ')
  if (words.length < 2 || !words.every((word) => WORD.test(word))) return false
  return words.every((word, index) => letters(word) >= 2 || (words.length === 2 && index === 1 && SHORT_SURNAMES.includes(word.toLowerCase())))
}

export function partOk(value, isLast = false) {
  const name = normalizeName(value)
  if (!name) return false
  const words = name.split(' ')
  if (!words.every((word) => WORD.test(word))) return false
  return words.every((word) => letters(word) >= 2) || (isLast && SHORT_SURNAMES.includes(name.toLowerCase()))
}
