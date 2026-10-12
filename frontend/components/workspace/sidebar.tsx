'use client'

import { BookOpen, ChevronsUpDown, LogOut, MessageSquare, Plus, Settings2 } from 'lucide-react'
import Link from 'next/link'
import { Logo } from '@/components/brand/logo'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { cn } from '@/lib/utils'
import { DEMO_CASES } from '@/lib/demo/cases'
import type { Conversation } from '@/lib/demo/types'

interface SidebarProps {
  conversations: Conversation[]
  activeId: string
  activeCaseId: string
  onSelectConversation: (id: string) => void
  onSelectCase: (caseId: string) => void
  onNew: () => void
}

export function Sidebar({
  conversations,
  activeId,
  activeCaseId,
  onSelectConversation,
  onSelectCase,
  onNew,
}: SidebarProps) {
  const recent = conversations.filter((c) => c.messages.length > 0)

  return (
    <nav aria-label="Workspace" className="flex h-full flex-col bg-stone/60">
      <div className="flex items-center px-4 pt-4 pb-3">
        <Logo />
      </div>
      <div className="px-3">
        <button
          type="button"
          onClick={onNew}
          className="flex w-full items-center gap-2 rounded-lg border border-border bg-card px-3 py-2 text-sm font-medium shadow-[0_1px_1px_rgba(48,55,68,0.04)] transition-colors hover:bg-white"
        >
          <Plus className="size-4" aria-hidden="true" />
          New conversation
        </button>
      </div>

      <div className="scrollbar-thin mt-5 flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto px-3 pb-4">
        <section className="flex flex-col gap-1">
          <h2 className="px-2 pb-1 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">
            Recent
          </h2>
          {recent.length === 0 ? (
            <p className="px-2 text-sm text-muted-foreground">No conversations yet.</p>
          ) : (
            <ul className="flex flex-col gap-0.5">
              {recent.map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    onClick={() => onSelectConversation(c.id)}
                    aria-current={c.id === activeId ? 'page' : undefined}
                    className={cn(
                      'flex w-full items-start gap-2.5 rounded-lg px-2 py-1.5 text-left text-sm transition-colors',
                      c.id === activeId ? 'bg-card text-foreground shadow-[0_1px_2px_rgba(48,55,68,0.06)]' : 'text-foreground/80 hover:bg-card/70',
                    )}
                  >
                    <MessageSquare className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate">{c.title}</span>
                      <span className="block text-xs text-muted-foreground">
                        {c.updatedLabel}
                        {c.id.startsWith('sample-') && ' · Sample'}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="flex flex-col gap-1">
          <h2 className="flex items-baseline justify-between px-2 pb-1 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">
            Demo cases
            <span className="font-mono normal-case tracking-normal">{DEMO_CASES.length}</span>
          </h2>
          <ul className="flex flex-col gap-0.5">
            {DEMO_CASES.map((dc) => (
              <li key={dc.id}>
                <button
                  type="button"
                  onClick={() => onSelectCase(dc.id)}
                  aria-pressed={dc.id === activeCaseId}
                  className={cn(
                    'flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-left text-sm transition-colors',
                    dc.id === activeCaseId ? 'bg-lavender text-foreground' : 'text-foreground/80 hover:bg-card/70',
                  )}
                >
                  <span
                    className={cn(
                      'size-1.5 shrink-0 rounded-full',
                      dc.status === 'alert'
                        ? 'bg-danger'
                        : dc.status === 'persistent'
                          ? 'bg-warning'
                          : dc.status === 'cleared'
                            ? 'bg-ok'
                            : 'bg-[#9aa1ad]',
                    )}
                    aria-hidden="true"
                  />
                  <span className="truncate">{dc.label}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <div className="flex flex-col gap-1 border-t border-border px-3 py-3">
        <Link
          href="/docs"
          className="flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm text-foreground/80 transition-colors hover:bg-card/70"
        >
          <BookOpen className="size-4 text-muted-foreground" aria-hidden="true" />
          Documentation
        </Link>
        <DropdownMenu>
          <DropdownMenuTrigger className="flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-left text-sm transition-colors hover:bg-card/70">
            <span className="flex size-7 items-center justify-center rounded-full bg-mist text-xs font-semibold" aria-hidden="true">
              AT
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate font-medium">Alex Tran</span>
              <span className="block truncate text-xs text-muted-foreground">Demo account</span>
            </span>
            <ChevronsUpDown className="size-3.5 text-muted-foreground" aria-hidden="true" />
          </DropdownMenuTrigger>
          <DropdownMenuContent side="top" align="start" className="w-56">
            <DropdownMenuGroup>
              <DropdownMenuLabel>alex.tran@example.com</DropdownMenuLabel>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuGroup>
              <DropdownMenuItem disabled>
                <Settings2 className="size-4" aria-hidden="true" />
                Preferences (not in prototype)
              </DropdownMenuItem>
              <DropdownMenuItem render={<Link href="/sign-in" />}>
                <LogOut className="size-4" aria-hidden="true" />
                Sign out
              </DropdownMenuItem>
            </DropdownMenuGroup>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </nav>
  )
}
