import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { getErrorText } from '../api.js'
import BackLink from '../components/BackLink.jsx'
import EmptyState from '../components/EmptyState.jsx'
import DateRange from '../components/DateRange.jsx'
import { useLang } from '../i18n.jsx'
import { presetRange, staffHeaders } from '../staffApi.js'

export default function Stats() {
  const { t, lang } = useLang()
  const [range, setRange] = useState(() => presetRange('last30'))
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get(`/staff/stats/?date_from=${range.from}&date_to=${range.to}`, staffHeaders())
      .then((response) => setData(response.data))
      .catch((err) => setError(err.response && [401, 403].includes(err.response.status) ? '401' : getErrorText(err)))
  }, [range])

  if (error === '401') {
    return <EmptyState title={t('nf.staff')} text={t('nf.stafftext')} to="/staff" action={t('nf.stafflogin')} />
  }
  if (!data) return <p className="text-slate-500">{error || t('loading')}</p>

  const hours = data.by_hour.filter((item) => item.count > 0)
  const maxHour = Math.max(1, ...hours.map((item) => item.count))
  const visitsWord = (count) => {
    if (lang !== 'ru') return t('st.completed')
    const last = count % 10
    const tens = count % 100
    if (last === 1 && tens !== 11) return t('st.completed1')
    if (last >= 2 && last <= 4 && (tens < 12 || tens > 14)) return t('st.completed2')
    return t('st.completed')
  }

  const cards = [
    [t('st.visits'), data.total],
    [t('st.revenue'), `${data.revenue.toLocaleString('ru-RU')} ₸`],
    [t('st.done'), data.completed],
    [t('st.noshowrate'), `${data.no_show_rate}%`],
    [t('st.cancel'), data.cancelled],
    [t('st.rating'), data.avg_rating ? `${data.avg_rating} ★` : '—'],
    [t('st.delay'), `${data.avg_delay_minutes} ${t('t.min')}`],
  ]

  return (
    <div>
      <BackLink to="/staff" />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold">{t('st.title')}</h1>
        <Link to="/staff" className="text-sm text-slate-500 underline">
          {t('st.back')}
        </Link>
      </div>

      <div className="mt-3">
        <DateRange value={range} onChange={setRange} />
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
        {cards.map(([label, value]) => (
          <div key={label} className="card text-center">
            <div className="text-2xl font-bold text-brand-700">{value}</div>
            <div className="text-xs text-slate-500">{label}</div>
          </div>
        ))}
      </div>

      <div className="card mt-4">
        <h2 className="mb-3 font-medium">{t('st.hours')}</h2>
        {hours.length === 0 && <p className="text-sm text-slate-500">{t('st.nodata')}</p>}
        <div className="space-y-1">
          {hours.map((item) => (
            <div key={item.hour} className="flex items-center gap-2 text-sm">
              <span className="w-12 shrink-0 tabular-nums text-slate-500">{String(item.hour).padStart(2, '0')}:00</span>
              <div className="h-4 flex-1 rounded bg-slate-100">
                <div className="h-4 rounded bg-brand-500" style={{ width: `${(item.count / maxHour) * 100}%` }} />
              </div>
              <span className="w-6 shrink-0 text-right tabular-nums">{item.count}</span>
            </div>
          ))}
        </div>
      </div>

      {data.by_method.length > 0 && (
        <div className="card mt-4">
          <h2 className="mb-3 font-medium">{t('st.methods')}</h2>
          <div className="space-y-1 text-sm">
            {data.by_method.map((item) => (
              <div key={item.method} className="flex justify-between">
                <span>{t('p.' + item.method)}</span>
                <span className="font-medium">{item.amount.toLocaleString('ru-RU')} ₸</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {data.comments.length > 0 && (
        <div className="card mt-4">
          <h2 className="mb-3 font-medium">{t('st.comments')}</h2>
          <div className="space-y-3 text-sm">
            {data.comments.map((item, index) => (
              <div key={index}>
                <div className="text-amber-400">{'★'.repeat(item.rating)}</div>
                <div>“{item.comment}”</div>
                <div className="text-xs text-slate-500">{item.doctor}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="card mt-4">
        <h2 className="mb-3 font-medium">{t('st.doctors')}</h2>
        <div className="space-y-3">
          {data.by_doctor.map((item) => (
            <div key={item.doctor} className="flex items-center justify-between gap-3 text-sm">
              <div>
                <div className="font-medium">{item.doctor}</div>
                <div className="text-xs text-slate-500">
                  {t('sp.' + item.specialty, item.specialty)} · {item.completed} {visitsWord(item.completed)}
                </div>
              </div>
              <div className="text-right">
                <div>
                  ~{item.visit_minutes} {t('t.min')}
                </div>
                <div className="text-xs text-slate-500">
                  {item.real_data ? t('st.real') : t('st.default')} · {item.rating ? `${item.rating} ★` : t('st.noratings')}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
