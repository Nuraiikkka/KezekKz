import { useEffect, useState } from 'react'
import api from '../api.js'
import BackLink from '../components/BackLink.jsx'
import { useLang } from '../i18n.jsx'

export default function Board() {
  const { t, locale } = useLang()
  const [rows, setRows] = useState([])
  const [clinic, setClinic] = useState(null)
  const [clinics, setClinics] = useState([])
  const [filter, setFilter] = useState('all')
  const [showIdle, setShowIdle] = useState(false)

  useEffect(() => {
    api.get('/clinics/').then((response) => {
      setClinics(response.data)
      setClinic(response.data[0])
    })
  }, [])

  useEffect(() => {
    if (!clinic) return
    function load() {
      api.get(`/clinics/${clinic.slug}/board/`).then((response) => setRows(response.data))
    }
    load()
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  }, [clinic])

  const specialties = []
  rows.forEach((row) => {
    if (row.specialty_code && !specialties.some(([code]) => code === row.specialty_code)) {
      specialties.push([row.specialty_code, row.specialty])
    }
  })
  const bySpecialty = filter === 'all' ? rows : rows.filter((row) => row.specialty_code === filter)
  const busy = (row) => Boolean(row.now_serving) || row.next.length > 0
  const idle = bySpecialty.filter((row) => !busy(row))
  const shown = showIdle ? bySpecialty : bySpecialty.filter(busy)

  return (
    <div>
      <BackLink to="/" />
      <div className="mb-4 flex items-end justify-between">
        <h1 className="text-2xl font-semibold">{t('board.title')}</h1>
        {clinics.length > 1 ? (
          <select
            aria-label={t('c.clinics')}
            className="input w-auto"
            value={clinic ? clinic.id : ''}
            onChange={(event) => {
              setClinic(clinics.find((item) => String(item.id) === event.target.value))
              setFilter('all')
            }}
          >
            {clinics.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        ) : (
          <span className="text-sm text-slate-500">{clinic ? clinic.name : ''}</span>
        )}
      </div>

      <div className="mb-4 flex items-center gap-2">
        <label htmlFor="board-filter" className="text-sm text-slate-600">
          {t('board.filter')}
        </label>
        <select id="board-filter" className="input w-auto" value={filter} onChange={(event) => setFilter(event.target.value)}>
          <option value="all">{t('board.allsp')}</option>
          {specialties.map(([code, name]) => (
            <option key={code} value={code}>
              {t('sp.' + name, name)}
            </option>
          ))}
        </select>
      </div>

      {rows.length > 0 && rows.every((row) => !row.open_today) && (
        <p className="mb-4 rounded-xl bg-slate-100 p-4 text-center text-lg font-medium text-slate-700" role="status">
          {t('board.closed')}
          {rows.find((row) => row.next_open)
            ? ` ${t('board.opensat')} ${new Date(rows.filter((row) => row.next_open).map((row) => row.next_open).sort()[0]).toLocaleString(locale, { weekday: 'long', hour: '2-digit', minute: '2-digit', hour12: false })}.`
            : ''}
        </p>
      )}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {shown.map((row) => (
          <div key={row.room} className="overflow-hidden rounded-2xl bg-brand-900 text-white shadow-lg">
            <div className="flex items-center justify-between gap-2 bg-brand-700 px-4 py-2 text-sm">
              <span className="min-w-0">
                <span className="block truncate">{row.sensitive ? t('board.private') : row.doctor}</span>
                {!row.sensitive && row.specialty && (
                  <span className="block truncate text-xs text-brand-200">{t('sp.' + row.specialty, row.specialty)}</span>
                )}
              </span>
              <span className="rounded-md bg-white/20 px-2 py-0.5">
                {t('t.room')} {row.room}
              </span>
            </div>
            <div className="px-4 py-4 text-center">
              <div className="text-xs uppercase tracking-wide text-brand-200">{t('board.serving')}</div>
              <div className="text-7xl font-bold tabular-nums">{row.now_serving || '—'}</div>
              <div className="mt-3 text-xs uppercase tracking-wide text-brand-200">{t('board.next')}</div>
              <div className="mt-1 flex justify-center gap-2">
                {row.next.length === 0 && <span className="text-brand-200">{row.open_today ? t('board.nobody') : t('board.closedrow')}</span>}
                {row.next.map((number) => (
                  <span key={number} className="rounded-lg bg-white/15 px-3 py-1 text-xl font-semibold tabular-nums">
                    {number}
                  </span>
                ))}
              </div>
              {row.delay_minutes > 0 && (
                <div className="mt-3 text-sm text-amber-300">
                  {t('board.late')}: {row.delay_minutes} {t('t.min')}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
      {shown.length === 0 && <p className="text-center text-slate-500">{t('board.nobody')}</p>}
      {idle.length > 0 && (
        <button onClick={() => setShowIdle(!showIdle)} className="btn-light mx-auto mt-4 block">
          {showIdle ? t('board.hideidle') : `${t('board.showidle')} (${idle.length})`}
        </button>
      )}
      <p className="mt-4 text-center text-xs text-slate-500">{t('board.hint')}</p>
    </div>
  )
}
