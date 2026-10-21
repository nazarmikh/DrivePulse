'use client'

import { Menu } from 'lucide-react'
import Link from 'next/link'
import { useState } from 'react'
import { Logo } from '@/components/brand/logo'
import { Sheet, SheetContent, SheetTitle, SheetDescription } from '@/components/ui/sheet'

import { GITHUB_URL } from '@/lib/site'

const NAV = [
  { href: '/#how-it-works', label: 'How it works' },
  { href: '/docs', label: 'Documentation' },
  { href: GITHUB_URL, label: 'GitHub', external: true },
]

export function SiteHeader() {
  const [open, setOpen] = useState(false)

  return (
    <header className="sticky top-0 z-40 border-b border-transparent bg-background/85 backdrop-blur-md supports-backdrop-filter:bg-background/75">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-6 px-5 sm:px-8">
        <Logo />
        <nav aria-label="Main" className="hidden items-center gap-8 md:flex">
          {NAV.map((n) =>
            n.external ? (
              <a
                key={n.href}
                href={n.href}
                target="_blank"
                rel="noreferrer"
                className="text-sm text-muted-foreground transition-colors hover:text-foreground"
              >
                {n.label}
              </a>
            ) : (
              <Link key={n.href} href={n.href} className="text-sm text-muted-foreground transition-colors hover:text-foreground">
                {n.label}
              </Link>
            ),
          )}
          <Link href="/workspace" className="rounded-lg border border-border bg-card px-3.5 py-1.5 text-sm font-medium transition-colors hover:border-foreground/20">Open workspace</Link>
        </nav>
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Open menu"
          aria-haspopup="dialog"
          aria-expanded={open}
          className="rounded-md p-2 text-muted-foreground hover:bg-stone hover:text-foreground md:hidden"
        >
          <Menu className="size-5" aria-hidden="true" />
        </button>
      </div>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="right" className="w-72 bg-background p-6 pt-14">
          <SheetTitle className="sr-only">Menu</SheetTitle><SheetDescription className="sr-only">Navigate the local demo and its documentation.</SheetDescription>
          <nav aria-label="Mobile" className="flex flex-col gap-1">
            {NAV.map((n) => (
              <a
                key={n.href}
                href={n.href}
                onClick={() => setOpen(false)}
                {...(n.external ? { target: '_blank', rel: 'noreferrer' } : {})}
                className="rounded-md px-2 py-2.5 text-[15px] hover:bg-stone"
              >
                {n.label}
              </a>
            ))}
            <Link href="/workspace" onClick={() => setOpen(false)} className="mt-4 rounded-lg bg-primary px-3 py-2.5 text-center text-[15px] font-medium text-primary-foreground">Open workspace</Link>
          </nav>
        </SheetContent>
      </Sheet>
    </header>
  )
}
