import { Fragment, useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { QRCodeSVG } from 'qrcode.react'
import { beep } from '../alert.js'
import api, { getErrorText } from '../api.js'
import { StatusBadge } from '../components/Badge.jsx'
import ConfirmCash from '../components/ConfirmCash.jsx'
import { useLang } from '../i18n.jsx'
import Reschedule from '../components/Reschedule.jsx'
import NameFields from '../components/NameFields.jsx'
import { fullNameOk } from '../names.js'
import { relationText } from '../relation.js'
import { addDays, clearStaffSession, loadFilters, saveFilters, saveStaffSession, staffHeaders } from '../staffApi.js'

const URGENCY = ['routine', 'priority', 'urgent']

const NEXT_STEP = { booked: 'checked_in', checked_in: 'in_progress', in_progress: 'completed' }

const MAX_PRICE = 500000

function authHeader() {
  return staffHeaders()
}

function BillForm({ item, onSet }) {
  const { t } = useLang()
  const [price, setPrice] = useState(String(item.price))
  const [sure, setSure] = useState(false)
  const valid = price !== '' && Number(price) >= 0 && Number(price) <= MAX_PRICE
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-slate-600">{t('s.billprice')}:</span>
      <input
        type="number"
        min="0"
        max={MAX_PRICE}
        step="500"
        value={price}
        onChange={(event) => setPrice(event.target.value)}
        className="input w-32 py-1"
      />
      {!sure ? (
        <button disabled={!valid} onClick={() => setSure(true)} className="btn px-3 py-1 text-sm">
          {t('s.billnow')}
        </button>
      ) : (
        <>
          <span className="font-medium">
            {t('s.confirmbill')} {Number(price).toLocaleString('ru-RU')} ₸?
          </span>
          <button onClick={() => onSet(item.id, Number(price))} className="btn px-3 py-1 text-sm">
            {t('s.yes')}
          </button>
          <button onClick={() => setSure(false)} className="btn-light px-3 py-1 text-sm">
            {t('s.no')}
          </button>
        </>
      )}
      {!valid && <span role="alert" className="basis-full text-sm text-red-600">{t('s.maxprice')}</span>}
    </div>
  )
}


function prettyDetail(detail, t) {
  return String(detail || '').replace(/\b(booked|checked_in|in_progress|completed|no_show|cancelled)\b/g, (word) => t('status.' + word, word))
}

function VoidButton({ id, onVoid }) {
  const { t } = useLang()
  const [sure, setSure] = useState(false)
  if (!sure) {
    return (
      <button onClick={() => setSure(true)} className="btn-light border-red-200 px-3 py-1 text-sm text-red-600">
        {t('s.voidbill')}
      </button>
    )
  }
  return (
    <span className="flex flex-wrap items-center gap-2 text-sm">
      <span className="font-medium">{t('s.confirmvoid')}</span>
      <button onClick={() => onVoid(id)} className="btn px-3 py-1 text-sm">
        {t('s.yes')}
      </button>
      <button onClick={() => setSure(false)} className="btn-light px-3 py-1 text-sm">
        {t('s.no')}
      </button>
    </span>
  )
}

function HistoryButton({ id, status }) {
  const { t, locale } = useLang()
  const [rows, setRows] = useState(null)
  useEffect(() => {
    if (!rows) return
    api
      .get(`/staff/appointments/${id}/log/`, authHeader())
      .then((response) => setRows(response.data))
      .catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status])
  function toggle() {
    if (rows) {
      setRows(null)
      return
    }
    api
      .get(`/staff/appointments/${id}/log/`, authHeader())
      .then((response) => setRows(response.data))
      .catch(() => setRows([]))
  }
  return (
    <>
      <button onClick={toggle} className="btn-light px-3 py-1 text-sm">
        {t('s.history')}
      </button>
      {rows && (
        <div className="basis-full rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
          {rows.length === 0 && <p>{t('s.nohistory')}</p>}
          {rows.map((row, index) => (
            <p key={index}>
              {new Date(row.at).toLocaleString(locale, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false })} · {row.actor} · {t('log.' + row.action, row.action)} {prettyDetail(row.detail, t)}
            </p>
          ))}
        </div>
      )}
    </>
  )
}

