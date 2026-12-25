import { useEffect, useState } from 'react'
import api, { getErrorText } from '../api.js'
import { useLang } from '../i18n.jsx'

function dayKey(value) {
  return new Date(value).toLocaleDateString('sv-SE')
}

export default function Reschedule({ appointment, token, onMoved }) {
  const { t, locale } = useLang()
  const [open, setOpen] = useState(false)
  const [slots, setSlots] = useState([])
  const [day, setDay] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!open) return
    api
      .get(`/clinics/${appointment.clinic_slug}/slots/?specialty=${appointment.specialty_code}`)
      .then((response) => {
        const free = response.data.filter((slot) => slot.id !== appointment.slot_id)
        setSlots(free)
        if (free.length) setDay(dayKey(free[0].start))
      })
      .catch((err) => setError(getErrorText(err)))
  }, [open, appointment.clinic_slug, appointment.specialty_code, appointment.slot_id])

  if (appointment.status !== 'booked') return null

  const days = [...new Set(slots.map((slot) => dayKey(slot.start)))].slice(0, 7)
  const visible = slots.filter((slot) => dayKey(slot.start) === day)

  function pick(slot) {
    const when = new Date(slot.start).toLocaleString(locale, { weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit', hour12: false })
    if (!window.confirm(`${t('rs.confirm')} ${when}, ${slot.doctor}?`)) return
    setError('')
    setBusy(true)
    api
      .post(`/appointments/${token}/move/`, { slot_id: slot.id })
      .then((response) => {
        setOpen(false)
        onMoved(response.data)
      })
      .catch((err) => setError(getErrorText(err)))
      .finally(() => setBusy(false))
  }

  if (!open) {
    return (
      <button onClick={() => setOpen(true)} className="btn-light">
        {t('rs.button')}
      </button>
    )
  }

  return (
    <div role="region" aria-label={t('rs.title')} className="card mt-4 w-full border-brand-200">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold">{t('rs.title')}</h2>
        <button onClick={() => setOpen(false)} className="text-sm text-slate-500 underline">
          {t('c.close')}
        </button>
      </div>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      {slots.length === 0 && !error && <p className="mt-2 text-sm text-slate-500">{t('rs.none')}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        {days.map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setDay(key)}
            className={`rounded-full px-3 py-1 text-sm ${day === key ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'}`}
          >
            {new Date(key + 'T12:00:00+05:00').toLocaleDateString(locale, { weekday: 'short', day: 'numeric', month: 'short' })}
          </button>
        ))}
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
        {visible.map((slot) => (
          <button key={slot.id} disabled={busy} onClick={() => pick(slot)} className="rounded-xl border border-slate-200 p-2 text-left text-sm hover:bg-brand-50">
            <span className="block font-semibold">{new Date(slot.start).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit', hour12: false })}</span>
            <span className="block text-xs text-slate-500">{slot.doctor}</span>
          </button>
        ))}
      </div>
    </div>
  )
}
