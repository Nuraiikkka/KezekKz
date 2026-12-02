import { useLang } from '../i18n.jsx'
import { presetRange, shiftRange } from '../staffApi.js'

const PRESETS = ['today', 'yesterday', 'week', 'lastweek', 'month', 'lastmonth', 'last30']

export default function DateRange({ value, onChange }) {
  const { t } = useLang()

  function active(name) {
    const range = presetRange(name)
    return range.from === value.from && range.to === value.to
  }

  function setFrom(from) {
    onChange({ from, to: from > value.to ? from : value.to })
  }

  function setTo(to) {
    onChange({ from: to < value.from ? to : value.from, to })
  }

  return (
    <div className="card">
      <div className="flex flex-wrap items-end gap-2">
        <button type="button" onClick={() => onChange(shiftRange(value, -1))} aria-label={t('date.prev')} className="btn-light min-h-11 px-3">
          ‹
        </button>
        <label className="text-sm text-slate-600">
          {t('date.from')}
          <input type="date" className="input mt-1 w-40" value={value.from} onChange={(event) => event.target.value && setFrom(event.target.value)} />
        </label>
        <label className="text-sm text-slate-600">
          {t('date.to')}
          <input type="date" className="input mt-1 w-40" value={value.to} onChange={(event) => event.target.value && setTo(event.target.value)} />
        </label>
        <button type="button" onClick={() => onChange(shiftRange(value, 1))} aria-label={t('date.next')} className="btn-light min-h-11 px-3">
          ›
        </button>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {PRESETS.map((name) => (
          <button
            key={name}
            type="button"
            onClick={() => onChange(presetRange(name))}
            className={`min-h-9 rounded-full px-3 py-1 text-sm ${active(name) ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'}`}
          >
            {t('date.' + name)}
          </button>
        ))}
      </div>
    </div>
  )
}