function Login({ onLogin }) {
  const { t } = useLang()
  const [help, setHelp] = useState(false)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  function submit(event) {
    event.preventDefault()
    api
      .post('/auth/token/', { username, password })
      .then((response) => {
        saveStaffSession(response.data)
        window.dispatchEvent(new Event('staff-auth'))
        onLogin()
      })
      .catch((err) => {
        if (err.response && err.response.status === 400) {
          setError(t('s.wrong'))
        } else {
          setError(getErrorText(err))
        }
      })
  }

  return (
    <form onSubmit={submit} className="card mx-auto max-w-sm space-y-3">
      <h1 className="text-xl font-semibold">{t('s.login')}</h1>
      <input
        className="input"
        aria-label={t('s.user')}
        placeholder={t('s.user')}
        value={username}
        onChange={(event) => setUsername(event.target.value)}
      />
      <input
        className="input"
        type="password"
        aria-label={t('s.pass')}
        placeholder={t('s.pass')}
        value={password}
        onChange={(event) => setPassword(event.target.value)}
      />
      {error && <p className="text-red-600">{error}</p>}
      <button className="btn w-full">{t('s.in')}</button>
      <button type="button" onClick={() => setHelp(!help)} className="w-full text-center text-sm text-slate-500 underline">
        {t('f.staff')}
      </button>
      {help && (
        <div className="rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
          <p>{t('f.staffhelp')}</p>
        </div>
      )}
    </form>
  )
}

