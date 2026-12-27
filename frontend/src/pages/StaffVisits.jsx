import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { getErrorText } from '../api.js'
import { StatusBadge } from '../components/Badge.jsx'
import ConfirmCash from '../components/ConfirmCash.jsx'
import DateRange from '../components/DateRange.jsx'
import EmptyState from '../components/EmptyState.jsx'
import Pagination from '../components/Pagination.jsx'
import { useLang } from '../i18n.jsx'
import { relationText } from '../relation.js'
import { clearFilters, detectPreset, loadFilters, presetRange, saveFilters, staffHeaders } from '../staffApi.js'

const STATUSES = ['all', 'active', 'booked', 'checked_in', 'in_progress', 'completed', 'no_show', 'cancelled']

function Summary({ data, title }) {
  const { t } = useLang()
  const cards = [
    [t('j.visits'), data.total],
    [t('j.patients'), data.patients],
    [t('j.completed'), data.completed],
    [t('j.noshow'), data.no_show],
    [t('j.cancelled'), data.cancelled],
    [t('j.revenue'), `${data.revenue.toLocaleString('ru-RU')} ₸`],
  ]
  return (
    <section aria-label={title} className="card">
      <h2 className="mb-3 text-lg font-semibold">{title}</h2>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {cards.map(([label, value]) => (
          <div key={label} className="rounded-xl bg-slate-50 p-3 text-center">
            <div className="text-xl font-bold text-brand-700">{value}</div>
            <div className="text-xs text-slate-500">{label}</div>
          </div>
        ))}
      </div>
    </section>
  )
}

