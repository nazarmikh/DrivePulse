import Link from 'next/link'
import { LogoMark } from '@/components/brand/logo'
import { GITHUB_URL } from './site-header'

export function SiteFooter() {
  return (
    <footer className="border-t border-border">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-5 py-10 text-sm text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-8">
        <div className="flex items-center gap-3">
          <LogoMark className="size-6" />
          <p>DrivePulse — an academic GenAI project. Historical demo data only.</p>
        </div>
        <nav aria-label="Footer" className="flex gap-6">
          <Link href="/docs" className="hover:text-foreground">
            Documentation
          </Link>
          <Link href="/docs#evaluation" className="hover:text-foreground">
            Evaluation
          </Link>
          <a href={GITHUB_URL} target="_blank" rel="noreferrer" className="hover:text-foreground">
            GitHub
          </a>
        </nav>
      </div>
    </footer>
  )
}
