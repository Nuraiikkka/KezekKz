import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import api, { getErrorText, mediaUrl } from '../api.js'
import { UrgencyBadge } from '../components/Badge.jsx'
import EmptyState from '../components/EmptyState.jsx'
import { FamilyForm } from '../components/FamilyCard.jsx'
import { almatyDay, almatyHour } from '../tz.js'
import NeedsForm from '../components/NeedsForm.jsx'
import Steps from '../components/Steps.jsx'
import { useLang } from '../i18n.jsx'
import { addToken, getProfile, saveProfile } from '../visits.js'

function savedIntake(slug) {
  try {
    return JSON.parse(sessionStorage.getItem('kezek-intake-' + slug))
  } catch {
    return null
  }
}

function patientToken() {
  try {
    return localStorage.getItem('patientToken') || ''
  } catch {
    return ''
  }
}

function validPhone(value) {
  const digits = value.replace(/[\s()-]/g, '')
  return /^(\+7|8)\d{10}$/.test(digits)
}

function dayKey(date) {
  return almatyDay(date)
}

export default function Booking() {
  const { slug } = useParams()
  const navigate = useNavigate()
  const { t, locale, reasonText } = useLang()
  const location = useLocation()
  const intake = location.state || savedIntake(slug)
  const profile = getProfile()

  const [specialties, setSpecialties] = useState([])
  const [specialtyCode, setSpecialtyCode] = useState(intake ? intake.specialty.code : '')
  const [slots, setSlots] = useState([])
  const [slotsReady, setSlotsReady] = useState(false)
  const [slotId, setSlotId] = useState(null)
  const [day, setDay] = useState('')
  const [showAll, setShowAll] = useState(intake ? intake.earliest_slot : true)
  const [name, setName] = useState(profile.name)
  const [phone, setPhone] = useState(profile.phone)
  const [error, setError] = useState('')
  const [intakeUsed, setIntakeUsed] = useState(false)
  const [conflict, setConflict] = useState(null)
  const [relation, setRelation] = useState('child')
  const [verifyHint, setVerifyHint] = useState(false)
  const [ack103, setAck103] = useState(false)
  const [now] = useState(() => new Date())
  const [fast, setFast] = useState(null)
  const [family, setFamily] = useState([])
  const [loggedIn, setLoggedIn] = useState(false)
  const [memberId, setMemberId] = useState('')
  const [needs, setNeeds] = useState({})

  useEffect(() => {
    api.get(`/clinics/${slug}/specialties/`).then((response) => setSpecialties(response.data))
  }, [slug])

  useEffect(() => {
    const token = patientToken()
    if (!token) return
    api
      .get('/patient/me/', { headers: { 'X-Patient-Token': token } })
      .then((response) => {
        setLoggedIn(true)
        setFamily(response.data.family || [])
        const { full_name: fullName, phone: ownPhone } = response.data.profile
        setName((current) => current || fullName)
        setPhone((current) => ownPhone || current)
      })
      .catch(() => setLoggedIn(false))
  }, [])

  const loadSlots = useCallback(
    (first) => {
      if (!specialtyCode) return
      api.get(`/clinics/${slug}/slots/?specialty=${specialtyCode}`).then((response) => {
        setSlotsReady(true)
        setSlots(response.data)
        setSlotId((current) => (current && response.data.some((slot) => slot.id === current) ? current : null))
        if (first && intake && intake.earliest_slot && response.data.length > 0) {
          setSlotId(response.data[0].id)
          setDay(dayKey(response.data[0].start))
        }
      })
      api.get(`/clinics/${slug}/recommend/?specialty=${specialtyCode}`).then((response) => setFast(response.data[0] || null))
    },
    [slug, specialtyCode, intake],
  )

  useEffect(() => {
    setSlotsReady(false)
    loadSlots(true)
    const timer = setInterval(() => loadSlots(false), 30000)
    return () => clearInterval(timer)
  }, [loadSlots])

  if (!intake) {
    return <EmptyState title={t('nf.lost')} text={t('nf.losttext')} to={`/clinics/${slug}/questions`} action={t('nf.again')} />
  }

  const filtered = slots.filter((slot) => {
    const hour = almatyHour(slot.start)
    if (showAll || intake.preferred_time === 'no_preference') return true
    if (intake.preferred_time === 'morning') return hour < 13
    return hour >= 13
  })

  const days = []
  filtered.forEach((slot) => {
    if (!days.includes(dayKey(slot.start))) days.push(dayKey(slot.start))
  })
  const currentDay = days.includes(day) ? day : days[0]

  const visibleSlots = filtered.filter((slot) => dayKey(slot.start) === currentDay)
  const hasEarlier = !showAll && slots.length > 0 && filtered.length > 0 && new Date(slots[0].start) < new Date(filtered[0].start)
  const nameOk = name.trim().length >= 2
  const phoneOk = validPhone(phone)

  function dayName(key) {
    const date = new Date(key + 'T12:00:00+05:00')
    const todayKey = almatyDay(now)
    const tomorrowKey = almatyDay(new Date(now.getTime() + 86400000))
    if (key === todayKey) return t('b.today')
    if (key === tomorrowKey) return t('b.tomorrow')
    return date.toLocaleDateString(locale, {
      weekday: 'short',
      day: 'numeric',
      month: 'short',
    })
  }

  function changeSpecialty(code) {
    setSlotId(null)
    setSpecialtyCode(code)
  }

  function book(event, samePerson = null) {
    if (event) event.preventDefault()
    setError('')
    setConflict(null)
    setVerifyHint(false)
    if (!nameOk) return setError(t('b.badname'))
    if (!phoneOk) return setError(t('b.badphone'))
    const data = {
      intake_id: intake.id,
      slot_id: slotId,
      specialty_code: specialtyCode,
      patient: { full_name: name.trim(), phone: phone.replace(/[\s()-]/g, '') },
      needs,
    }
    if (memberId && memberId !== 'new') data.family_member_id = Number(memberId)
    if (samePerson !== null) data.same_person = samePerson
    if (samePerson === false) data.relation = relation
    api
      .post('/appointments/', data, { headers: { 'X-Patient-Token': patientToken() } })
      .then((response) => {
        addToken(response.data.token)
        saveProfile({ name: name.trim(), phone })
        navigate(`/track/${response.data.token}`)
      })
      .catch((err) => {
        const body = (err.response && err.response.data) || {}
        const code = Array.isArray(body.code) ? body.code[0] : body.code
        setIntakeUsed(code === 'intake_used')
        if (code === 'phone_taken') {
          setConflict({ masked: Array.isArray(body.masked_name) ? body.masked_name[0] : body.masked_name })
          return
        }
        if (code === 'phone_verify') {
          setConflict(null)
          setError(getErrorText(err))
          setVerifyHint(true)
          return
        }
        if (code === 'slot_taken') {
          setSlotId(null)
          loadSlots(false)
        }
        setError(getErrorText(err))
      })
  }

  function again() {
    try {
      sessionStorage.removeItem('kezek-intake-' + slug)
      sessionStorage.removeItem('kezek-answers-' + slug)
    } catch {
      setIntakeUsed(false)
    }
    navigate(`/clinics/${slug}/questions`)
  }

  return (
    <div>
      <button type="button" onClick={() => navigate(`/clinics/${slug}/questions`)} className="mb-3 text-sm text-slate-500 underline">
        ← {t('b.back')}
      </button>
      <Steps current={1} />

      {intake.call_103 && (
        <div className="mb-4 rounded-2xl bg-red-600 p-4 text-white">
          <p className="font-medium">{t('b.emergency')}</p>
          <a href="tel:103" className="mt-3 flex min-h-14 items-center justify-center rounded-xl bg-white px-6 py-3 text-2xl font-bold text-red-700">
            {t('q.call103')}
          </a>
        </div>
      )}

      <div className="card">
        <div className="text-sm text-slate-500">{t('b.suggested')}</div>
        <div className="text-xl font-semibold">{t('sp.' + intake.specialty.name, intake.specialty.name)}</div>
        <div className="mt-2 flex items-center gap-2 text-sm">
          {t('b.urgency')}: <UrgencyBadge urgency={intake.urgency} />
        </div>
        <ul className="mt-2 list-disc pl-5 text-sm text-slate-600">
          {intake.reasons.map((reason) => (
            <li key={reason}>{reasonText(reason)}</li>
          ))}
        </ul>
        <p className="mt-3 text-sm text-slate-600">
          {intake.specialty.price ? `${t('p.from')} ${intake.specialty.price.toLocaleString('ru-RU')} ₸. ` : ''}
          {t('p.doctorprice')}
        </p>
        <p className="mt-2 text-xs text-slate-500">{t('b.only')}</p>
      </div>

      <form onSubmit={book}>
      <div className="card mt-4">
        <h2 className="mb-1 text-lg font-semibold">{t('b.sec_time')}</h2>
        <p className="mb-3 text-xs text-slate-500">{t('tz.note')}</p>
        <label htmlFor="specialist" className="block text-sm font-medium">{t('b.specialist')}</label>
        <select id="specialist" className="input mt-1" value={specialtyCode} onChange={(event) => changeSpecialty(event.target.value)}>
          {specialties.map((specialty) => (
            <option key={specialty.code} value={specialty.code}>
              {t('sp.' + specialty.name, specialty.name)}
            </option>
          ))}
        </select>

        {fast && (
          <div className="mt-4 rounded-xl border border-brand-200 bg-brand-50 p-3">
            <div className="text-xs font-medium uppercase tracking-wide text-brand-700">{t('fast.title')}</div>
            <div className="mt-1 flex items-center justify-between gap-3">
              <div className="flex items-center gap-3 text-sm">
                {fast.photo_url && <img src={mediaUrl(fast.photo_url)} alt="" className="h-12 w-12 shrink-0 rounded-full object-cover" />}
                <div>
                <div className="font-medium">
                  {fast.doctor} · {t('t.room')} {fast.room}
                </div>
                <div className="text-slate-600">
                  {t('fast.ready')}:{' '}
                  {fast.ready_in_minutes >= 720
                    ? new Date(fast.slot_start).toLocaleString(locale, { weekday: 'long', hour: '2-digit', minute: '2-digit', hour12: false })
                    : `${new Date(fast.slot_start).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })} (${t('fast.in')} ${fast.ready_in_minutes} ${t('t.min')})`}
                </div>
                {fast.real_data && <div className="text-xs text-slate-500">{t('fast.real')}</div>}
                </div>
              </div>
              <button
                type="button"
                className="btn shrink-0 px-3 py-1.5 text-sm"
                onClick={() => {
                  setShowAll(true)
                  setSlotId(fast.slot_id)
                  setDay(dayKey(fast.slot_start))
                }}
              >
                {t('fast.pick')}
              </button>
            </div>
          </div>
        )}

        <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-medium">{t('b.choose')}</span>
          <label className="text-sm text-slate-600">
            <input
              type="checkbox"
              className="mr-1 accent-emerald-700"
              checked={showAll}
              onChange={(event) => setShowAll(event.target.checked)}
            />
            {t('b.all')}
          </label>
        </div>
        {intake.earliest_slot && <p className="text-xs text-amber-700">{t('b.earliest')}</p>}
        {hasEarlier && (
          <p className="mt-2 text-xs text-amber-700">
            {t('b.earlier')}{' '}
            <button type="button" onClick={() => setShowAll(true)} className="underline">
              {t('b.all')}
            </button>
          </p>
        )}

        <div className="mt-3 flex gap-2 overflow-x-auto pb-1">
          {days.map((key) => (
            <button
              type="button"
              key={key}
              onClick={() => setDay(key)}
              className={`shrink-0 rounded-full px-4 py-1.5 text-sm ${
                key === currentDay ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-600'
              }`}
            >
              {dayName(key)}
            </button>
          ))}
        </div>

        <div className="mt-3 grid max-h-64 grid-cols-3 gap-2 overflow-y-auto sm:grid-cols-4">
          {visibleSlots.map((slot) => (
            <button
              type="button"
              key={slot.id}
              onClick={() => setSlotId(slot.id)}
              className={`rounded-xl border p-2 text-sm transition ${
                slotId === slot.id ? 'border-brand-600 bg-brand-600 text-white' : 'border-slate-200 hover:bg-slate-50'
              }`}
            >
              <div className="font-medium">
                {new Date(slot.start).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })}
              </div>
              <div className="truncate text-xs opacity-70">{slot.doctor}</div>
            </button>
          ))}
        </div>
        {visibleSlots.length === 0 && <p className="mt-2 text-sm text-slate-500">{slotsReady ? t('b.none') : t('loading')}</p>}
      </div>

      <div className="card mt-4">
        <h2 className="mb-3 text-lg font-semibold">{t('fam.for')}</h2>
        {loggedIn ? (
          <select
            aria-label={t('fam.for')}
            className="input"
            value={memberId}
            onChange={(event) => setMemberId(event.target.value)}
          >
            <option value="">{t('fam.me')}</option>
            {family.map((member) => (
              <option key={member.id} value={member.id}>
                {member.full_name} · {t('rel.' + member.relation)}, {member.age} {t('fam.years')}
              </option>
            ))}
            <option value="new">+ {t('fam.addnew')}</option>
          </select>
        ) : (
          <p className="text-sm text-slate-600">
            {t('fam.login')}{' '}
            <Link to="/my" className="text-brand-700 underline">
              {t('nav.visits')}
            </Link>
          </p>
        )}
        {loggedIn && memberId === 'new' && (
          <div className="mt-3 rounded-xl bg-slate-50 p-3">
            <FamilyForm
              token={patientToken()}
              onAdded={(member) => {
                setFamily((list) => [...list, member])
                setMemberId(String(member.id))
              }}
            />
          </div>
        )}
      </div>

      <details className="card mt-4">
        <summary className="cursor-pointer text-lg font-semibold">{t('need.title')}</summary>
        <NeedsForm value={needs} onChange={setNeeds} bare />
      </details>

      <div className="card mt-4">
        <h2 className="mb-3 text-lg font-semibold">{t('b.sec_contact')}</h2>
        <label htmlFor="patient-name" className="block text-sm font-medium">{t('b.name')}</label>
        <input
          id="patient-name"
          className="input mt-1"
          autoComplete="name"
          value={name}
          onChange={(event) => setName(event.target.value)}
        />

        <label htmlFor="patient-phone" className="mt-3 block text-sm font-medium">{t('b.phone')}</label>
        <input
          id="patient-phone"
          className="input mt-1"
          type="tel"
          autoComplete="tel"
          placeholder="+7 701 123 45 67"
          value={phone}
          onChange={(event) => setPhone(event.target.value)}
        />

        {intake.call_103 && (
          <label className="mt-4 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-900">
            <input type="checkbox" className="mt-1 accent-red-700" checked={ack103} onChange={(event) => setAck103(event.target.checked)} />
            <span>{t('b.ack103')}</span>
          </label>
        )}
        {conflict && (
          <div role="alertdialog" className="mt-4 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
            <p className="font-medium">
              {t('b.phonetaken')} «{conflict.masked}». {t('b.samequestion')}
            </p>
            <label className="mt-3 block text-xs text-amber-900">
              {t('b.relationq')}
              <select className="input mt-1 w-full max-w-xs py-1.5 text-sm" value={relation} onChange={(event) => setRelation(event.target.value)}>
                {['child', 'parent', 'spouse', 'other'].map((code) => (
                  <option key={code} value={code}>
                    {t('rel.' + code)}
                  </option>
                ))}
              </select>
            </label>
            <div className="mt-3 flex flex-wrap gap-2">
              <button type="button" onClick={() => book(null, true)} className="btn px-3 py-1.5 text-sm">
                {t('b.yessame')}
              </button>
              <button type="button" onClick={() => book(null, false)} className="btn-light px-3 py-1.5 text-sm">
                {t('b.another')}
              </button>
              <button type="button" onClick={() => setConflict(null)} className="btn-light px-3 py-1.5 text-sm">
                {t('b.nosame')}
              </button>
            </div>
          </div>
        )}
        {error && <p role="alert" className="mt-3 text-red-600">{error}</p>}
        {verifyHint && (
          <div className="mt-2 flex flex-wrap items-end gap-2">
            <label className="text-xs text-slate-600">
              {t('b.relationq')}
              <select className="input mt-1 block py-1.5 text-sm" value={relation} onChange={(event) => setRelation(event.target.value)}>
                {['child', 'parent', 'spouse', 'other'].map((code) => (
                  <option key={code} value={code}>
                    {t('rel.' + code)}
                  </option>
                ))}
              </select>
            </label>
            <button type="button" onClick={() => book(null, false)} className="btn px-3 py-1.5 text-sm">
              {t('b.another')}
            </button>
            <Link to="/my" className="btn-light px-3 py-1.5 text-sm">
              {t('b.login')}
            </Link>
          </div>
        )}
        {intakeUsed && (
          <button type="button" onClick={again} className="btn mt-3 w-full">
            {t('b.again')}
          </button>
        )}

        <button disabled={!slotId || !nameOk || !phoneOk || memberId === 'new' || (intake.call_103 && !ack103)} className="btn sticky bottom-3 z-10 mt-5 w-full shadow-lg">
          {t('b.book')}
        </button>
      </div>
      </form>
    </div>
  )
}
