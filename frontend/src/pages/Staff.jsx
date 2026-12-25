import { Fragment, useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { getErrorText } from '../api.js'
import { StatusBadge } from '../components/Badge.jsx'
import ConfirmCash from '../components/ConfirmCash.jsx'
import { useLang } from '../i18n.jsx'
import { addDays, clearStaffSession, loadFilters, saveFilters, saveStaffSession, staffHeaders } from '../staffApi.js'

const URGENCY = ['routine', 'priority', 'urgent']

const STATUS_BUTTONS = ['checked_in', 'in_progress', 'completed', 'no_show']

const MAX_PRICE = 500000

function authHeader() {
  return staffHeaders()
}

function BillForm({ item, onSet }) {
  const { t } = useLang()
  const [price, setPrice] = useState(String(item.price))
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
      <button disabled={!valid} onClick={() => onSet(item.id, Number(price))} className="btn px-3 py-1 text-sm">
        {t('s.billnow')}
      </button>
    </div>
  )
}


function HistoryButton({ id }) {
  const { t, locale } = useLang()
  const [rows, setRows] = useState(null)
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
              {new Date(row.at).toLocaleString(locale, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false })} · {row.actor} · {t('log.' + row.action, row.action)} {row.detail}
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
  const { t, reasonText, locale } = useLang()
  const [doctors, setDoctors] = useState([])
  const [doctorId, setDoctorId] = useState('')
  const [me, setMe] = useState(null)
  const [walkOpen, setWalkOpen] = useState(false)
  const [walkError, setWalkError] = useState('')
  const [walk, setWalk] = useState({ full_name: '', phone: '', urgency: 'routine' })
  const [queue, setQueue] = useState([])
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
      const lists = await Promise.all(response.data.map((clinic) => api.get(`/clinics/${clinic.slug}/doctors/`).then((r) => r.data.map((d) => ({ ...d, clinic: clinic.name })))))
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
  }, [me])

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
        setError('')
      })
      .catch((err) => {
        if (err.response && err.response.status === 401) {
          onLogout()
        } else {
          setError(getErrorText(err))
        }
      })
  }, [doctorId, date, onLogout])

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

  function addWalkIn(event) {
    event.preventDefault()
    setWalkError('')
    api
      .post('/staff/walk-in/', { ...walk, doctor: Number(doctorId) }, authHeader())
      .then(() => {
        setWalk({ full_name: '', phone: '', urgency: 'routine' })
        setWalkOpen(false)
        setDate(new Date().toLocaleDateString('sv-SE'))
        load()
      })
      .catch((err) => setWalkError(getErrorText(err)))
  }

  function setPrice(id, price) {
    if (!window.confirm(`${t('s.confirmbill')} ${price.toLocaleString('ru-RU')} ₸?`)) return
    update(id, { status: 'completed', final_price: price })
  }

  function voidBill(id) {
    if (!window.confirm(t('s.confirmvoid'))) return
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
        setDoctors(doctors.map((item) => (String(item.id) === doctorId ? { ...item, delay_minutes: Number(delay) } : item)))
        load()
      })
      .catch((err) => setError(getErrorText(err)))
  }

  const active = queue.filter((item) => item.status !== 'completed')
  const urgentCount = active.filter((item) => item.urgency === 'urgent').length
  const waits = active.filter((item) => item.queue.wait_minutes !== null).map((item) => item.queue.wait_minutes)
  const averageWait = waits.length ? Math.round(waits.reduce((a, b) => a + b, 0) / waits.length) : 0

  return (
    <div>
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">{t('s.title')}</h1>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-3">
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
          className="input w-auto"
          value={doctorId}
          onChange={(event) => changeDoctor(event.target.value)}
        >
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
        <label className="text-sm text-slate-600">
          {t('s.late')}
          <input
            type="number"
            min="0"
            max="240"
            className="input ml-2 w-20 py-1"
            value={delay}
            onChange={(event) => setDelay(event.target.value)}
          />
        </label>
        <button onClick={saveDelay} className="btn-light">
          {t('s.save')}
        </button>
      </div>

      <div className="mt-3">
        {me && me.role === 'doctor' ? null : !walkOpen ? (
          <button type="button" onClick={() => setWalkOpen(true)} className="btn">
            + {t('w.add')}
          </button>
        ) : (
          <form onSubmit={addWalkIn} className="card grid gap-3 sm:grid-cols-4">
            <label className="text-sm text-slate-600 sm:col-span-2">
              {t('w.name')}
              <input required className="input mt-1" value={walk.full_name} onChange={(event) => setWalk({ ...walk, full_name: event.target.value })} />
            </label>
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
            <p className="text-xs text-slate-500 sm:col-span-4">{t('w.hint')}</p>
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
        <section className="card mt-4 border-amber-200 bg-amber-50" aria-label={t('s.cashdesk')}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-medium">{t('s.cashdesk')}</h2>
            <label className="text-sm text-slate-600">
              <span className="sr-only">{t('s.findslip')}</span>
              <input className="input w-72 py-1.5 text-sm" placeholder={t('s.findslip')} value={cashSearch} onChange={(event) => setCashSearch(event.target.value)} />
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
                      <span className="font-semibold">№ {item.payment.receipt_number}</span> · {item.patient_name} · {item.patient_phone}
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
      {queue.length === 0 && <p className="mt-4 text-slate-500">{t('s.empty')}</p>}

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
                  {item.for_member && (
                    <span className="ml-2 rounded-full bg-sky-100 px-2 py-0.5 text-xs font-medium text-sky-800">
                      {t('rel.' + item.for_member.relation)}, {item.for_member.age} {t('fam.years')}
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
              {!['completed', 'cancelled', 'no_show'].includes(item.status) && STATUS_BUTTONS.map((status) => (
                <button key={status} onClick={() => update(item.id, { status })} className="btn-light px-3 py-1 text-sm">
                  {t('act.' + status)}
                </button>
              ))}
              {item.status === 'no_show' && (
                <button onClick={() => restore(item.id)} className="btn px-3 py-1 text-sm">
                  {t('s.restore')}
                </button>
              )}
              <Link to={`/staff/patients/${item.patient_id}`} className="btn-light px-3 py-1 text-sm">
                {t('s.card')}
              </Link>
              <HistoryButton id={item.id} />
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
                    <button onClick={() => voidBill(item.id)} className="btn-light border-red-200 px-3 py-1 text-sm text-red-600">
                      {t('s.voidbill')}
                    </button>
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
