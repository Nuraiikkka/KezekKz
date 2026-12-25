import { useEffect, useState } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import api from '../api.js'
import { useLang } from '../i18n.jsx'
import { clearStaffSession, getStaffRole, staffHeaders } from '../staffApi.js'

const LANGS = ['ru', 'kk', 'en']

function hasToken() {
  try {
    return Boolean(localStorage.getItem('staffToken'))
  } catch {
    return false
  }
}

export default function StaffHeader() {
  const { lang, setLang, t } = useLang()
  const navigate = useNavigate()
  const [loggedIn, setLoggedIn] = useState(hasToken)
  const [role, setRole] = useState(getStaffRole)
  const [menu, setMenu] = useState(false)

  useEffect(() => {
    function refresh() {
      setLoggedIn(hasToken())
      setRole(getStaffRole())
    }
    window.addEventListener('staff-auth', refresh)
    return () => window.removeEventListener('staff-auth', refresh)
  }, [])

  useEffect(() => {
    if (!loggedIn) return
    api
      .get('/staff/me/', staffHeaders())
      .then((response) => {
        localStorage.setItem('staffRole', response.data.role)
        localStorage.setItem('staffDoctor', response.data.doctor || '')
        setRole(response.data.role)
      })
      .catch(() => {})
  }, [loggedIn])

  function linkClass({ isActive }) {
    return `whitespace-nowrap rounded-lg px-2.5 py-2 text-sm ${
      isActive ? 'bg-white/20 font-medium text-white' : 'text-brand-100 hover:bg-white/10'
    }`
  }

  function logout() {
    try {
      clearStaffSession()
    } catch {
      setLoggedIn(false)
    }
    setLoggedIn(false)
    window.dispatchEvent(new Event('staff-auth'))
    navigate('/staff')
    window.location.reload()
  }

  return (
    <header className="z-10 bg-brand-900 text-white sm:sticky sm:top-0 print:hidden">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-2 gap-y-1 px-3 py-2 sm:px-4 sm:py-3 lg:flex-nowrap">
        <Link to="/staff" className="flex items-center gap-2 text-lg font-semibold">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-white text-brand-700">K</span>
          KezekKz
          <span className="rounded-md bg-white/15 px-2 py-0.5 text-xs font-medium uppercase tracking-wide">
            {loggedIn ? t('role.' + role) : t('nav.badge')}
          </span>
        </Link>
        {loggedIn && (
          <button onClick={() => setMenu(!menu)} aria-label="menu" aria-expanded={menu} className="rounded-lg bg-white/10 px-3 py-2 text-sm lg:hidden">
            ☰
          </button>
        )}
        <nav className={`${loggedIn && !menu ? 'hidden lg:flex' : 'flex'} w-full flex-wrap items-center gap-1 lg:w-auto lg:flex-nowrap`}>
          {loggedIn && (
            <>
              <NavLink to="/staff" end className={linkClass}>
                {t('nav.queue')}
              </NavLink>
              <NavLink to="/staff/visits" className={linkClass}>
                {t('nav.journal')}
              </NavLink>
              <NavLink to="/staff/patients" className={linkClass}>
                {t('s.patients')}
              </NavLink>
              {role === 'admin' && (
                <>
                  <NavLink to="/staff/clinic" className={linkClass}>
                    {t('nav.clinic')}
                  </NavLink>
                  <NavLink to="/staff/accounts" className={linkClass}>
                    {t('nav.accounts')}
                  </NavLink>
                  <NavLink to="/staff/stats" className={linkClass}>
                    {t('s.stats')}
                  </NavLink>
                </>
              )}
              <NavLink to="/staff/board" className={linkClass}>
                {t('nav.board')}
              </NavLink>
              <NavLink to="/qr" className={linkClass}>
                {t('s.qr')}
              </NavLink>
            </>
          )}
          <div className="ml-2 flex overflow-hidden rounded-lg border border-white/30 text-xs">
            {LANGS.map((code) => (
              <button
                key={code}
                onClick={() => setLang(code)}
                className={`px-2 py-1 uppercase ${lang === code ? 'bg-white text-brand-900' : 'text-white'}`}
              >
                {code}
              </button>
            ))}
          </div>
          {loggedIn && (
            <button onClick={logout} className="ml-1 whitespace-nowrap rounded-lg px-2.5 py-2 text-sm text-brand-100 hover:bg-white/10">
              {t('nav.logout')}
            </button>
          )}
        </nav>
      </div>
    </header>
  )
}
