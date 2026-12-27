import { useEffect, useState } from 'react'
import { useLang } from '../i18n.jsx'
import { joinName, normalizeName, partOk, splitName } from '../names.js'

export default function NameFields({ value, onChange, idPrefix = 'name', required = true }) {
  const { t } = useLang()
  const initial = splitName(value)
  const [first, setFirst] = useState(initial.first)
  const [last, setLast] = useState(initial.last)
  const [touched, setTouched] = useState({ first: false, last: false })

  useEffect(() => {
    if (joinName(first, last) !== normalizeName(value)) {
      const next = splitName(value)
      setFirst(next.first)
      setLast(next.last)
    }
  }, [value])

  function change(nextFirst, nextLast) {
    setFirst(nextFirst)
    setLast(nextLast)
    onChange(joinName(nextFirst, nextLast))
  }

  const firstBad = touched.first && !partOk(first)
  const lastBad = touched.last && !partOk(last, true)

  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div>
        <label htmlFor={`${idPrefix}-first`} className="block text-sm font-medium">
          {t('name.first')}
        </label>
        <input
          id={`${idPrefix}-first`}
          className={`input mt-1 ${firstBad ? 'border-red-400' : ''}`}
          autoComplete="given-name"
          required={required}
          aria-invalid={firstBad}
          value={first}
          onBlur={() => setTouched((state) => ({ ...state, first: true }))}
          onChange={(event) => change(event.target.value, last)}
        />
        {firstBad && <p className="mt-1 text-xs text-red-600">{t('name.err')}</p>}
      </div>
      <div>
        <label htmlFor={`${idPrefix}-last`} className="block text-sm font-medium">
          {t('name.last')}
        </label>
        <input
          id={`${idPrefix}-last`}
          className={`input mt-1 ${lastBad ? 'border-red-400' : ''}`}
          autoComplete="family-name"
          required={required}
          aria-invalid={lastBad}
          value={last}
          onBlur={() => setTouched((state) => ({ ...state, last: true }))}
          onChange={(event) => change(first, event.target.value)}
        />
        {lastBad && <p className="mt-1 text-xs text-red-600">{t('name.err')}</p>}
      </div>
    </div>
  )
}
