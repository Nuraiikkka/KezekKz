import { useState } from 'react'
import api, { getErrorText } from '../api.js'
import { useLang } from '../i18n.jsx'
import { staffHeaders } from '../staffApi.js'

export default function ConfirmCash({ item, onDone }) {
  const { t } = useLang()
  const [number, setNumber] = useState('')
  const [error, setError] = useState('')

  function confirm(event) {
    event.preventDefault()
    setError('')
    api
      .post(`/staff/appointments/${item.id}/mark-paid/`, { receipt_number: number.trim() }, staffHeaders())
      .then(() => {
        setNumber('')
        onDone()
      })
      .catch((err) => setError(err.response && err.response.data && err.response.data.receipt_number ? t('s.wrongslip') : getErrorText(err)))
  }

  return (
    <form onSubmit={confirm} className="mt-2">
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-xs text-slate-600">
          {t('s.slipnumber')}
          <input
            className="input mt-1 w-56 py-1.5 text-sm"
            placeholder={item.payment.receipt_number}
            value={number}
            onChange={(event) => setNumber(event.target.value)}
          />
        </label>
        <button disabled={number.trim().length < 5} className="btn px-3 py-1.5 text-sm">
          {t('s.takepay')}
        </button>
      </div>
      {error && <p className="mt-1 text-xs text-red-600">{error}</p>}
    </form>
  )
}
