import { useRef, useState } from 'react'
import api, { getErrorText } from '../api.js'
import { useLang } from '../i18n.jsx'
import { staffHeaders } from '../staffApi.js'

const MAX_SIDE = 320

function resize(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('read'))
    reader.onload = () => {
      const image = new Image()
      image.onerror = () => reject(new Error('image'))
      image.onload = () => {
        const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height))
        const canvas = document.createElement('canvas')
        canvas.width = Math.round(image.width * scale)
        canvas.height = Math.round(image.height * scale)
        canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height)
        resolve(canvas.toDataURL('image/jpeg', 0.85))
      }
      image.src = reader.result
    }
    reader.readAsDataURL(file)
  })
}

export default function PhotoPicker({ doctor, onChange }) {
  const { t } = useLang()
  const input = useRef(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const base = import.meta.env.VITE_API_URL ? new URL(import.meta.env.VITE_API_URL).origin : 'http://localhost:8000'

  async function pick(event) {
    const file = event.target.files && event.target.files[0]
    event.target.value = ''
    if (!file) return
    setError('')
    setBusy(true)
    try {
      const image = await resize(file)
      const response = await api.post(`/staff/manage/doctors/${doctor.id}/photo/`, { image }, staffHeaders())
      onChange(response.data)
    } catch (err) {
      setError(err.response ? getErrorText(err) : t('c.photohelp'))
    }
    setBusy(false)
  }

  function remove() {
    api
      .delete(`/staff/manage/doctors/${doctor.id}/photo/`, staffHeaders())
      .then((response) => onChange(response.data))
      .catch((err) => setError(getErrorText(err)))
  }

  return (
    <div className="flex items-center gap-3">
      {doctor.photo_url ? (
        <img src={`${base}${doctor.photo_url}`} alt={doctor.full_name} className="h-16 w-16 rounded-full object-cover" />
      ) : (
        <span className="flex h-16 w-16 items-center justify-center rounded-full bg-brand-100 text-xl font-semibold text-brand-700">
          {doctor.full_name.slice(0, 1)}
        </span>
      )}
      <div>
        <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" onChange={pick} className="sr-only" aria-label={t('c.upload')} />
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy} onClick={() => input.current.click()} className="btn-light px-3 py-1.5 text-sm">
            {t('c.upload')}
          </button>
          {doctor.photo_url && (
            <button type="button" onClick={remove} className="px-2 py-1.5 text-sm text-slate-500 underline">
              {t('c.removephoto')}
            </button>
          )}
        </div>
        <p className="mt-1 text-xs text-slate-500">{t('c.photohelp')}</p>
        {error && <p className="text-xs text-red-600">{error}</p>}
      </div>
    </div>
  )
}
