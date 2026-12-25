import { useCallback, useEffect, useState } from 'react'
import api, { getErrorText } from '../api.js'
import BackLink from '../components/BackLink.jsx'
import EmptyState from '../components/EmptyState.jsx'
import { useLang } from '../i18n.jsx'
import { getStaffRole, staffHeaders } from '../staffApi.js'

function Row({ account, me, onChanged, onError }) {
  const { t } = useLang()
  const [password, setPassword] = useState('')
  const [note, setNote] = useState('')

  function patch(body, after) {
    onError('')
    api
      .patch(`/staff/manage/accounts/${account.id}/`, body, staffHeaders())
      .then(() => {
        setNote(t('a.changed'))
        if (after) after()
        onChanged()
      })
      .catch((err) => onError(getErrorText(err)))
  }

  function remove() {
    if (!window.confirm(t('c.confirmdel'))) return
    onError('')
    api
      .delete(`/staff/manage/accounts/${account.id}/`, staffHeaders())
      .then(onChanged)
      .catch((err) => onError(getErrorText(err)))
  }

  const isMe = account.username === me
  return (
    <div className="card">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="font-medium">
            {account.username} {account.full_name && <span className="text-slate-500">· {account.full_name}</span>}
            {isMe && <span className="ml-2 rounded-full bg-brand-100 px-2 py-0.5 text-xs text-brand-700">{t('a.you')}</span>}
            {!account.is_active && <span className="ml-2 rounded-full bg-slate-200 px-2 py-0.5 text-xs text-slate-600">{t('a.off')}</span>}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor={`role-${account.id}`}>
            {t('a.role')}
          </label>
          <select id={`role-${account.id}`} className="input w-auto py-1.5" value={account.role} onChange={(e) => patch({ role: e.target.value })}>
            <option value="admin">{t('role.admin')}</option>
            <option value="registrar">{t('role.registrar')}</option>
            <option value="doctor">{t('role.doctor')}</option>
          </select>
          <button type="button" onClick={() => patch({ is_active: !account.is_active })} className="btn-light px-3 py-1.5 text-sm">
            {account.is_active ? t('a.deactivate') : t('a.activate')}
          </button>
          {!isMe && (
            <button type="button" onClick={remove} className="px-2 py-1.5 text-sm text-slate-500 underline">
              {t('c.delete')}
            </button>
          )}
        </div>
      </div>
      <form
        className="mt-3 flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          patch({ password }, () => setPassword(''))
        }}
      >
        <label className="text-sm text-slate-600">
          {t('a.newpass')}
          <input type="password" autoComplete="new-password" className="input mt-1 w-56" value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        <button disabled={password.length < 8} className="btn-light px-3 py-2 text-sm">
          {t('a.reset')}
        </button>
        {note && <span className="text-sm text-brand-700">{note}</span>}
      </form>
    </div>
  )
}

export default function StaffAccounts() {
  const { t } = useLang()
  const [accounts, setAccounts] = useState(null)
  const [me, setMe] = useState('')
  const [form, setForm] = useState({ username: '', password: '', role: 'registrar', full_name: '' })
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [doctors, setDoctors] = useState([])
  const [denied, setDenied] = useState(false)
  const isAdmin = getStaffRole() === 'admin'

  const load = useCallback(() => {
    api
      .get('/staff/manage/accounts/', staffHeaders())
      .then((response) => setAccounts(response.data))
      .catch((err) => {
        if (err.response && [401, 403].includes(err.response.status)) setDenied(true)
        else setError(getErrorText(err))
      })
  }, [])

  useEffect(() => {
    if (!isAdmin) return
    load()
    api.get('/staff/me/', staffHeaders()).then((response) => setMe(response.data.username))
    api.get('/clinics/').then(async (response) => {
      const lists = await Promise.all(response.data.map((clinic) => api.get(`/clinics/${clinic.slug}/doctors/`).then((r) => r.data)))
      setDoctors(lists.flat())
    })
  }, [load, isAdmin])

  function add(event) {
    event.preventDefault()
    setError('')
    setMessage('')
    api
      .post('/staff/manage/accounts/', form, staffHeaders())
      .then(() => {
        setMessage(t('a.created'))
        setForm({ username: '', password: '', role: 'registrar', full_name: '' })
        load()
      })
      .catch((err) => setError(getErrorText(err)))
  }

  if (!isAdmin || denied) return <EmptyState title={t('a.title')} text={t('c.notadmin')} to="/staff" action={t('nav.queue')} />
  if (!accounts) return <p className="text-slate-500">{error || t('loading')}</p>

  return (
    <div className="space-y-4">
      <BackLink to="/staff" />
      <h1 className="text-2xl font-semibold">{t('a.title')}</h1>
      <p className="text-sm text-slate-600">{t('a.rolehelp')}</p>
      {error && <p className="text-red-600">{error}</p>}

      <form onSubmit={add} className="card grid gap-3 sm:grid-cols-2">
        <h2 className="font-medium sm:col-span-2">{t('a.add')}</h2>
        <label className="text-sm text-slate-600">
          {t('a.username')}
          <input className="input mt-1" autoComplete="off" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
        </label>
        <label className="text-sm text-slate-600">
          {t('a.fullname')}
          <input className="input mt-1" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
        </label>
        <label className="text-sm text-slate-600">
          {t('a.password')}
          <input type="password" autoComplete="new-password" className="input mt-1" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </label>
        <label className="text-sm text-slate-600">
          {t('a.role')}
          <select className="input mt-1" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
            <option value="registrar">{t('role.registrar')}</option>
            <option value="admin">{t('role.admin')}</option>
            <option value="doctor">{t('role.doctor')}</option>
          </select>
        </label>
        {form.role === 'doctor' && (
          <label className="text-sm text-slate-600">
            {t('a.doctor')}
            <select className="input mt-1" value={form.doctor || ''} onChange={(e) => setForm({ ...form, doctor: Number(e.target.value) })}>
              <option value="">—</option>
              {doctors.map((doctor) => (
                <option key={doctor.id} value={doctor.id}>
                  {doctor.full_name}
                </option>
              ))}
            </select>
          </label>
        )}
        {message && <p className="text-sm text-brand-700 sm:col-span-2">{message}</p>}
        <button disabled={form.username.trim().length < 3 || form.password.length < 8} className="btn sm:col-span-2">
          {t('a.add')}
        </button>
      </form>

      <div className="space-y-3">
        {accounts.map((account) => (
          <Row key={account.id} account={account} me={me} onChanged={load} onError={setError} />
        ))}
      </div>
    </div>
  )
}