export default function StaffVisits() {
  const { t, locale } = useLang()
  const saved = useState(() => loadFilters('visits'))[0]
  const [range, setRange] = useState(() => {
    if (saved.preset) return presetRange(saved.preset)
    if (saved.from && saved.to) return { from: saved.from, to: saved.to }
    return presetRange('today')
  })
  const [doctors, setDoctors] = useState([])
  const [doctor, setDoctor] = useState(saved.doctor || 'all')
  const [status, setStatus] = useState(saved.status || 'all')
  const [query, setQuery] = useState(saved.query || '')
  const [search, setSearch] = useState((saved.query || '').trim())
  const searchRef = useRef((saved.query || '').trim())
  const [pageSize, setPageSize] = useState(saved.pageSize || 20)
  const [page, setPage] = useState(saved.page || 1)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [denied, setDenied] = useState(false)

  useEffect(() => {
    api.get('/clinics/').then(async (response) => {
      const lists = await Promise.all(response.data.map((clinic) => api.get(`/clinics/${clinic.slug}/doctors/`).then((r) => r.data)))
      const all = lists.flat()
      setDoctors(all)
      setDoctor((current) => (current === 'all' || all.some((item) => String(item.id) === String(current)) ? current : 'all'))
    })
  }, [])

  useEffect(() => {
    saveFilters('visits', { preset: detectPreset(range), from: range.from, to: range.to, doctor, status, query, page, pageSize })
  }, [range, doctor, status, query, page, pageSize])

  function resetFilters() {
    clearFilters('visits')
    setRange(presetRange('today'))
    setDoctor('all')
    setStatus('all')
    setQuery('')
    setSearch('')
    searchRef.current = ''
    setPageSize(20)
    setPage(1)
  }

  useEffect(() => {
    const timer = setTimeout(() => {
      const next = query.trim()
      if (next !== searchRef.current) {
        searchRef.current = next
        setSearch(next)
        setPage(1)
      }
    }, 350)
    return () => clearTimeout(timer)
  }, [query])

  const load = useCallback(() => {
    const params = new URLSearchParams({ date_from: range.from, date_to: range.to, page: String(page), page_size: String(pageSize), status })
    if (doctor !== 'all') params.set('doctor', doctor)
    if (search) params.set('q', search)
    api
      .get(`/staff/visits/?${params.toString()}`, staffHeaders())
      .then((response) => {
        setData(response.data)
        setError('')
        if (response.data.page !== page) setPage(response.data.page)
      })
      .catch((err) => {
        if (err.response && err.response.status === 401) setDenied(true)
        else setError(getErrorText(err))
      })
  }, [range, doctor, status, search, page, pageSize])

  useEffect(() => {
    load()
  }, [load])

  function change(setter) {
    return (value) => {
      setter(value)
      setPage(1)
    }
  }

  if (denied) return <EmptyState title={t('nf.staff')} text={t('nf.stafftext')} to="/staff" action={t('nf.stafflogin')} />

  const sameDay = range.from === range.to
  const label = sameDay
    ? new Date(`${range.from}T12:00:00`).toLocaleDateString(locale, { dateStyle: 'full' })
    : `${new Date(`${range.from}T12:00:00`).toLocaleDateString(locale, { dateStyle: 'medium' })} – ${new Date(`${range.to}T12:00:00`).toLocaleDateString(locale, { dateStyle: 'medium' })}`

  function exportExcel() {
    const params = new URLSearchParams({ date_from: range.from, date_to: range.to, status })
    if (doctor !== 'all') params.set('doctor', doctor)
    if (search) params.set('q', search)
    api
      .get(`/staff/visits/export/?${params.toString()}`, { ...staffHeaders(), responseType: 'blob' })
      .then((response) => {
        const url = URL.createObjectURL(response.data)
        const link = document.createElement('a')
        link.href = url
        link.download = `visits-${range.from}-${range.to}.csv`
        link.click()
        URL.revokeObjectURL(url)
      })
      .catch((err) => setError(getErrorText(err)))
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t('j.title')}</h1>
      <DateRange value={range} onChange={change(setRange)} />
      <div className="text-right">
        <button type="button" onClick={resetFilters} className="text-sm text-slate-500 underline">
          {t('j.reset')}
        </button>
      </div>

      <div className="card grid gap-3 sm:grid-cols-4">
        <label className="text-sm text-slate-600">
          {t('j.doctor')}
          <select className="input mt-1" value={doctor} onChange={(event) => change(setDoctor)(event.target.value)}>
            <option value="all">{t('j.alldoc')}</option>
            {doctors.map((item) => (
              <option key={item.id} value={item.id}>
                {item.full_name} ({t('sp.' + item.specialty, item.specialty)})
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-slate-600">
          {t('j.status')}
          <select className="input mt-1" value={status} onChange={(event) => change(setStatus)(event.target.value)}>
            {STATUSES.map((item) => (
              <option key={item} value={item}>
                {item === 'all' ? t('j.allst') : item === 'active' ? t('j.active') : t('status.' + item, item)}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-slate-600 sm:col-span-1">
          {t('j.search')}
          <input className="input mt-1" value={query} onChange={(event) => setQuery(event.target.value)} />
        </label>
        <label className="text-sm text-slate-600">
          {t('j.perpage')}
          <select className="input mt-1" value={pageSize} onChange={(event) => change(setPageSize)(Number(event.target.value))}>
            {[20, 50, 100].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
      </div>

      <button type="button" onClick={exportExcel} className="btn-light mb-3">
        {t('j.export')}
      </button>

      {error && <p className="text-red-600">{error}</p>}
      {!data && !error && <p className="text-slate-500">{t('loading')}</p>}

      {data && (
        <>
          <p className="text-sm text-slate-600">
            {label} · {t('j.shown')}: {data.results.length} {t('j.of')} {data.count}
          </p>
          {data.results.length === 0 && <p className="card text-slate-600">{t('j.empty')}</p>}
          <div className="space-y-2">
            {data.results.map((item) => (
              <div key={item.id} className="card flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <div className="font-medium">
                    #{item.queue_number} {item.for_member ? item.for_member.name : item.patient_name}
                    {item.for_member && (
                      <span className="ml-2 rounded-full bg-sky-100 px-2 py-0.5 text-xs font-medium text-sky-800">
                        {relationText(t, item.for_member)}
                      </span>
                    )}
                  </div>
                  <div className="text-sm text-slate-500">
                    {new Date(item.slot_start).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short', hour12: false })} · {item.doctor} ·{' '}
                    {t('sp.' + item.specialty, item.specialty)}
                  </div>
                  <div className="text-sm text-slate-500">
                    {t('j.contact')}: {item.patient_name} · {item.patient_phone}
                  </div>
                </div>
                <div className="flex items-start gap-3 text-right text-sm">
                  <div>
                    <StatusBadge status={item.status} />
                    {item.payment && item.payment.status === 'paid' ? (
                      <>
                        <div className="mt-1 font-medium text-brand-700">
                          {item.payment.amount.toLocaleString('ru-RU')} ₸ · {t('p.paid')}
                        </div>
                        {item.payment.confirmed_by && <div className="text-xs text-slate-500">{t('p.confirmedby')}: {item.payment.confirmed_by}</div>}
                      </>
                    ) : item.payment ? (
                      <>
                        <div className="mt-1 font-medium text-amber-700">{item.payment.amount.toLocaleString('ru-RU')} ₸</div>
                        <div className="text-xs text-amber-700">
                          {t('j.waitcash')} · № {item.payment.receipt_number}
                        </div>
                      </>
                    ) : item.billed ? (
                      <>
                        <div className="mt-1 font-medium text-amber-700">{item.price.toLocaleString('ru-RU')} ₸</div>
                        <div className="text-xs text-slate-500">{t('j.waitpatient')}</div>
                      </>
                    ) : item.status === 'completed' ? (
                      <div className="mt-1 text-xs text-slate-500">{t('j.nobill')}</div>
                    ) : null}
                  </div>
                  <Link to={`/staff/patients/${item.patient_id}`} className="btn-light px-3 py-1 text-sm">
                    {t('j.open')}
                  </Link>
                </div>
                {item.payment && item.payment.status !== 'paid' && (
                  <div className="w-full rounded-xl bg-amber-50 p-3 text-left">
                    <p className="text-sm text-amber-900">{t('s.cashrule')}</p>
                    <ConfirmCash item={item} onDone={load} />
                  </div>
                )}
              </div>
            ))}
          </div>
          <Pagination page={data.page} pages={data.pages} onChange={setPage} />
          <Summary data={data.summary} title={`${t('j.total')}: ${label}`} />
        </>
      )}
    </div>
  )
}
