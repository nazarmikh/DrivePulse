import Link from 'next/link'
import { cn } from '@/lib/utils'

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className={cn('size-7', className)}
    >
      <rect width="32" height="32" rx="9" fill="#303744" />
      <circle cx="16" cy="16" r="9.25" stroke="#DEE6EC" strokeOpacity="0.55" strokeWidth="1.5" />
      <circle cx="16" cy="16" r="1.75" fill="#DEE6EC" />
      <path
        d="M5.5 16h5.25l2-4.25 3.25 8.5 2.25-6 1.5 1.75h6.75"
        stroke="#A9AFDA"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function Logo({
  href = '/',
  className,
}: {
  href?: string
  className?: string
}) {
  return (
    <Link
      href={href}
      className={cn(
        'inline-flex items-center gap-2.5 rounded-md text-foreground outline-offset-4',
        className,
      )}
      aria-label="DrivePulse home"
    >
      <LogoMark />
      <span className="text-[17px] font-semibold tracking-tight">
        Drive<span className="text-primary">Pulse</span>
      </span>
    </Link>
  )
}
