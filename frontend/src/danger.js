import data from './danger.json'

const COMPILED = Object.entries(data.patterns).map(([flag, list]) => [
  flag,
  list.map((source) => new RegExp(source.replaceAll('\\w', '[\\p{L}\\d_]').replaceAll('ё', 'е'), 'iu')),
])

const TEXT_KEYS = ['reason_text', 'symptoms_text', 'conditions_text']

export function dangerFlags(answers) {
  const text = TEXT_KEYS.map((key) => String((answers && answers[key]) || ''))
    .join(' ')
    .toLowerCase()
    .replaceAll('ё', 'е')
  const found = []
  COMPILED.forEach(([flag, patterns]) => {
    for (const pattern of patterns) {
      const match = pattern.exec(text)
      if (!match) continue
      const before = text.slice(Math.max(0, match.index - 14), match.index)
      const negated = data.negations.some((word) => before.includes(word))
      if (negated && !(flag === 'crisis' && !data.words.includes(pattern.source))) continue
      found.push(flag)
      break
    }
  })
  return found
}
