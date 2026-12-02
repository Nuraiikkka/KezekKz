import { useCallback, useEffect, useState } from 'react'
import api, { getErrorText } from '../api.js'
import { useLang } from '../i18n.jsx'
import { staffHeaders } from '../staffApi.js'

export default function TimeOffEditor({ doctorId }) {
  const { t, locale } = useLang()
  const today = new Date().toLocaleDateString('sv-SE')
  const [items, setItems] = useState([])
  const [form, setForm] = useState({ date_from: today, date_to: today, whole: true, start_time: '12:00', end_time: '13:00', reason: '' })
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(() => {
    api.get(`/staff/manage/doctors/${doctorId}/time-off/`, staffHeaders()).then((response) => setItems(response.data))
  }, [doctorId])

  useEffect(() => {
    load()
  }, [load])

  function add(event) {
    event.preventDefault()
    setError('')
    setMessage('')
    const body = { date_from: form.date_from, date_to: form.date_to || form.date_from, reason: form.reason }
    if (!form.whole) {
      body.start_time = form.start_time
      body.end_time = form.end_time
    }
    api
      .post(`/staff/manage/doctors/${doctorId}/time-off/`, body, staffHeaders())
      .then((response) => {
        const info = [`${response.data.free_slots_removed} ${t('c.slotsmade')}`]
        if (response.data.booked_visits_in_range > 0) info.push(`${response.data.booked_visits_in_range} ${t('c.bookedin')}`)
        setMessage(info.join('. '))
        load()
      })
      .catch((err) => setError(getErrorText(err)))
  }

  function remove(id) {
    api
      .delete(`/staff/manage/time-off/${id}/`, staffHeaders())
      .then(load)
      .catch((err) => setError(getErrorText(err)))
  }

  function describe(item) {
    const from = new Date(`${item.date_from}T12:00:00`).toLocaleDateString(locale, { dateStyle: 'medium' })
    const to = new Date(`${item.date_to}T12:00:00`).toLocaleDateString(locale, { dateStyle: 'medium' })
    const days = item.date_from === item.date_to ? from : `${from} – ${to}`
    const hours = item.start_time ? ` · ${item.start_time.slice(0, 5)}–${item.end_time.slice(0, 5)}` : ` · ${t('c.wholeday')}`
    return `${days}${hours}${item.reason ? ` · ${item.reason}` : ''}`
  }

  return (
    <div className="mt-3 rounded-xl bg-slate-50 p-3">
      <h4 className="mb-2 font-medium">{t('c.timeoff')}</h4>
      {items.length === 0 && <p className="mb-2 text-sm text-slate-500">{t('c.timeoffempty')}</p>}
      <ul className="mb-3 space-y-1">
        {items.map((item) => (
          <li key={item.id} className="flex items-center justify-between gap-2 text-sm">
            <span>{describe(item)}</span>
            <button type="button" onClick={() => remove(item.id)} className="text-slate-500 underline">
              {t('c.delete')}
            </button>
          </li>
        ))}
      </ul>
      <form onSubmit={add} className="grid gap-2 sm:grid-cols-4">
        <label className="text-sm text-slate-600">
          {t('c.date')}
          <input type="date" className="input mt-1" value={form.date_from} onChange={(e) => setForm({ ...form, date_from: e.target.value, date_to: form.date_to < e.target.value ? e.target.value : form.date_to })} />
        </label>
        <label className="text-sm text-slate-600">
          {t('c.dateto')}
          <input type="date" className="input mt-1" value={form.date_to} min={form.date_from} onChange={(e) => setForm({ ...form, date_to: e.target.value })} />
        </label>
        <label className="flex items-end gap-2 pb-2 text-sm text-slate-700 sm:col-span-2">
          <input type="checkbox" className="accent-emerald-700" checked={form.whole} onChange={(e) => setForm({ ...form, whole: e.target.checked })} />
          {t('c.wholeday')}
        </label>
        {!form.whole && (
          <>
            <label className="text-sm text-slate-600">
              {t('c.timefrom')}
              <input type="time" className="input mt-1" value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} />
            </label>
            <label className="text-sm text-slate-600">
              {t('c.timeto')}
              <input type="time" className="input mt-1" value={form.end_time} onChange={(e) => setForm({ ...form, end_time: e.target.value })} />
            </label>
          </>
        )}
        <label className="text-sm text-slate-600 sm:col-span-2">
          {t('c.reason')}
          <input className="input mt-1" value={form.reason} maxLength={200} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
        </label>
        <button className="btn self-end sm:col-span-1">{t('c.addtimeoff')}</button>
      </form>
      {message && <p className="mt-2 text-sm text-brand-700">{message}</p>}
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
    </div>
  )
}
