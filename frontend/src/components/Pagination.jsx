import { useLang } from '../i18n.jsx'

function pageList(page, pages) {
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1)
  const set = new Set([1, 2, pages - 1, pages, page - 1, page, page + 1])
  const list = [...set].filter((n) => n >= 1 && n <= pages).sort((a, b) => a - b)
  const out = []
  list.forEach((n, i) => {
    if (i > 0 && n - list[i - 1] > 1) out.push('…')
    out.push(n)
  })
  return out
}

export default function Pagination({ page, pages, onChange }) {
  const { t } = useLang()
  if (pages <= 1) return null
  return (
    <nav aria-label={t('j.page')} className="mt-4 flex flex-wrap items-center justify-center gap-1">
      <button type="button" disabled={page <= 1} onClick={() => onChange(page - 1)} className="btn-light min-h-10 px-3 py-1">
        ‹ {t('j.prev')}
      </button>
      {pageList(page, pages).map((n, i) =>
        n === '…' ? (
          <span key={`gap-${i}`} className="px-1 text-slate-400">
            …
          </span>
        ) : (
          <button
            key={n}
            type="button"
            aria-current={n === page ? 'page' : undefined}
            onClick={() => onChange(n)}
            className={`min-h-10 min-w-10 rounded-xl px-3 py-1 text-sm ${n === page ? 'bg-brand-600 text-white' : 'border border-slate-200 bg-white hover:bg-slate-50'}`}
          >
            {n}
          </button>
        ),
      )}
      <button type="button" disabled={page >= pages} onClick={() => onChange(page + 1)} className="btn-light min-h-10 px-3 py-1">
        {t('j.next')} ›
      </button>
    </nav>
  )
}
