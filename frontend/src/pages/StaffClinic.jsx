import { useCallback, useEffect, useState } from 'react'
import api, { getErrorText } from '../api.js'
import BackLink from '../components/BackLink.jsx'
import DoctorEditor from '../components/DoctorEditor.jsx'
import EmptyState from '../components/EmptyState.jsx'
import { useLang } from '../i18n.jsx'
import { getStaffRole, staffHeaders } from '../staffApi.js'

function summary(doctor, t) {
  const groups = []
  doctor.schedule.forEach((day) => {
    const key = `${day.start_time}-${day.end_time}`
    const last = groups[groups.length - 1]
    if (last && last.key === key && last.days[last.days.length - 1] === day.weekday - 1) last.days.push(day.weekday)
    else groups.push({ key, days: [day.weekday], text: `${day.start_time}–${day.end_time}` })
  })
  return groups
    .map((g) => `${g.days.length > 1 ? `${t('wd.' + g.days[0])}–${t('wd.' + g.days[g.days.length - 1])}` : t('wd.' + g.days[0])} ${g.text}`)
    .join(' · ')
}

function ClinicForm({ clinic, onSaved, onCancel }) {
  const { t } = useLang()
  const [form, setForm] = useState({
    name: clinic ? clinic.name : '',
    address: clinic ? clinic.address : '',
    phone: clinic ? clinic.phone : '',
    hours: clinic ? clinic.hours : '',
    map_url: clinic ? clinic.map_url : '',
  })
  const [tr, setTr] = useState({
    kk: { name: '', address: '', hours: '', ...((clinic && clinic.translations && clinic.translations.kk) || {}) },
    en: { name: '', address: '', hours: '', ...((clinic && clinic.translations && clinic.translations.en) || {}) },
  })
  const [error, setError] = useState('')

  function save(event) {
    event.preventDefault()
    setError('')
    const body = { ...form, translations: tr }
    const request = clinic
      ? api.patch(`/staff/manage/clinics/${clinic.id}/`, body, staffHeaders())
      : api.post('/staff/manage/clinics/', body, staffHeaders())
    request.then((response) => onSaved(response.data)).catch((err) => setError(getErrorText(err)))
  }

  const fields = [
    ['name', t('c.name')],
    ['address', t('c.address')],
    ['phone', t('c.phone')],
    ['hours', t('c.hours')],
    ['map_url', t('c.map')],
  ]
  return (
    <form onSubmit={save} className="mt-3 grid gap-3 sm:grid-cols-2">
      {fields.map(([key, label]) => (
        <label key={key} className={`text-sm text-slate-600 ${key === 'name' || key === 'hours' || key === 'map_url' ? 'sm:col-span-2' : ''}`}>
          {label}
          <input className="input mt-1" value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
        </label>
      ))}
      {[['kk', 'Қазақша'], ['en', 'English']].map(([code, title]) => (
        <fieldset key={code} className="rounded-xl border border-slate-200 p-3 sm:col-span-2">
          <legend className="px-1 text-sm font-medium text-slate-700">{title}</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {[['name', t('c.name')], ['address', t('c.address')], ['hours', t('c.hours')]].map(([key, label]) => (
              <label key={key} className={`text-sm text-slate-600 ${key === 'name' || key === 'hours' ? 'sm:col-span-2' : ''}`}>
                {label}
                <input className="input mt-1" value={tr[code][key]} onChange={(e) => setTr({ ...tr, [code]: { ...tr[code], [key]: e.target.value } })} />
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      {error && <p className="text-sm text-red-600 sm:col-span-2">{error}</p>}
      <div className="flex gap-2 sm:col-span-2">
        <button disabled={form.name.trim().length < 2} className="btn">
          {t('c.save')}
        </button>
        <button type="button" onClick={onCancel} className="btn-light">
          {t('c.close')}
        </button>
      </div>
    </form>
  )
}

function SpecialtyForm({ clinicId, templates, onSaved, onCancel }) {
  const { t } = useLang()
  const [mode, setMode] = useState(templates.length ? 'list' : 'custom')
  const [code, setCode] = useState(templates[0] ? templates[0].code : '')
  const [custom, setCustom] = useState({ name: '', visit_minutes: 20, price: 8000 })
  const [error, setError] = useState('')

  function save(event) {
    event.preventDefault()
    setError('')
    const template = templates.find((item) => item.code === code)
    const body =
      mode === 'list'
        ? { clinic: clinicId, code: template.code, name: template.name, visit_minutes: template.visit_minutes, price: template.price }
        : { clinic: clinicId, name: custom.name.trim(), visit_minutes: Number(custom.visit_minutes), price: Number(custom.price) }
    api
      .post('/staff/manage/specialties/', body, staffHeaders())
      .then((response) => onSaved(response.data))
      .catch((err) => setError(getErrorText(err)))
  }

  return (
    <form onSubmit={save} className="mt-3 grid gap-3 sm:grid-cols-3">
      <div className="flex gap-2 sm:col-span-3">
        {(templates.length ? ['list', 'custom'] : ['custom']).map((key) => (
          <button key={key} type="button" onClick={() => setMode(key)} className={`rounded-full px-3 py-1 text-sm ${mode === key ? 'bg-brand-600 text-white' : 'bg-slate-100'}`}>
            {key === 'list' ? t('c.fromlist') : t('c.custom')}
          </button>
        ))}
      </div>
      {mode === 'list' ? (
        <label className="text-sm text-slate-600 sm:col-span-3">
          {t('c.specialty')}
          <select className="input mt-1" value={code} onChange={(e) => setCode(e.target.value)}>
            {templates.map((item) => (
              <option key={item.code} value={item.code}>
                {t('sp.' + item.name, item.name)} · {item.visit_minutes} {t('t.min')} · {item.price.toLocaleString('ru-RU')} ₸
              </option>
            ))}
          </select>
        </label>
      ) : (
        <>
          <label className="text-sm text-slate-600 sm:col-span-3">
            {t('c.specialty')}
            <input className="input mt-1" value={custom.name} onChange={(e) => setCustom({ ...custom, name: e.target.value })} />
          </label>
          <label className="text-sm text-slate-600">
            {t('c.minutes')}
            <input type="number" min="5" max="120" className="input mt-1" value={custom.visit_minutes} onChange={(e) => setCustom({ ...custom, visit_minutes: e.target.value })} />
          </label>
          <label className="text-sm text-slate-600">
            {t('c.price')}
            <input type="number" min="0" step="500" className="input mt-1" value={custom.price} onChange={(e) => setCustom({ ...custom, price: e.target.value })} />
          </label>
        </>
      )}
      {error && <p className="text-sm text-red-600 sm:col-span-3">{error}</p>}
      <div className="flex flex-wrap gap-2 sm:col-span-3">
        <button disabled={mode === 'custom' && custom.name.trim().length < 2} className="btn">
          {t('c.addspec')}
        </button>
        <button type="button" onClick={onCancel} className="btn-light">
          {t('c.close')}
        </button>
      </div>
    </form>
  )
}

function SpecialtyRow({ item, onChanged }) {
  const { t } = useLang()
  const [minutes, setMinutes] = useState(item.visit_minutes)
  const [price, setPrice] = useState(item.price)
  const [message, setMessage] = useState('')

  function save() {
    api
      .patch(`/staff/manage/specialties/${item.id}/`, { visit_minutes: Number(minutes), price: Number(price) }, staffHeaders())
      .then((response) => {
        onChanged(response.data)
        setMessage(t('c.saved'))
      })
      .catch((err) => setMessage(getErrorText(err)))
  }

  function toggle() {
    api.patch(`/staff/manage/specialties/${item.id}/`, { is_active: !item.is_active }, staffHeaders()).then((response) => onChanged(response.data))
  }

  return (
    <div className="flex flex-wrap items-end gap-2 border-b border-slate-100 py-2 last:border-0">
      <div className="min-w-40 flex-1">
        <div className={`font-medium ${item.is_active ? '' : 'text-slate-400 line-through'}`}>{t('sp.' + item.name, item.name)}</div>
        {!item.is_active && <div className="text-xs text-slate-500">{t('c.hidden')}</div>}
      </div>
      <label className="text-xs text-slate-500">
        {t('c.minutes')}
        <input type="number" min="5" max="120" className="input mt-1 w-24 py-1" value={minutes} onChange={(e) => setMinutes(e.target.value)} />
      </label>
      <label className="text-xs text-slate-500">
        {t('c.price')}
        <input type="number" min="0" step="500" className="input mt-1 w-32 py-1" value={price} onChange={(e) => setPrice(e.target.value)} />
      </label>
      <button type="button" onClick={save} className="btn px-3 py-1.5 text-sm">
        {t('c.save')}
      </button>
      <button type="button" onClick={toggle} className="btn-light px-3 py-1.5 text-sm">
        {item.is_active ? t('c.hide') : t('c.show')}
      </button>
      {message && <span className="text-xs text-slate-500">{message}</span>}
    </div>
  )
}

export default function StaffClinic() {
  const { t } = useLang()
  const [clinics, setClinics] = useState(null)
  const [clinicId, setClinicId] = useState('')
  const [specialties, setSpecialties] = useState([])
  const [doctors, setDoctors] = useState([])
  const [templates, setTemplates] = useState([])
  const [editClinic, setEditClinic] = useState(false)
  const [newClinic, setNewClinic] = useState(false)
  const [newSpec, setNewSpec] = useState(false)
  const [tab, setTab] = useState('clinic')
  const [openDoctor, setOpenDoctor] = useState(null)
  const [error, setError] = useState('')
  const [denied, setDenied] = useState(false)
  const isAdmin = getStaffRole() === 'admin'
  const base = import.meta.env.VITE_API_URL ? new URL(import.meta.env.VITE_API_URL).origin : 'http://localhost:8000'

  const loadClinics = useCallback(
    (selectId) => {
      api
        .get('/staff/manage/clinics/', staffHeaders())
        .then((response) => {
          setClinics(response.data)
          setClinicId((current) => (selectId ? String(selectId) : current || (response.data[0] ? String(response.data[0].id) : '')))
        })
        .catch((err) => {
          if (err.response && [401, 403].includes(err.response.status)) setDenied(true)
          else setError(getErrorText(err))
        })
    },
    [],
  )

  useEffect(() => {
    if (!isAdmin) return
    loadClinics()
    api.get('/staff/manage/specialty-templates/', staffHeaders()).then((response) => setTemplates(response.data)).catch(() => setTemplates([]))
  }, [loadClinics, isAdmin])

  useEffect(() => {
    if (!clinicId) return
    api.get(`/staff/manage/specialties/?clinic=${clinicId}`, staffHeaders()).then((response) => setSpecialties(response.data))
    api.get(`/staff/manage/doctors/?clinic=${clinicId}`, staffHeaders()).then((response) => setDoctors(response.data))
  }, [clinicId])

  if (!isAdmin || denied) {
    return <EmptyState title={t('nav.clinic')} text={t('c.notadmin')} to="/staff" action={t('nav.queue')} />
  }
  if (!clinics) return <p className="text-slate-500">{error || t('loading')}</p>

  const clinic = clinics.find((item) => String(item.id) === clinicId)

  function toggleClinic() {
    api.patch(`/staff/manage/clinics/${clinic.id}/`, { is_active: !clinic.is_active }, staffHeaders()).then(() => loadClinics())
  }

  function deleteClinic() {
    if (!window.confirm(t('c.confirmdel'))) return
    api
      .delete(`/staff/manage/clinics/${clinic.id}/`, staffHeaders())
      .then(() => {
        setClinicId('')
        loadClinics()
      })
      .catch((err) => setError(getErrorText(err)))
  }

  function toggleDoctor(doctor) {
    api
      .patch(`/staff/manage/doctors/${doctor.id}/`, { is_active: !doctor.is_active }, staffHeaders())
      .then((response) => setDoctors(doctors.map((item) => (item.id === doctor.id ? response.data : item))))
      .catch((err) => setError(getErrorText(err)))
  }

  function deleteDoctor(doctor) {
    if (!window.confirm(t('c.confirmdel'))) return
    api
      .delete(`/staff/manage/doctors/${doctor.id}/`, staffHeaders())
      .then(() => setDoctors(doctors.filter((item) => item.id !== doctor.id)))
      .catch((err) => setError(getErrorText(err)))
  }

  function doctorSaved(saved, isNew) {
    setDoctors(isNew ? [...doctors, saved] : doctors.map((item) => (item.id === saved.id ? saved : item)))
    if (isNew) setOpenDoctor(saved.id)
  }

  const activeSpecialties = specialties.filter((item) => item.is_active)

  return (
    <div className="space-y-5">
      <BackLink to="/staff" />
      <h1 className="text-2xl font-semibold">{t('c.title')}</h1>
      {error && <p className="text-red-600">{error}</p>}

      <div role="tablist" className="flex gap-2 overflow-x-auto sm:hidden">
        {[
          ['clinic', 'c.tabclinic'],
          ['specialties', 'c.specialties'],
          ['doctors', 'c.doctors'],
        ].map(([key, label]) => (
          <button
            key={key}
            role="tab"
            aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={`min-h-11 shrink-0 rounded-full px-4 text-sm font-medium ${tab === key ? 'bg-brand-600 text-white' : 'bg-white text-slate-700 border border-slate-200'}`}
          >
            {t(label)}
          </button>
        ))}
      </div>

      <section className={`card ${tab === 'clinic' ? '' : 'max-sm:hidden'}`}>
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="clinic-select">
            {t('c.clinics')}
          </label>
          <select id="clinic-select" className="input w-auto" value={clinicId} onChange={(e) => setClinicId(e.target.value)}>
            {clinics.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
                {item.is_active ? '' : ` (${t('c.hidden')})`}
              </option>
            ))}
          </select>
          <button type="button" onClick={() => { setNewClinic(!newClinic); setEditClinic(false) }} className="btn-light">
            {t('c.addclinic')}
          </button>
          {clinic && (
            <>
              <button type="button" onClick={() => { setEditClinic(!editClinic); setNewClinic(false) }} className="btn-light">
                {t('c.edit')}
              </button>
              <button type="button" onClick={toggleClinic} className="btn-light">
                {clinic.is_active ? t('c.hide') : t('c.show')}
              </button>
              <button type="button" onClick={deleteClinic} className="px-2 py-1.5 text-sm text-slate-500 underline">
                {t('c.delete')}
              </button>
            </>
          )}
        </div>
        {clinic && !editClinic && !newClinic && (
          <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
            <div><dt className="text-slate-500">{t('c.address')}</dt><dd>{clinic.address || '—'}</dd></div>
            <div><dt className="text-slate-500">{t('c.phone')}</dt><dd>{clinic.phone || '—'}</dd></div>
            <div><dt className="text-slate-500">{t('c.hours')}</dt><dd>{clinic.hours || '—'}</dd></div>
            <div><dt className="text-slate-500">{t('c.map')}</dt><dd className="truncate">{clinic.map_url || '—'}</dd></div>
          </dl>
        )}
        {newClinic && (
          <ClinicForm
            onSaved={(saved) => {
              setNewClinic(false)
              loadClinics(saved.id)
            }}
            onCancel={() => setNewClinic(false)}
          />
        )}
        {editClinic && clinic && (
          <ClinicForm
            clinic={clinic}
            onSaved={() => {
              setEditClinic(false)
              loadClinics()
            }}
            onCancel={() => setEditClinic(false)}
          />
        )}
      </section>

      {!clinic && <p className="card text-slate-600">{t('c.noclinic')}</p>}

      {clinic && (
        <>
          <section className={`card ${tab === 'specialties' ? '' : 'max-sm:hidden'}`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-lg font-semibold">{t('c.specialties')}</h2>
              <button type="button" onClick={() => setNewSpec(!newSpec)} className="btn-light max-w-full px-3 text-sm sm:px-5 sm:text-base">
                {t('c.addspec')}
              </button>
            </div>
            {newSpec && (
              <SpecialtyForm
                clinicId={clinic.id}
                templates={templates.filter((tpl) => !specialties.some((s) => s.code === tpl.code))}
                onSaved={(saved) => {
                  setSpecialties([...specialties, saved])
                  setNewSpec(false)
                }}
                onCancel={() => setNewSpec(false)}
              />
            )}
            <div className="mt-2">
              {specialties.length === 0 && <p className="text-sm text-slate-500">{t('c.empty')}</p>}
              {specialties.map((item) => (
                <SpecialtyRow key={item.id} item={item} onChanged={(saved) => setSpecialties(specialties.map((s) => (s.id === saved.id ? saved : s)))} />
              ))}
            </div>
          </section>

          <section className={`card ${tab === 'doctors' ? '' : 'max-sm:hidden'}`}>
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-lg font-semibold">{t('c.doctors')}</h2>
              <button type="button" disabled={activeSpecialties.length === 0} onClick={() => setOpenDoctor(openDoctor === 'new' ? null : 'new')} className="btn">
                {t('c.adddoctor')}
              </button>
            </div>
            {activeSpecialties.length === 0 && <p className="mt-2 text-sm text-slate-500">{t('c.nospec')}</p>}
            {openDoctor === 'new' && (
              <DoctorEditor clinicId={clinic.id} specialties={activeSpecialties} onSaved={doctorSaved} onCancel={() => setOpenDoctor(null)} />
            )}
            <div className="mt-3 space-y-3">
              {doctors.length === 0 && <p className="text-sm text-slate-500">{t('c.empty')}</p>}
              {doctors.map((doctor) => (
                <div key={doctor.id} className={`rounded-xl border p-3 ${doctor.is_active ? 'border-slate-200' : 'border-slate-200 bg-slate-50 opacity-80'}`}>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                      {doctor.photo_url ? (
                        <img src={`${base}${doctor.photo_url}`} alt="" className="h-12 w-12 rounded-full object-cover" />
                      ) : (
                        <span className="flex h-12 w-12 items-center justify-center rounded-full bg-brand-100 font-semibold text-brand-700">{doctor.full_name.slice(0, 1)}</span>
                      )}
                      <div>
                        <div className="font-medium">{doctor.full_name}</div>
                        <div className="text-sm text-slate-500">
                          {t('sp.' + doctor.specialty_name, doctor.specialty_name)} · {t('t.room')} {doctor.room || '—'}
                          <br />
                          {summary(doctor, t)}
                        </div>
                        <div className={`text-xs ${doctor.is_active ? 'text-brand-700' : 'text-slate-500'}`}>{doctor.is_active ? t('c.on') : t('c.off')}</div>
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button type="button" onClick={() => setOpenDoctor(openDoctor === doctor.id ? null : doctor.id)} className="btn-light px-3 py-1.5 text-sm">
                        {openDoctor === doctor.id ? t('c.close') : t('c.edit')}
                      </button>
                      <button type="button" onClick={() => toggleDoctor(doctor)} className="btn-light px-3 py-1.5 text-sm">
                        {doctor.is_active ? t('c.hide') : t('c.show')}
                      </button>
                      <button type="button" onClick={() => deleteDoctor(doctor)} className="px-2 py-1.5 text-sm text-slate-500 underline">
                        {t('c.delete')}
                      </button>
                    </div>
                  </div>
                  {openDoctor === doctor.id && (
                    <DoctorEditor
                      key={doctor.id}
                      doctor={doctor}
                      clinicId={clinic.id}
                      specialties={activeSpecialties.length ? activeSpecialties : specialties}
                      onSaved={doctorSaved}
                      onCancel={() => setOpenDoctor(null)}
                    />
                  )}
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  )
}
