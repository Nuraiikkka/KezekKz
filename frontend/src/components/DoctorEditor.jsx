import { useState } from 'react'
import api, { getErrorText } from '../api.js'
import { useLang } from '../i18n.jsx'
import { staffHeaders } from '../staffApi.js'
import PhotoPicker from './PhotoPicker.jsx'
import TimeOffEditor from './TimeOffEditor.jsx'

function hhmm(value, fallback) {
  return value ? value.slice(0, 5) : fallback
}

function blankDay(weekday, from) {
  return {
    on: false,
    start: from ? from.start : '09:00',
    end: from ? from.end : '18:00',
    has_break: from ? from.has_break : true,
    break_start: from ? from.break_start : '13:00',
    break_end: from ? from.break_end : '14:00',
    weekday,
  }
}

function buildDays(doctor) {
  const list = [0, 1, 2, 3, 4, 5, 6].map((weekday) => blankDay(weekday))
  if (!doctor) {
    list.slice(0, 6).forEach((day) => {
      day.on = true
    })
    return list
  }
  doctor.schedule.forEach((item) => {
    list[item.weekday] = {
      weekday: item.weekday,
      on: true,
      start: hhmm(item.start_time, '09:00'),
      end: hhmm(item.end_time, '18:00'),
      has_break: Boolean(item.break_start),
      break_start: hhmm(item.break_start, '13:00'),
      break_end: hhmm(item.break_end, '14:00'),
    }
  })
  return list
}