function Dashboard({ onLogout }) {
  const { t, reasonText, locale, lang } = useLang()
  const [doctors, setDoctors] = useState([])
  const [ticket, setTicket] = useState(null)
  const [walkConflict, setWalkConflict] = useState(null)
  const [walkDoctor, setWalkDoctor] = useState('')
  const seenUrgent = useRef(null)
  const [alertNew, setAlertNew] = useState(false)
  const [doctorId, setDoctorId] = useState('')
  const [me, setMe] = useState(null)
  const [walkOpen, setWalkOpen] = useState(false)
  const [walkError, setWalkError] = useState('')
  const [walk, setWalk] = useState({ full_name: '', phone: '', urgency: 'routine' })
  const [walkRelation, setWalkRelation] = useState('child')
  const [later, setLater] = useState(false)
  const [laterSlots, setLaterSlots] = useState([])
  const [laterDay, setLaterDay] = useState('')
  const [laterSlot, setLaterSlot] = useState('')
  const [queue, setQueue] = useState([])
  const [queueLoading, setQueueLoading] = useState(true)
  const [slow, setSlow] = useState(false)
  const [delay, setDelay] = useState(0)
  const [pending, setPending] = useState([])
  const [multiClinic, setMultiClinic] = useState(false)
  const [cashSearch, setCashSearch] = useState('')
  const [date, setDate] = useState(() => {
    const saved = loadFilters('queue')
    return saved.date && saved.date !== 'today' ? saved.date : new Date().toLocaleDateString('sv-SE')
  })
  const [error, setError] = useState('')

  useEffect(() => {
    api.get('/staff/me/', authHeader()).then((response) => setMe(response.data)).catch(() => setMe({ role: 'admin', doctor: null }))
  }, [])

  useEffect(() => {
    if (!me) return
    api.get('/clinics/').then(async (response) => {
      const lists = await Promise.all(response.data.map((clinic) => api.get(`/clinics/${clinic.slug}/doctors/`).then((r) => r.data.map((d) => ({ ...d, clinic: clinic.name, clinic_slug: clinic.slug })))))
      const all = lists.flat().filter((d) => me.role !== 'doctor' || d.id === me.doctor)
      setDoctors(all)
      setMultiClinic(response.data.length > 1)
      if (all.length > 0) {
        const wanted = loadFilters('queue').doctorId
        const chosen = all.find((item) => String(item.id) === String(wanted)) || all[0]
        setDoctorId(String(chosen.id))
        setDelay(chosen.delay_minutes)
      }
    })
  }, [me, lang])

  useEffect(() => {
    if (!doctorId) return
    const today = new Date().toLocaleDateString('sv-SE')
    saveFilters('queue', { doctorId, date: date === today ? 'today' : date })
  }, [doctorId, date])

  const load = useCallback(() => {
    if (!doctorId) return
    api
      .get(`/staff/queue/?doctor=${doctorId}&date=${date}`, authHeader())
      .then((response) => {
        setQueue(response.data)
        setQueueLoading(false)
        setError('')
        const urgentIds = response.data.filter((row) => row.urgency === 'urgent' && !['completed', 'cancelled', 'no_show'].includes(row.status)).map((row) => row.id)
        if (seenUrgent.current && urgentIds.some((id) => !seenUrgent.current.includes(id))) {
          setAlertNew(true)
          beep()
        }
        seenUrgent.current = urgentIds
      })
      .catch((err) => {
        setQueueLoading(false)
        if (err.response && err.response.status === 401) {
          onLogout()
        } else {
          setError(getErrorText(err))
        }
      })
  }, [doctorId, date, onLogout])

  useEffect(() => {
    setQueue([])
    setQueueLoading(true)
    setSlow(false)
    const timer = setTimeout(() => setSlow(true), 6000)
    return () => clearTimeout(timer)
  }, [doctorId, date])

  const loadPending = useCallback(() => {
    if (me && me.role === 'doctor') return
    api
      .get('/staff/payments/pending/', authHeader())
      .then((response) => setPending(response.data))
      .catch(() => setPending([]))
  }, [me])

  useEffect(() => {
    load()
    loadPending()
    const timer = setInterval(() => {
      load()
      loadPending()
    }, 10000)
    return () => clearInterval(timer)
  }, [load, loadPending])

  function update(id, data) {
    api
      .patch(`/staff/appointments/${id}/`, data, authHeader())
      .then(load)
      .catch((err) => setError(getErrorText(err)))
  }

  const allDoctors = doctorId === 'all'
  const walkDoctorId = allDoctors ? String(walkDoctor || (doctors[0] && doctors[0].id) || '') : doctorId

  useEffect(() => {
    if (!walkOpen || !later || !walkDoctorId) return
    const doctor = doctors.find((item) => String(item.id) === walkDoctorId)
    if (!doctor) return
    api
      .get(`/clinics/${doctor.clinic_slug}/slots/?doctor=${walkDoctorId}`)
      .then((response) => {
        setLaterSlots(response.data)
        setLaterSlot('')
        setLaterDay(response.data.length ? new Date(response.data[0].start).toLocaleDateString('sv-SE') : '')
      })
      .catch(() => setLaterSlots([]))
  }, [walkOpen, later, walkDoctorId, doctors])

  function addWalkIn(event, samePerson = null) {
    if (event) event.preventDefault()
    setWalkError('')
    setWalkConflict(null)
    if (!fullNameOk(walk.full_name)) return setWalkError(t('name.err'))
    const body = { ...walk, doctor: Number(allDoctors ? walkDoctor || doctors[0]?.id : doctorId) }
    if (samePerson !== null) body.same_person = samePerson
    if (samePerson === false) body.relation = walkRelation
    if (later) {
      if (!laterSlot) return setWalkError(t('w.pickslot'))
      body.slot_id = Number(laterSlot)
    }
    api
      .post('/staff/walk-in/', body, authHeader())
      .then((response) => {
        setTicket(response.data)
        setWalk({ full_name: '', phone: '', urgency: 'routine' })
        setWalkOpen(false)
        if (later) {
          setDate(new Date(response.data.slot_start).toLocaleDateString('sv-SE'))
          setLater(false)
        } else {
          setDate(new Date().toLocaleDateString('sv-SE'))
        }
        load()
      })
      .catch((err) => {
        const data = (err.response && err.response.data) || {}
        const code = Array.isArray(data.code) ? data.code[0] : data.code
        if (code === 'phone_taken') {
          setWalkConflict(Array.isArray(data.masked_name) ? data.masked_name[0] : data.masked_name)
          return
        }
        setWalkError(getErrorText(err))
      })
  }

  function setPrice(id, price) {
    update(id, { status: 'completed', final_price: price })
  }

  function voidBill(id) {
    api
      .post(`/staff/appointments/${id}/void-bill/`, {}, authHeader())
      .then(load)
      .catch((err) => setError(getErrorText(err)))
  }

  function restore(id) {
    update(id, { status: 'booked' })
  }

  function changeDoctor(id) {
    setDoctorId(id)
    setError('')
    setWalkError('')
    setWalkConflict(null)
    const doctor = doctors.find((item) => String(item.id) === id)
    setDelay(doctor ? doctor.delay_minutes : 0)
  }

  function saveDelay() {
    const minutes = Number(delay)
    if (!Number.isInteger(minutes) || minutes < 0 || minutes > 240) {
      setError(t('s.delaybad'))
      return
    }
    setError('')
    api
      .patch(`/staff/doctors/${doctorId}/`, { delay_minutes: Number(delay) }, authHeader())
      .then(() => {
        setError('')
        setDoctors(doctors.map((item) => (String(item.id) === doctorId ? { ...item, delay_minutes: Number(delay) } : item)))
        load()
      })
      .catch((err) => setError(getErrorText(err)))
  }

  const busyWith = (item) => queue.find((other) => other.id !== item.id && other.status === 'in_progress' && other.doctor === item.doctor)
  const active = queue.filter((item) => !['completed', 'no_show'].includes(item.status))
  const urgentCount = active.filter((item) => item.urgency === 'urgent').length
  const waits = active.filter((item) => item.queue.wait_minutes !== null).map((item) => item.queue.wait_minutes)
  const averageWait = waits.length ? Math.round(waits.reduce((a, b) => a + b, 0) / waits.length) : 0

  return (
    <div className="flex flex-col">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">{t('s.title')}</h1>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-3 max-sm:order-last">
        {[
          [t('s.waiting'), active.length],
          [t('s.urgent'), urgentCount],
          [t('s.avg'), `${averageWait} ${t('t.min')}`],
        ].map(([label, value]) => (
          <div key={label} className="card text-center">
            <div className="text-2xl font-bold text-brand-700">{value}</div>
            <div className="text-xs text-slate-500">{label}</div>
          </div>
        ))}
      </div>

      <div className="mt-3 flex flex-wrap items-end gap-3">
        <select
          className="input w-full min-w-0 sm:w-auto sm:max-w-md"
          value={doctorId}
          onChange={(event) => changeDoctor(event.target.value)}
        >
          {me && me.role !== 'doctor' && doctors.length > 1 && <option value="all">{t('s.alldoctors')}</option>}
          {doctors.map((doctor) => (
            <option key={doctor.id} value={doctor.id}>
              {doctor.full_name} ({t('sp.' + doctor.specialty, doctor.specialty)}){multiClinic ? ` · ${doctor.clinic}` : ''}
            </option>
          ))}
        </select>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={() => setDate(addDays(date, -1))} aria-label={t('date.prevday')} className="btn-light min-h-11 px-3">
            ‹
          </button>
          <input type="date" aria-label={t('date.today')} className="input w-auto" value={date} onChange={(event) => event.target.value && setDate(event.target.value)} />
          <button type="button" onClick={() => setDate(addDays(date, 1))} aria-label={t('date.nextday')} className="btn-light min-h-11 px-3">
            ›
          </button>
          {[
            ['date.yesterday', -1],
            ['date.today', 0],
            ['date.tomorrow', 1],
          ].map(([key, offset]) => {
            const target = addDays(new Date().toLocaleDateString('sv-SE'), offset)
            return (
              <button
                key={key}
                type="button"
                onClick={() => setDate(target)}
                className={`min-h-9 rounded-full px-3 py-1 text-sm ${date === target ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'}`}
              >
                {t(key)}
              </button>
            )
          })}
        </div>
        {!allDoctors && (
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 px-3 py-1.5 text-sm text-slate-600">
            <label className="flex items-center gap-2">
              {t('s.late')}
              <input type="number" min="0" max="240" className="input w-20 py-1" value={delay} onChange={(event) => setDelay(event.target.value)} />
            </label>
            <button onClick={saveDelay} className="btn-light px-3 py-1">
              {t('s.savedelay')}
            </button>
          </div>
        )}
      </div>

      {alertNew && (
        <div role="alert" className="mt-3 flex items-center justify-between gap-2 rounded-xl bg-red-600 px-4 py-3 text-white">
          <span className="font-semibold">⚠ {t('s.newurgent')}</span>
          <button onClick={() => setAlertNew(false)} className="rounded-lg bg-white px-3 py-1 text-sm font-medium text-red-700">
            {t('s.seen')}
          </button>
        </div>
      )}

      {ticket && (
        <div className="card mt-3 border-emerald-300 bg-emerald-50 print:border-0">
          <h2 className="font-semibold">{t('s.ticket')}</h2>
          <p className="mt-1 text-3xl font-bold text-brand-700">№ {ticket.queue_number}</p>
          <p className="text-sm text-slate-700">
            {ticket.patient_name} · {ticket.doctor} · {t('t.room')} {ticket.room}
          </p>
          <div className="mt-2 inline-block rounded-xl border border-slate-200 bg-white p-2">
            <QRCodeSVG value={`${window.location.origin}/track/${ticket.token}`} size={132} />
          </div>
          <p className="text-xs text-slate-500">{t('s.scanticket')}</p>
          <div className="mt-2 flex gap-2 print:hidden">
            <button onClick={() => window.print()} className="btn px-3 py-1 text-sm">
              {t('s.print')}
            </button>
            <button onClick={() => setTicket(null)} className="btn-light px-3 py-1 text-sm">
              {t('c.close')}
            </button>
          </div>
        </div>
      )}

      <div className="mt-3">
        {me && me.role === 'doctor' ? null : !walkOpen ? (
          <button type="button" onClick={() => setWalkOpen(true)} className="btn">
            + {t('w.add')}
          </button>
        ) : (
          <form onSubmit={addWalkIn} className="card grid gap-3 sm:grid-cols-4">
            <div className="text-sm text-slate-600 sm:col-span-2">
              <NameFields idPrefix="walk" value={walk.full_name} onChange={(full) => setWalk({ ...walk, full_name: full })} />
            </div>
            <label className="text-sm text-slate-600">
              {t('w.phone')}
              <input required className="input mt-1" placeholder="+7 7__ ___ __ __" value={walk.phone} onChange={(event) => setWalk({ ...walk, phone: event.target.value })} />
            </label>
            <label className="text-sm text-slate-600">
              {t('b.urgency')}
              <select className="input mt-1" value={walk.urgency} onChange={(event) => setWalk({ ...walk, urgency: event.target.value })}>
                {URGENCY.map((level) => (
                  <option key={level} value={level}>
                    {t('urgency.' + level)}
                  </option>
                ))}
              </select>
            </label>
            {allDoctors && (
              <label className="text-sm text-slate-600 sm:col-span-4">
                {t('t.doctor')}
                <select className="input mt-1" value={walkDoctor || (doctors[0] && doctors[0].id)} onChange={(event) => setWalkDoctor(event.target.value)}>
                  {doctors.map((doctor) => (
                    <option key={doctor.id} value={doctor.id}>
                      {doctor.full_name} ({t('sp.' + doctor.specialty, doctor.specialty)})
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label className="flex min-h-11 items-center gap-2 text-sm text-slate-700 sm:col-span-4">
              <input type="checkbox" checked={later} onChange={(event) => setLater(event.target.checked)} />
              {t('w.later')}
            </label>
            {later && (
              <div className="rounded-xl bg-slate-50 p-3 sm:col-span-4">
                <div className="flex flex-wrap gap-2">
                  {[...new Set(laterSlots.map((slot) => new Date(slot.start).toLocaleDateString('sv-SE')))].map((day) => (
                    <button
                      key={day}
                      type="button"
                      onClick={() => {
                        setLaterDay(day)
                        setLaterSlot('')
                      }}
                      className={`min-h-9 rounded-full px-3 py-1 text-sm ${laterDay === day ? 'bg-brand-600 text-white' : 'bg-white text-slate-700'}`}
                    >
                      {new Date(day + 'T12:00:00').toLocaleDateString(locale, { weekday: 'short', day: 'numeric', month: 'short' })}
                    </button>
                  ))}
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  {laterSlots
                    .filter((slot) => new Date(slot.start).toLocaleDateString('sv-SE') === laterDay)
                    .map((slot) => (
                      <button
                        key={slot.id}
                        type="button"
                        onClick={() => setLaterSlot(String(slot.id))}
                        className={`min-h-9 rounded-lg border px-3 py-1 text-sm ${String(slot.id) === laterSlot ? 'border-brand-600 bg-brand-600 text-white' : 'border-slate-200 bg-white'}`}
                      >
                        {new Date(slot.start).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit', hour12: false })}
                      </button>
                    ))}
                  {laterSlots.length === 0 && <span className="text-sm text-slate-500">{t('b.none')}</span>}
                </div>
              </div>
            )}
            <p className="text-xs text-slate-500 sm:col-span-4">{t('w.hint')}</p>
            {walkConflict && (
              <div role="alertdialog" className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 sm:col-span-4">
                <p className="font-medium">
                  {t('s.phoneowner')} «{walkConflict}». {t('s.samepatient')}
                </p>
                <label className="mt-2 block text-xs text-slate-700">
                  {t('b.relationq')}
                  <select className="input mt-1 w-full max-w-xs py-1.5 text-sm" value={walkRelation} onChange={(event) => setWalkRelation(event.target.value)}>
                    {['child', 'parent', 'spouse', 'other'].map((code) => (
                      <option key={code} value={code}>
                        {t('rel.' + code)}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="mt-2 flex flex-wrap gap-2">
                  <button type="button" onClick={() => addWalkIn(null, true)} className="btn px-3 py-1 text-sm">
                    {t('s.yessame')}
                  </button>
                  <button type="button" onClick={() => addWalkIn(null, false)} className="btn-light px-3 py-1 text-sm">
                    {t('s.another')}
                  </button>
                  <button type="button" onClick={() => setWalkConflict(null)} className="btn-light px-3 py-1 text-sm">
                    {t('b.nosame')}
                  </button>
                </div>
              </div>
            )}
            {walkError && <p role="alert" className="text-sm text-red-600 sm:col-span-4">{walkError}</p>}
            <div className="flex gap-2 sm:col-span-4">
              <button className="btn">{t('w.save')}</button>
              <button type="button" onClick={() => setWalkOpen(false)} className="btn-light">
                {t('c.close')}
              </button>
            </div>
          </form>
        )}
      </div>

      {pending.length > 0 && (
        <section className="card mt-4 border-amber-200 bg-amber-50 max-sm:order-last" aria-label={t('s.cashdesk')}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-medium">{t('s.cashdesk')}</h2>
            <label className="text-sm text-slate-600">
              <span className="sr-only">{t('s.findslip')}</span>
              <input className="input w-full py-1.5 text-sm sm:w-80" placeholder={t('s.findslip')} value={cashSearch} onChange={(event) => setCashSearch(event.target.value)} />
            </label>
          </div>
          <p className="mt-1 text-sm text-slate-600">{t('s.cashrule')}</p>
          <div className="mt-2 space-y-3">
            {pending
              .filter((item) => {
                const q = cashSearch.trim().toLowerCase()
                return !q || [item.payment.receipt_number, item.patient_name, item.patient_phone].some((v) => v.toLowerCase().includes(q))
              })
              .map((item) => (
                <div key={item.id} className="rounded-xl bg-white p-3 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span>
                      <span className="font-semibold">{item.patient_name}</span> · {item.patient_phone}
                    </span>
                    <span className="text-base font-semibold text-amber-800">{item.payment.amount.toLocaleString('ru-RU')} ₸</span>
                  </div>
                  <div className="text-slate-500">
                    {item.doctor} · {new Date(item.slot_start).toLocaleDateString(locale, { dateStyle: 'medium' })}
                  </div>
                  <ConfirmCash item={item} onDone={() => { loadPending(); load() }} />
                </div>
              ))}
          </div>
        </section>
      )}

      {error && <p className="mt-3 text-red-600">{error}</p>}
      {queueLoading && !error && (
        <p className="mt-4 text-slate-500" role="status">
          {slow ? t('s.slowload') : t('s.loading')}
        </p>
      )}
      {!queueLoading && queue.length === 0 && <p className="mt-4 text-slate-500">{t('s.empty')}</p>}

      <div className="mt-4 space-y-3">
        {queue.map((item, index) => (
          <Fragment key={item.id}>
          {item.status === 'completed' && (index === 0 || queue[index - 1].status !== 'completed') && (
            <h2 className="pt-2 text-lg font-semibold">{t('s.finished')}</h2>
          )}
          <div className="card">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-medium">
                  #{item.queue_number} {item.for_member ? item.for_member.name : item.patient_name}
                  {item.intake_summary.age_group && (
                    <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                      {t('o.' + item.intake_summary.age_group, item.intake_summary.age_group)}
                    </span>
                  )}
                  {allDoctors && <span className="ml-2 text-xs text-slate-500">· {item.doctor}</span>}
                  {item.for_member && (
                    <span className="ml-2 rounded-full bg-sky-100 px-2 py-0.5 text-xs font-medium text-sky-800">
                      {relationText(t, item.for_member)}
                    </span>
                  )}
                </div>
                {item.for_member && <div className="text-xs text-slate-500">{t('s.contact', 'Контакт')}: {item.patient_name}</div>}
                {Object.keys(item.needs || {}).length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-1 text-xs">
                    {['wheelchair', 'escort', 'interpreter'].filter((key) => item.needs[key]).map((key) => (
                      <span key={key} className="rounded-full bg-violet-100 px-2 py-0.5 font-medium text-violet-800">
                        {t('need.' + key)}
                      </span>
                    ))}
                    {item.needs.language && (
                      <span className="rounded-full bg-violet-100 px-2 py-0.5 font-medium text-violet-800">
                        {t('need.lang_' + item.needs.language)}
                      </span>
                    )}
                  </div>
                )}
                <div className="text-sm text-slate-500">
                  {item.patient_phone} · {new Date(item.slot_start).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })}
                </div>
                {item.reasons.some((reason) => reason.startsWith('Red flag')) && (
                  <div role="alert" className="mt-1 rounded-lg bg-red-600 px-2 py-1 text-sm font-semibold text-white">
                    ⚠ {t('s.danger')}
                  </div>
                )}
                <div className="mt-1 text-sm text-slate-600">{item.reasons.map(reasonText).join(', ')}</div>
                <div className="mt-1 space-y-0.5 text-sm text-slate-600">
                  {item.intake_summary.reason_text && (
                    <p>
                      {t('s.reasonlabel')}: {item.intake_summary.reason_text}
                    </p>
                  )}
                  {item.intake_summary.symptoms && (
                    <p>
                      {t('s.symptoms')}: {item.intake_summary.symptoms.map((code) => t('sym.' + code, code)).join(', ')}
                      {item.intake_summary.symptoms_text ? `; ${item.intake_summary.symptoms_text}` : ''}
                    </p>
                  )}
                  {!item.intake_summary.symptoms && item.intake_summary.symptoms_text && (
                    <p>
                      {t('s.symptoms')}: {item.intake_summary.symptoms_text}
                    </p>
                  )}
                  {item.intake_summary.conditions_text && (
                    <p className="text-amber-700">
                      {t('s.condition')}: {item.intake_summary.conditions_text}
                    </p>
                  )}
                </div>
                <div className="mt-1 text-xs">
                  {t('s.risk')}:{' '}
                  <span
                    className={`rounded-full px-2 py-0.5 font-medium ${
                      { low: 'bg-emerald-100 text-emerald-800', medium: 'bg-amber-100 text-amber-800', high: 'bg-red-100 text-red-700' }[item.no_show_risk]
                    }`}
                  >
                    {t('risk.' + item.no_show_risk)}
                  </span>
                  {item.patient_confirmed && <span className="ml-2 text-brand-700">✓ {t('s.patientok')}</span>}
                </div>
              </div>
              <div className="text-right text-sm">
                <StatusBadge status={item.status} />
                {item.queue.position && (
                  <div className="text-slate-500">
                    {t('t.position')} {item.queue.position} · ~{item.queue.wait_minutes} {t('t.min')}
                  </div>
                )}
              </div>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              <select
                className="input w-auto py-1 text-sm"
                value={item.urgency}
                onChange={(event) => update(item.id, { urgency: event.target.value })}
              >
                {URGENCY.map((level) => (
                  <option key={level} value={level}>
                    {t('urgency.' + level)}
                  </option>
                ))}
              </select>
              {item.urgency_confirmed ? (
                <span className="text-sm text-brand-700">✓ {t('s.confirmed')}</span>
              ) : (
                <button
                  onClick={() => update(item.id, { urgency: item.urgency })}
                  className="btn px-3 py-1 text-sm"
                >
                  {t('s.confirmurg')}
                </button>
              )}
              {NEXT_STEP[item.status] && (
                <button
                  disabled={NEXT_STEP[item.status] === 'in_progress' && Boolean(busyWith(item))}
                  onClick={() => update(item.id, { status: NEXT_STEP[item.status] })}
                  className="btn px-4 py-1.5 text-sm"
                >
                  {t('act.' + NEXT_STEP[item.status])}
                </button>
              )}
              {NEXT_STEP[item.status] === 'in_progress' && busyWith(item) && (
                <span role="note" className="basis-full text-sm text-amber-700">
                  {t('s.busywith')} №{busyWith(item).queue_number} {busyWith(item).for_member ? busyWith(item).for_member.name : busyWith(item).patient_name}. {t('s.finishfirst')}
                </span>
              )}
              {item.status === 'booked' && <Reschedule appointment={item} token={item.token} onMoved={load} />}
              {item.status === 'completed' && !item.payment && (
                <button onClick={() => update(item.id, { status: 'in_progress' })} className="btn-light px-3 py-1 text-sm">
                  {t('s.undodone')}
                </button>
              )}
              {['booked', 'checked_in'].includes(item.status) && (
                <button onClick={() => update(item.id, { status: 'no_show' })} className="btn-light px-3 py-1 text-sm">
                  {t('act.no_show')}
                </button>
              )}
              {['booked', 'checked_in'].includes(item.status) && (
                <button
                  onClick={() => window.confirm(t('s.cancelconfirm')) && update(item.id, { status: 'cancelled' })}
                  className="btn-light px-3 py-1 text-sm text-red-700"
                >
                  {t('s.cancelvisit')}
                </button>
              )}
              {item.status === 'no_show' && (
                <button onClick={() => restore(item.id)} className="btn px-3 py-1 text-sm">
                  {t('s.restore')}
                </button>
              )}
              <Link to={`/staff/patients/${item.patient_id}${item.for_member ? `?member=${item.for_member.id}` : ''}`} className="btn-light px-3 py-1 text-sm">
                {t('s.card')}
              </Link>
              <HistoryButton id={item.id} status={item.status} />
            </div>

            {['checked_in', 'in_progress'].includes(item.status) && (
              <div className="mt-3 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">{t('s.setprice')}</div>
            )}

            {item.status === 'completed' && (
              <div className="mt-3 rounded-xl bg-slate-50 p-3 text-sm">
                {!item.billed && <BillForm item={item} onSet={setPrice} />}
                {item.billed && !item.payment && (
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-slate-600">
                      {t('s.billed')}: {item.price.toLocaleString('ru-RU')} ₸ · {t('s.waitpay')}
                    </p>
                    <VoidButton id={item.id} onVoid={voidBill} />
                  </div>
                )}
                {item.payment && item.payment.status === 'paid' && (
                  <p className="text-brand-700">
                    ✓ {t('s.paidby')}: {t('p.' + item.payment.method)} · {item.payment.amount.toLocaleString('ru-RU')} ₸ ·{' '}
                    {t('p.receipt')} № {item.payment.receipt_number}
                    {item.payment.confirmed_by ? ` · ${t('p.confirmedby')}: ${item.payment.confirmed_by}` : ''}
                  </p>
                )}
                {item.payment && item.payment.status !== 'paid' && (
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-amber-700">
                      {t('p.pending')} · № {item.payment.receipt_number} · {item.payment.amount.toLocaleString('ru-RU')} ₸ · {t('s.atcash')}
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>
        </Fragment>
        ))}
      </div>
    </div>
  )
}

export default function Staff() {
  const [loggedIn, setLoggedIn] = useState(Boolean(localStorage.getItem('staffToken')))

  const logout = useCallback(() => {
    clearStaffSession()
    window.dispatchEvent(new Event('staff-auth'))
    setLoggedIn(false)
  }, [])

  if (!loggedIn) {
    return (
      <Login onLogin={() => setLoggedIn(true)} />
    )
  }
  return <Dashboard onLogout={logout} />
}
