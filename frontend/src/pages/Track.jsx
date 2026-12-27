import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import api, { getErrorText, mediaUrl } from '../api.js'
import { StatusBadge, UrgencyBadge } from '../components/Badge.jsx'
import BackLink from '../components/BackLink.jsx'
import LeaveTime from '../components/LeaveTime.jsx'
import DelayChoice from '../components/DelayChoice.jsx'
import EmptyState from '../components/EmptyState.jsx'
import Reschedule from '../components/Reschedule.jsx'
import Pay from '../components/Pay.jsx'
import PinCard from '../components/PinCard.jsx'
import { useLang } from '../i18n.jsx'
import { relationText } from '../relation.js'
import { addToken } from '../visits.js'

const FLOW = ['booked', 'checked_in', 'in_progress', 'completed']

export default function Track() {
  const { token } = useParams()
  const { t, locale } = useLang()
  const [appointment, setAppointment] = useState(null)
  const [notFound, setNotFound] = useState(false)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)
  const [botName, setBotName] = useState('')
  const [stars, setStars] = useState(0)
  const [comment, setComment] = useState('')

  useEffect(() => {
    function load() {
      api
        .get(`/appointments/${token}/`)
        .then((response) => {
          setAppointment(response.data)
          addToken(token)
        })
        .catch((err) => {
          if (err.response && err.response.status === 404) {
            setNotFound(true)
          } else {
            setError(getErrorText(err))
          }
        })
    }
    load()
    const timer = setInterval(load, 10000)
    return () => clearInterval(timer)
  }, [token])

  const almostTurn = Boolean(
    appointment && appointment.status === 'booked' && appointment.queue.is_today &&
      appointment.queue.position &&
      appointment.queue.position <= 2 &&
      new Date(appointment.slot_start).getTime() - Date.now() <= 45 * 60000,
  )

  useEffect(() => {
    if (almostTurn && 'Notification' in window && Notification.permission === 'granted') {
      new Notification('KezekKz', { body: t('t.soon') })
    }
  }, [almostTurn, t])

  useEffect(() => {
    api.get('/config/').then((response) => setBotName(response.data.telegram_bot || ''))
  }, [])

  useEffect(() => {
    if ('Notification' in window && Notification.permission === 'default') {
      Notification.requestPermission()
    }
  }, [])

  function cancel() {
    if (!window.confirm(t('t.confirm'))) return
    api
      .post(`/appointments/${token}/cancel/`)
      .then((response) => setAppointment(response.data))
      .catch((err) => setError(getErrorText(err)))
  }

  function rate() {
    api
      .post(`/appointments/${token}/rate/`, { rating: stars, comment })
      .then((response) => setAppointment(response.data))
      .catch((err) => setError(getErrorText(err)))
  }

  function post(path, data) {
    api
      .post(`/appointments/${token}/${path}/`, data)
      .then((response) => setAppointment(response.data))
      .catch((err) => setError(getErrorText(err)))
  }

  function confirmVisit() {
    api
      .post(`/appointments/${token}/confirm/`)
      .then((response) => setAppointment(response.data))
      .catch((err) => setError(getErrorText(err)))
  }

  function arrive() {
    api
      .post(`/appointments/${token}/arrive/`)
      .then((response) => setAppointment(response.data))
      .catch((err) => setError(getErrorText(err)))
  }

  function addToCalendar() {
    const start = new Date(appointment.slot_start)
    const end = new Date(start.getTime() + 20 * 60000)
    const format = (date) => date.toISOString().replace(/[-:]/g, '').split('.')[0] + 'Z'
    const text = [
      'BEGIN:VCALENDAR',
      'VERSION:2.0',
      'BEGIN:VEVENT',
      `UID:${token}@kezekkz`,
      `DTSTAMP:${format(new Date())}`,
      `DTSTART:${format(start)}`,
      `DTEND:${format(end)}`,
      `SUMMARY:${appointment.doctor}`,
      `LOCATION:${appointment.clinic}, ${appointment.room}`,
      'END:VEVENT',
      'END:VCALENDAR',
    ].join('\r\n')
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([text], { type: 'text/calendar' }))
    link.download = 'visit.ics'
    link.click()
  }

  function copyLink() {
    navigator.clipboard.writeText(window.location.href).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    })
  }

  if (notFound) {
    return <EmptyState title={t('nf.visit')} text={t('nf.visittext')} to="/my" action={t('nf.mine')} />
  }

  if (!appointment) {
    return <p className="text-slate-500">{error || t('loading')}</p>
  }

  const queue = appointment.queue
  const step = FLOW.indexOf(appointment.status)
  const finished = ['cancelled', 'no_show'].includes(appointment.status)
  const minutesToVisit = (new Date(appointment.slot_start).getTime() - Date.now()) / 60000
  const showNumber =
    ['booked', 'checked_in', 'in_progress'].includes(appointment.status) && queue.is_today && (appointment.status !== 'booked' || minutesToVisit <= 60)
  const checkInTime = new Date(new Date(appointment.slot_start).getTime() - 60 * 60000).toLocaleString(locale, { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit', hour12: false })

  return (
    <div>
      <BackLink to="/my" />
      {appointment.crisis && !['completed', 'cancelled', 'no_show'].includes(appointment.status) && (
        <div role="alert" className="mb-4 rounded-2xl bg-sky-700 p-4 text-white">
          <p className="text-lg font-semibold">{t('crisis.title')}</p>
          <p className="mt-1 text-sm">{t('crisis.text')}</p>
          <a href="tel:150" className="mt-3 flex min-h-12 items-center justify-center rounded-xl bg-white px-6 py-2 text-xl font-bold text-sky-800">
            {t('crisis.call150')}
          </a>
          <a href="tel:+77272288787" className="mt-2 flex min-h-12 items-center justify-center rounded-xl bg-white px-6 py-2 text-lg font-bold text-sky-800">
            {t('crisis.callalmaty')}
          </a>
          <a href="tel:111" className="mt-2 flex min-h-12 items-center justify-center rounded-xl bg-white px-6 py-2 text-lg font-bold text-sky-800">
            {t('crisis.call111')}
          </a>
          <a href="tel:112" className="mt-2 flex min-h-12 items-center justify-center rounded-xl bg-white/90 px-6 py-2 text-xl font-bold text-red-700">
            {t('crisis.call112')}
          </a>
        </div>
      )}
      {appointment.emergency && !appointment.crisis && !['completed', 'cancelled', 'no_show'].includes(appointment.status) && (
        <div role="alert" className="mb-4 rounded-2xl bg-red-600 p-4 text-white">
          <p className="font-medium">{t('t.emergency')}</p>
          <a href="tel:103" className="mt-3 flex min-h-14 items-center justify-center rounded-xl bg-white px-6 py-3 text-2xl font-bold text-red-700">
            {t('q.call103')}
          </a>
        </div>
      )}
      {almostTurn && (
        <div className="mb-4 rounded-2xl bg-amber-100 p-4 font-medium text-amber-900">
          {t('t.soon')} {appointment.room}.
        </div>
      )}

      <div className="card text-center">
        <p className="text-sm text-slate-500">
          {t('t.hello')}, {appointment.first_name}!{showNumber ? ` ${t('t.number')}` : ''}
        </p>
        {showNumber && <p className="text-7xl font-bold text-brand-700">{appointment.queue_number}</p>}
        <div className="mt-2 flex justify-center gap-2">
          <StatusBadge status={appointment.status} />
          {!finished && <UrgencyBadge urgency={appointment.urgency} />}
        </div>

        {!finished && (
          <div className="mt-5 flex items-center">
            {FLOW.map((name, index) => (
              <div key={name} className="flex flex-1 items-center last:flex-none">
                <div
                  className={`h-3 w-3 rounded-full ${index <= step ? 'bg-brand-600' : 'bg-slate-200'} ${
                    index === step ? 'ring-4 ring-brand-100' : ''
                  }`}
                />
                {index < FLOW.length - 1 && <div className={`h-0.5 flex-1 ${index < step ? 'bg-brand-600' : 'bg-slate-200'}`} />}
              </div>
            ))}
          </div>
        )}

        {queue.position && !queue.is_today && (
          <p className="mt-5 rounded-xl bg-brand-50 p-3 text-lg font-semibold text-brand-700">
            {new Date(appointment.slot_start).toLocaleString(locale, { weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit', hour12: false })}
          </p>
        )}

        {queue.position && queue.is_today && (
          <div className="mt-5 grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-brand-50 p-3">
              <div className="text-xs text-slate-500">{t('t.position')}</div>
              <div className="text-2xl font-semibold">{queue.position}</div>
            </div>
            <div className="rounded-xl bg-brand-50 p-3">
              <div className="text-xs text-slate-500">{t('t.wait')}</div>
              <div className="text-2xl font-semibold">
                ~{queue.wait_minutes} {t('t.min')}
              </div>
            </div>
          </div>
        )}
      </div>

      {queue.visit_minutes && (
        <p className="mt-3 text-center text-xs text-slate-500">
          {queue.real_data ? t('t.real') : t('t.default')}: ~{queue.visit_minutes} {t('t.min')}
        </p>
      )}

      <div className="card mt-4 space-y-2 text-sm">
        <p>
          <span className="text-slate-500">{t('t.clinic')}:</span> {appointment.clinic}
        </p>
        <p className="flex items-center gap-2">
          {appointment.doctor_photo && <img src={mediaUrl(appointment.doctor_photo)} alt="" className="h-10 w-10 rounded-full object-cover" />}
          <span>
            <span className="text-slate-500">{t('t.doctor')}:</span> {appointment.doctor} (
            {t('sp.' + appointment.specialty, appointment.specialty)})
          </span>
        </p>
        <p>
          <span className="text-slate-500">{t('t.room')}:</span> {appointment.room}
        </p>
        {appointment.for_member && (
          <p>
            <span className="text-slate-500">{t('fam.visitfor')}:</span> {appointment.for_member.name} ({relationText(t, appointment.for_member)})
          </p>
        )}
        {Object.keys(appointment.needs || {}).length > 0 && (
          <p>
            <span className="text-slate-500">{t('need.shown')}:</span>{' '}
            {['wheelchair', 'escort', 'interpreter'].filter((key) => appointment.needs[key]).map((key) => t('need.' + key)).join(', ')}
            {appointment.needs.language ? ` · ${t('need.language')}: ${t('need.lang_' + appointment.needs.language)}` : ''}
          </p>
        )}
        <p>
          <span className="text-slate-500">{t('t.time')}:</span> {new Date(appointment.slot_start).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short', hour12: false })} ({t('tz.short')})
        </p>
        <p>
          <span className="text-slate-500">{t('p.priceshort')}:</span>{' '}
          {appointment.billed ? `${appointment.price.toLocaleString('ru-RU')} ₸` : t('p.doctorpriceshort')}
          {appointment.payment && appointment.payment.status === 'paid' && (
            <span className="ml-2 text-brand-700">✓ {t('p.paidshort')}</span>
          )}
        </p>
        <p>
          <span className="text-slate-500">{t('b.urgency')}:</span> {t('urgency.' + appointment.urgency)} (
          {appointment.urgency_confirmed ? t('t.confirmed') : t('t.notconfirmed')})
        </p>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        {appointment.status === 'booked' && !appointment.patient_confirmed && (
          <button onClick={confirmVisit} className="btn">
            {t('t.confirmcome')}
          </button>
        )}
        {appointment.status === 'booked' && minutesToVisit <= 60 && (
          <button onClick={arrive} className="btn">
            {t('t.arrive')}
          </button>
        )}
        <Reschedule appointment={appointment} token={token} onMoved={setAppointment} />
        {['cancelled', 'no_show'].includes(appointment.status) && (
          <Link to={`/clinics/${appointment.clinic_slug}/questions`} className="btn">
            {t('t.again')}
          </Link>
        )}
      </div>
      {appointment.status === 'booked' && minutesToVisit > 60 && (
        <p className="mt-2 text-sm text-slate-600">
          {t('t.checkinfrom')} {checkInTime}
        </p>
      )}

      <details className="mt-3 text-sm">
        <summary className="inline-flex min-h-11 cursor-pointer items-center rounded-xl border border-slate-200 px-4 text-slate-700">{t('t.more')}</summary>
        <div className="mt-2 flex flex-wrap gap-2">
          <button onClick={copyLink} className="btn-light">
            {copied ? t('t.copied') : t('t.copy')}
          </button>
          {!finished && appointment.status !== 'completed' && (
            <button onClick={addToCalendar} className="btn-light">
              {t('t.calendar')}
            </button>
          )}
          {appointment.status === 'booked' && (
            <button onClick={cancel} className="btn-light border-red-200 text-red-600">
              {t('t.cancel')}
            </button>
          )}
        </div>
      </details>
      {!appointment.emergency && <LeaveTime appointment={appointment} />}

      {['booked', 'checked_in'].includes(appointment.status) && (
        <div className="card mt-4 text-sm">
          <h2 className="mb-1 font-medium">{t('prep.title')}</h2>
          <p className="text-slate-600">{t('prep.' + appointment.specialty_code, t('prep.generic'))}</p>
          <p className="mt-1 text-slate-500">{t('prep.generic')}</p>
          <a
            href={`https://2gis.kz/search/${encodeURIComponent(appointment.clinic_address || appointment.clinic)}`}
            target="_blank"
            rel="noreferrer"
            className="btn-light mt-3"
          >
            {t('addr.open')}
          </a>
        </div>
      )}

      {appointment.status === 'completed' && (
        <div className="card mt-4 text-center">
          <p className="font-medium">{appointment.rating ? t('t.thanks') : t('t.rate')}</p>
          <div className="mt-2 flex justify-center gap-1 text-3xl">
            {[1, 2, 3, 4, 5].map((value) => (
              <button
                key={value}
                disabled={Boolean(appointment.rating)}
                onClick={() => setStars(value)}
                aria-label={`${value} ${t('t.of5')}`}
                aria-pressed={value <= (appointment.rating || stars)}
                className={value <= (appointment.rating || stars) ? 'text-amber-400' : 'text-slate-300'}
              >
                <span aria-hidden="true">★</span>
              </button>
            ))}
          </div>
          {!appointment.rating && stars > 0 && (
            <div className="mt-3 text-left">
              <textarea
                className="input"
                rows={2}
                maxLength={500}
                placeholder={t('t.comment')}
                value={comment}
                onChange={(event) => setComment(event.target.value)}
              />
              <button onClick={rate} className="btn mt-2">
                {t('t.send')}
              </button>
            </div>
          )}
          {appointment.rating_comment && <p className="mt-2 text-sm text-slate-600">“{appointment.rating_comment}”</p>}
        </div>
      )}

      {appointment.status === 'completed' && appointment.billed && <Pay appointment={appointment} onChange={setAppointment} />}
      {['checked_in', 'in_progress', 'completed'].includes(appointment.status) && !appointment.billed && (
        <div className="card mt-4 text-sm text-slate-600">{t('p.afterprice')}</div>
      )}
      {appointment.status === 'booked' && <p className="mt-4 text-center text-xs text-slate-500">{t('p.when')}</p>}

      <DelayChoice appointment={appointment} token={token} onMoved={setAppointment} />

      {appointment.status !== 'cancelled' && <PinCard appointment={appointment} token={token} />}

      {appointment.offer && (
        <div className="card mt-4 border-brand-200 bg-brand-50">
          <p className="font-medium">{t('e.offer')}</p>
          <p className="mt-1 text-sm">
            {new Date(appointment.offer.slot_start).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short', hour12: false })} ·{' '}
            {appointment.offer.doctor} · {t('t.room')} {appointment.offer.room}
          </p>
          <p className="text-xs text-slate-500">
            {t('e.left')}: {appointment.offer.minutes_left}
          </p>
          <div className="mt-3 flex gap-2">
            <button onClick={() => post('offer/accept')} className="btn">
              {t('e.accept')}
            </button>
            <button onClick={() => post('offer/decline')} className="btn-light">
              {t('e.decline')}
            </button>
          </div>
        </div>
      )}

      {appointment.status === 'booked' && !appointment.offer && (
        <div className="card mt-4 text-sm">
          {appointment.wants_earlier ? (
            <div className="flex items-center justify-between gap-3">
              <span className="text-slate-600">{t('e.on')}</span>
              <button onClick={() => post('earlier', { wants: false })} className="btn-light shrink-0">
                {t('e.off')}
              </button>
            </div>
          ) : (
            <button onClick={() => post('earlier', { wants: true })} className="btn-light w-full">
              {t('e.ask')}
            </button>
          )}
        </div>
      )}

      {botName && ['booked', 'checked_in'].includes(appointment.status) && (
        <div className="card mt-4 text-sm">
          {appointment.telegram_connected ? (
            <p className="text-brand-700">✓ {t('tg.on')}</p>
          ) : (
            <div className="flex items-center justify-between gap-3">
              <span className="text-slate-600">{t('tg.hint')}</span>
              <a
                href={`https://t.me/${botName}?start=${token}`}
                target="_blank"
                rel="noreferrer"
                className="btn shrink-0"
              >
                {t('tg.connect')}
              </a>
            </div>
          )}
        </div>
      )}

      {appointment.status === 'booked' && appointment.patient_confirmed && (
        <p className="mt-3 text-sm text-brand-700">✓ {t('t.confirmed2')}</p>
      )}

      {error && <p className="mt-3 text-red-600">{error}</p>}

      <p className="mt-4 text-xs text-slate-500">{t('t.refresh')}</p>

    </div>
  )
}