export default function DoctorEditor({ doctor, clinicId, specialties, onSaved, onCancel }) {
  const { t } = useLang()
  const isNew = !doctor
  const [form, setForm] = useState({
    full_name: doctor ? doctor.full_name : '',
    specialty: doctor ? String(doctor.specialty) : specialties[0] ? String(specialties[0].id) : '',
    room: doctor ? doctor.room : '',
  })
  const [names, setNames] = useState({
    kk: (doctor && doctor.translations && doctor.translations.kk && doctor.translations.kk.full_name) || '',
    en: (doctor && doctor.translations && doctor.translations.en && doctor.translations.en.full_name) || '',
  })
  const [days, setDays] = useState(() => buildDays(doctor))
  const [current, setCurrent] = useState(doctor)
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')

  function patchDay(weekday, change) {
    setDays(days.map((day) => (day.weekday === weekday ? { ...day, ...change } : day)))
  }

  function copyFirstToAll() {
    const source = days.find((day) => day.on)
    if (!source) return
    setDays(days.map((day) => (day.on ? { ...source, weekday: day.weekday, on: true } : day)))
  }

  function weekdaysPreset(count) {
    const source = days.find((day) => day.on) || days[0]
    setDays(days.map((day) => (day.weekday < count ? { ...source, weekday: day.weekday, on: true } : { ...day, on: false })))
  }

  function save(event) {
    event.preventDefault()
    setError('')
    setInfo('')
    const schedule = days
      .filter((day) => day.on)
      .map((day) => ({
        weekday: day.weekday,
        start_time: day.start,
        end_time: day.end,
        break_start: day.has_break ? day.break_start : null,
        break_end: day.has_break ? day.break_end : null,
      }))
    const body = { clinic: clinicId, specialty: Number(form.specialty), full_name: form.full_name.trim(), room: form.room.trim(), schedule, translations: { kk: { full_name: names.kk.trim() }, en: { full_name: names.en.trim() } } }
    const request = isNew
      ? api.post('/staff/manage/doctors/', body, staffHeaders())
      : api.patch(`/staff/manage/doctors/${doctor.id}/`, body, staffHeaders())
    request
      .then((response) => {
        setCurrent(response.data)
        setInfo(t('c.saved'))
        onSaved(response.data, isNew)
      })
      .catch((err) => setError(getErrorText(err)))
  }

  function makeSlots() {
    api
      .post(`/staff/manage/doctors/${current.id}/slots/`, { days: 14 }, staffHeaders())
      .then((response) => setInfo(`${t('c.slotscreated')}: ${response.data.created}`))
      .catch((err) => setError(getErrorText(err)))
  }

  function photoChanged(updated) {
    setCurrent(updated)
    onSaved(updated, false)
  }

  return (
    <div className="mt-3 rounded-xl border border-slate-200 p-3">
      {current && <PhotoPicker doctor={current} onChange={photoChanged} />}
      <form onSubmit={save} className="mt-3 grid gap-3 sm:grid-cols-2">
        <label className="text-sm text-slate-600 sm:col-span-2">
          {t('c.fullname')}
          <input className="input mt-1" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
        </label>
        <label className="text-sm text-slate-600">
          {t('c.fullname')} · Қазақша
          <input className="input mt-1" value={names.kk} onChange={(e) => setNames({ ...names, kk: e.target.value })} />
        </label>
        <label className="text-sm text-slate-600">
          {t('c.fullname')} · English
          <input className="input mt-1" value={names.en} onChange={(e) => setNames({ ...names, en: e.target.value })} />
        </label>
        <label className="text-sm text-slate-600">
          {t('c.specialty')}
          <select className="input mt-1" value={form.specialty} onChange={(e) => setForm({ ...form, specialty: e.target.value })}>
            {specialties.map((item) => (
              <option key={item.id} value={item.id}>
                {t('sp.' + item.name, item.name)}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-slate-600">
          {t('c.room')}
          <input className="input mt-1" value={form.room} maxLength={20} onChange={(e) => setForm({ ...form, room: e.target.value })} />
        </label>
        <fieldset className="sm:col-span-2">
          <legend className="text-sm font-medium text-slate-700">{t('c.schedule')}</legend>
          <div className="mt-2 flex flex-wrap gap-2 text-sm">
            <button type="button" onClick={() => weekdaysPreset(5)} className="rounded-full bg-slate-100 px-3 py-1 hover:bg-slate-200">
              {t('c.presetweek')}
            </button>
            <button type="button" onClick={() => weekdaysPreset(6)} className="rounded-full bg-slate-100 px-3 py-1 hover:bg-slate-200">
              {t('c.presetsix')}
            </button>
            <button type="button" onClick={copyFirstToAll} className="rounded-full bg-slate-100 px-3 py-1 hover:bg-slate-200">
              {t('c.copyfirst')}
            </button>
          </div>
          <div className="mt-2 divide-y divide-slate-100 rounded-xl border border-slate-200">
            {days.map((day) => (
              <div key={day.weekday} className={`flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2 ${day.on ? '' : 'bg-slate-50'}`}>
                <label className="flex w-20 cursor-pointer items-center gap-2 font-medium">
                  <input type="checkbox" className="accent-emerald-700" checked={day.on} onChange={(e) => patchDay(day.weekday, { on: e.target.checked })} />
                  {t('wd.' + day.weekday)}
                </label>
                {day.on ? (
                  <>
                    <div className="flex items-center gap-1">
                      <input type="time" aria-label={`${t('wd.' + day.weekday)} ${t('c.from')}`} className="input w-28 py-1" value={day.start} onChange={(e) => patchDay(day.weekday, { start: e.target.value })} />
                      <span>–</span>
                      <input type="time" aria-label={`${t('wd.' + day.weekday)} ${t('c.to')}`} className="input w-28 py-1" value={day.end} onChange={(e) => patchDay(day.weekday, { end: e.target.value })} />
                    </div>
                    <label className="flex items-center gap-1 text-sm text-slate-600">
                      <input type="checkbox" className="accent-emerald-700" checked={day.has_break} onChange={(e) => patchDay(day.weekday, { has_break: e.target.checked })} />
                      {t('c.break')}
                    </label>
                    <div className="flex items-center gap-1">
                      <input type="time" disabled={!day.has_break} aria-label={`${t('wd.' + day.weekday)} ${t('c.break')} ${t('c.from')}`} className="input w-28 py-1 disabled:opacity-40" value={day.break_start} onChange={(e) => patchDay(day.weekday, { break_start: e.target.value })} />
                      <span>–</span>
                      <input type="time" disabled={!day.has_break} aria-label={`${t('wd.' + day.weekday)} ${t('c.break')} ${t('c.to')}`} className="input w-28 py-1 disabled:opacity-40" value={day.break_end} onChange={(e) => patchDay(day.weekday, { break_end: e.target.value })} />
                    </div>
                  </>
                ) : (
                  <span className="text-sm text-slate-400">{t('c.dayoff')}</span>
                )}
              </div>
            ))}
          </div>
        </fieldset>
        <p className="text-xs text-slate-500 sm:col-span-2">{t('c.slotsinfo')}</p>
        {error && <p className="text-sm text-red-600 sm:col-span-2">{error}</p>}
        {info && <p className="text-sm text-brand-700 sm:col-span-2">{info}</p>}
        <div className="flex flex-wrap gap-2 sm:col-span-2">
          <button disabled={form.full_name.trim().length < 2 || !form.specialty || !days.some((day) => day.on)} className="btn">
            {t('c.save')}
          </button>
          {current && (
            <button type="button" onClick={makeSlots} className="btn-light">
              {t('c.makeslots')}
            </button>
          )}
          <button type="button" onClick={onCancel} className="btn-light">
            {t('c.close')}
          </button>
        </div>
      </form>
      {current && <TimeOffEditor doctorId={current.id} />}
    </div>
  )
}
