import { providerPresentation, type ProviderMode } from '@/lib/chat/presentation'

export function ProviderBanner({ provider, connection = '' }: { provider: ProviderMode; connection?: string }) {
  return <div data-testid="provider-banner" className="shrink-0 px-4 py-2 text-xs text-muted-foreground sm:px-6">
    {providerPresentation(provider).banner}
    {connection && <p role="status" className="mt-1">{connection}</p>}
  </div>
}
