// One expand for secondary detail — required info stays on screen,
// extra detail is one tap away, never deleted.
import type { ReactNode } from 'react'

export default function Expand({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="group rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70 dark:bg-slate-900 dark:ring-slate-700">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 text-sm font-semibold text-slate-800 marker:hidden dark:text-slate-100 sm:px-5 [&::-webkit-details-marker]:hidden">
        {title}
        <span aria-hidden="true" className="shrink-0 text-slate-400 transition-transform group-open:rotate-180">▾</span>
      </summary>
      <div className="space-y-4 border-t border-slate-100 px-4 py-4 dark:border-slate-800 sm:px-5">{children}</div>
    </details>
  )
}
