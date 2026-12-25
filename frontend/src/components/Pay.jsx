import { QRCodeSVG } from 'qrcode.react'
import { useState } from 'react'
import api, { getErrorText } from '../api.js'
import { useLang } from '../i18n.jsx'

const MAIN_METHODS = ['kaspi', 'card']
const OTHER_METHODS = ['apple_pay', 'google_pay', 'insurance', 'cash']

function formatMoney(value) {
  return `${value.toLocaleString('ru-RU')} ₸`
}

function CashSlip({ appointment }) {
  const { t } = useLang()
  const payment = appointment.payment
  return (
    <div className="card mt-4 border-amber-200">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-medium">{payment.method === 'cash' ? t('p.cashslip') : t('p.checkslip')}</h2>
        <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800">{t('p.pending')}</span>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-2">
          <QRCodeSVG value={payment.receipt_number} size={112} />
        </div>
        <div className="space-y-1 text-sm">
          <p className="text-slate-500">{t('p.slipnumber')}</p>
          <p className="text-2xl font-bold tracking-wide">{payment.receipt_number}</p>
          <p className="text-2xl font-bold text-brand-700">{formatMoney(payment.amount)}</p>
          <p>
            <span className="text-slate-500">{t('t.doctor')}:</span> {appointment.doctor}
          </p>
        </div>
      </div>
      <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{payment.method === 'cash' ? t('p.slipwait') : t('p.checkwait')}</p>
      <p className="mt-2 text-xs text-slate-500">{t('p.slipafter')}</p>
      <button onClick={() => window.print()} className="btn-light mt-3">
        {t('p.printslip')}
      </button>
    </div>
  )
}

function Receipt({ appointment }) {
  const { t, locale } = useLang()
  const payment = appointment.payment
  const paid = payment.status === 'paid'

  if (!paid) return <CashSlip appointment={appointment} />

  return (
    <div className="card mt-4">
      <div className="flex items-center justify-between">
        <h2 className="font-medium">
          {t('p.receipt')} <span className="rounded bg-slate-200 px-1.5 py-0.5 text-xs font-semibold text-slate-700">{t('p.demobadge')}</span>
        </h2>
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${paid ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}`}
        >
          {paid ? t('p.paid') : t('p.pending')}
        </span>
      </div>
      <div className="mt-3 space-y-1 text-sm">
        <p>
          <span className="text-slate-500">№</span> {payment.receipt_number}
        </p>
        <p>
          <span className="text-slate-500">{t('t.doctor')}:</span> {appointment.doctor}
        </p>
        <p>
          <span className="text-slate-500">{t('p.method')}:</span> {t('p.' + payment.method)}
          {payment.card_last4 && ` ${t('p.card4')}${payment.card_last4}`}
        </p>
        {payment.paid_at && (
          <p>
            <span className="text-slate-500">{t('t.time')}:</span>{' '}
            {new Date(payment.paid_at).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short', hour12: false })}
          </p>
        )}
        {payment.confirmed_by && (
          <p>
            <span className="text-slate-500">{t('p.confirmedby')}:</span> {payment.confirmed_by}
          </p>
        )}
        <p className="pt-1 text-lg font-semibold">{payment.amount === 0 ? t('p.free') : formatMoney(payment.amount)}</p>
      </div>
      <button onClick={() => window.print()} className="btn-light mt-3">
        {t('p.print')}
      </button>
    </div>
  )
}

export default function Pay({ appointment, onChange }) {
  const { t } = useLang()
  const [method, setMethod] = useState('kaspi')
  const [cardNumber, setCardNumber] = useState('')
  const [expiry, setExpiry] = useState('')
  const [cvc, setCvc] = useState('')
  const [iin, setIin] = useState('')
  const [error, setError] = useState('')
  const [others, setOthers] = useState(false)

  if (appointment.payment) {
    return <Receipt appointment={appointment} />
  }

  function pay() {
    setError('')
    const data = { method }
    if (method === 'card') data.card_number = cardNumber
    if (method === 'insurance') data.iin = iin
    api
      .post(`/appointments/${appointment.token}/pay/`, data)
      .then((response) => onChange(response.data))
      .catch((err) => setError(getErrorText(err)))
  }

  return (
    <div className="card mt-4">
      <h2 className="font-medium">{t('p.title')}</h2>
      <div className="mt-1 text-2xl font-bold text-brand-700">{formatMoney(appointment.price)}</div>
      <p className="text-xs text-slate-500">{t('p.demo')}</p>
      <p className="mt-1 text-sm text-slate-600">{t('p.showdoctor')}</p>

      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
        {(others ? [...MAIN_METHODS, ...OTHER_METHODS] : MAIN_METHODS).map((item) => (
          <button
            key={item}
            onClick={() => setMethod(item)}
            className={`rounded-xl border px-2 py-2 text-sm transition ${
              method === item ? 'border-brand-600 bg-brand-50 font-medium text-brand-700' : 'border-slate-200 hover:bg-slate-50'
            }`}
          >
            {t('p.' + item)}
          </button>
        ))}
        {!others && (
          <button onClick={() => setOthers(true)} className="rounded-xl border border-dashed border-slate-300 px-2 py-2 text-sm text-slate-600 hover:bg-slate-50">
            {t('p.other')}
          </button>
        )}
      </div>

      <div className="mt-4">
        {method === 'kaspi' && (
          <div className="flex flex-col items-center gap-2">
            <div className="rounded-xl border border-slate-200 bg-white p-3">
              <QRCodeSVG value="https://kaspi.kz/qr" size={140} />
            </div>
            <p className="text-sm text-slate-500">{t('p.kaspihint')}</p>
            <a href="https://kaspi.kz/qr" target="_blank" rel="noreferrer" className="btn-light">
              {t('p.kaspilink')}
            </a>
          </div>
        )}

        {(method === 'apple_pay' || method === 'google_pay') && (
          <p className="rounded-xl bg-slate-50 p-3 text-center text-sm text-slate-600">{t('p.walletdemo')}</p>
        )}

        {method === 'card' && (
          <div className="space-y-2">
            <input
              className="input"
              inputMode="numeric"
              placeholder={t('p.cardnumber')}
              value={cardNumber}
              onChange={(event) => setCardNumber(event.target.value)}
            />
            <div className="grid grid-cols-2 gap-2">
              <input className="input" placeholder={t('p.expiry')} value={expiry} onChange={(event) => setExpiry(event.target.value)} />
              <input className="input" placeholder={t('p.cvc')} value={cvc} onChange={(event) => setCvc(event.target.value)} />
            </div>
            <p className="text-xs text-slate-500">4242 4242 4242 4242</p>
          </div>
        )}

        {method === 'insurance' && (
          <div className="space-y-2">
            <p className="text-sm text-slate-600">{t('p.insurancehint')}</p>
            <input className="input" inputMode="numeric" placeholder={t('p.iin')} value={iin} onChange={(event) => setIin(event.target.value)} />
          </div>
        )}

        {method === 'cash' && <p className="text-sm text-slate-600">{t('p.cashhint2')}</p>}
      </div>

      {error && <p className="mt-3 text-red-600">{error}</p>}

      <button onClick={pay} className="btn mt-4 w-full">
        {method === 'kaspi' ? t('p.kaspidone') : method === 'apple_pay' || method === 'google_pay' ? t('p.' + method) : t('p.pay')}
      </button>
    </div>
  )
}
