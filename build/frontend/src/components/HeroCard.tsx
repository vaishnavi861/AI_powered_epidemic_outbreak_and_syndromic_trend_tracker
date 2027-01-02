// HeroCard — the shared header style for the tracker: one black
// rounded card on a white flowing background, an outlined pill label
// on the left, a big bold white title with one short line of plain
// text, and the red 3D virus image at the top-right corner, partly
// cropped by the card edge — as in the reference UI.
import { Badge } from './ui/badge'
import WaveBackground from './WaveBackground'

export default function HeroCard({
  eyebrow,
  pill,
  title,
  text,
  motif = true,
  className = '',
}: {
  eyebrow?: string
  pill: string
  title: string
  text?: string
  motif?: boolean
  className?: string
}) {
  return (
    <div className={`relative ${className}`}>
      {/* Flowing waves behind the card — faint, never busy. */}
      <WaveBackground className="pointer-events-none absolute -inset-x-2 -top-3 h-[calc(100%+24px)] w-[calc(100%+16px)] text-slate-400 dark:text-slate-500" />
      <div className="hero-card relative flex items-center gap-3 overflow-hidden rounded-2xl px-4 py-3.5 sm:gap-4 sm:px-5">
        <WaveBackground className="pointer-events-none absolute inset-0 h-full w-full text-white" />
        <div className="relative min-w-0 flex-1">
          {eyebrow && (
            <p className="mb-1.5 text-[11px] font-medium uppercase tracking-wider text-white/60">
              {eyebrow}
            </p>
          )}
          <Badge variant="outline" className="border-white/40 bg-white/10 text-white">
            {pill}
          </Badge>
          <h1 className="font-display mt-2 text-xl font-bold leading-tight text-white sm:text-2xl">{title}</h1>
          {text && <p className="mt-1 max-w-prose text-sm text-white/80">{text}</p>}
        </div>
        {motif && (
          <div className="relative shrink-0" aria-hidden="true">
            <img
              src="/virus-red.png"
              alt=""
              className="-mr-3 -mt-2 h-16 w-16 max-w-none object-contain sm:-mr-6 sm:-mt-4 sm:h-24 sm:w-24"
            />
          </div>
        )}
      </div>
    </div>
  )
}
