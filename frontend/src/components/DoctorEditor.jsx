import { useState } from 'react'
import api, { getErrorText } from '../api.js'
import { useLang } from '../i18n.jsx'
import { staffHeaders } from '../staffApi.js'
import PhotoPicker from './PhotoPicker.jsx'
import TimeOffEditor from './TimeOffEditor.jsx'

function hhmm(value, fallback) {
  return value ? value.slice(0, 5) : fallback
}

export default function DoctorEditor({ doctor, clinicId, specialties, onSaved, onCancel }) {
  const { t } = useLang()
  const isNew = !doctor
  const [form, setForm] = useState({
    full_name: doctor ? doctor.full_name : '',
    specialty: doctor ? String(doctor.specialty) : specialties[0] ? String(specialties[0].id) : '',
    room: doctor ? doctor.room : '',
    work_start: hhmm(doctor && doctor.work_start, '09:00'),
    work_end: hhmm(doctor && doctor.work_end, '18:00'),
    has_break: doctor ? Boolean(doctor.break_start) : true,
    break_start: hhmm(doctor && doctor.break_start, '13:00'),
    break_end: hhmm(doctor && doctor.break_end, '14:00'),
    work_days: doctor ? doctor.work_days : [0, 1, 2, 3, 4, 5],
  })
  const [current, setCurrent] = useState(doctor)
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')

  function toggleDay(day) {
    const days = form.work_days.includes(day) ? form.work_days.filter((d) => d !== day) : [...form.work_days, day]
    setForm({ ...form, work_days: days })
  }

  function save(event) {
    event.preventDefault()
    setError('')
    setInfo('')
    const body = {
      clinic: clinicId,
      specialty: Number(form.specialty),
      full_name: form.full_name.trim(),
      room: form.room.trim(),
      work_start: form.work_start,
      work_end: form.work_end,
      break_start: form.has_break ? form.break_start : null,
      break_end: form.has_break ? form.break_end : null,
      work_days: [...form.work_days].sort(),
    }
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
          <legend className="text-sm text-slate-600">{t('c.days')}</legend>
          <div className="mt-1 flex flex-wrap gap-2">
            {[0, 1, 2, 3, 4, 5, 6].map((day) => (
              <label key={day} className={`flex min-h-10 min-w-12 cursor-pointer items-center justify-center rounded-xl border px-3 text-sm ${form.work_days.includes(day) ? 'border-brand-600 bg-brand-600 text-white' : 'border-slate-200 bg-white'}`}>
                <input type="checkbox" className="sr-only" checked={form.work_days.includes(day)} onChange={() => toggleDay(day)} />
                {t('wd.' + day)}
              </label>
            ))}
          </div>
        </fieldset>
        <div>
          <div className="text-sm text-slate-600">{t('c.worktime')}</div>
          <div className="mt-1 flex items-center gap-2">
            <input type="time" aria-label={t('c.from')} className="input" value={form.work_start} onChange={(e) => setForm({ ...form, work_start: e.target.value })} />
            <span>–</span>
            <input type="time" aria-label={t('c.to')} className="input" value={form.work_end} onChange={(e) => setForm({ ...form, work_end: e.target.value })} />
          </div>
        </div>
        <div>
          <label className="flex items-center gap-2 text-sm text-slate-600">
            <input type="checkbox" className="accent-emerald-700" checked={form.has_break} onChange={(e) => setForm({ ...form, has_break: e.target.checked })} />
            {t('c.break')}
          </label>
          <div className="mt-1 flex items-center gap-2">
            <input type="time" aria-label={t('c.break') + ' ' + t('c.from')} disabled={!form.has_break} className="input disabled:opacity-40" value={form.break_start} onChange={(e) => setForm({ ...form, break_start: e.target.value })} />
            <span>–</span>
            <input type="time" aria-label={t('c.break') + ' ' + t('c.to')} disabled={!form.has_break} className="input disabled:opacity-40" value={form.break_end} onChange={(e) => setForm({ ...form, break_end: e.target.value })} />
          </div>
        </div>
        <p className="text-xs text-slate-500 sm:col-span-2">{t('c.slotsinfo')}</p>
        {error && <p className="text-sm text-red-600 sm:col-span-2">{error}</p>}
        {info && <p className="text-sm text-brand-700 sm:col-span-2">{info}</p>}
        <div className="flex flex-wrap gap-2 sm:col-span-2">
          <button disabled={form.full_name.trim().length < 2 || !form.specialty || form.work_days.length === 0} className="btn">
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
