// Pengu fork: an admin's traffic baskets next to its name (volumes are set in the admin dialog, features/admins/components/pengu-admin-baskets.tsx).
import { Progress } from '@/components/ui/progress'
import { cn } from '@/lib/utils'
import { fetcher } from '@/service/http'
import { formatBytes } from '@/utils/formatByte'
import { useQuery } from '@tanstack/react-query'
import { Layers } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

type Volume = { data_limit: number | null; used_traffic: number; remaining: number | null; blocked: boolean }
type MyBaskets = { basket_mode: boolean; shared: Volume | null; baskets: (Volume & { basket_id: number; name: string })[] }

export function useMyBaskets(enabled = true) {
  return useQuery({
    queryKey: ['traffic-baskets-me'],
    queryFn: () => fetcher<MyBaskets>('/api/pengu/baskets/me'),
    enabled,
    retry: false,
    staleTime: 60_000,
  })
}

/**
 * A row turns amber when little is left: under 10% of its volume AND under 200 GB. Both are
 * needed, since a volume's total also holds everything ever used (5 TB left of 107 TB is fine).
 */
const LOW_SHARE = 0.1
const LOW_BYTES = 200 * 1024 ** 3

type Row = { key: string; name: string; v: Volume; overall: boolean }

/** Every volume category the panel has (also those without a volume of their own), then the overall volume. */
function useRows(): Row[] | null {
  const { t } = useTranslation()
  const { data } = useMyBaskets()
  if (!data?.basket_mode) return null
  const rows: Row[] = data.baskets.map(b => ({ key: `b${b.basket_id}`, name: b.name, v: b, overall: false }))
  if (data.shared) rows.push({ key: 'shared', name: t('trafficBaskets.overall', { defaultValue: 'Overall volume' }), v: data.shared, overall: true })
  return rows
}

/**
 * ok: has volume; low: little left (see LOW_SHARE); out: this service is cut (its own volume and the overall
 * one are both used up); none: nothing of its own left, but it still works from the overall
 * volume (or, for the overall row, there simply is no overall volume).
 */
type Tone = 'ok' | 'low' | 'out' | 'none'

function toneOf(v: Volume, overall: boolean): Tone {
  if (v.data_limit == null) return 'ok'
  if (overall && v.data_limit <= 0) return 'none' // no overall volume at all is not an alarm
  if (v.blocked) return 'out'
  if (v.data_limit <= 0 || (v.remaining ?? 0) <= 0) return 'none'
  const left = v.remaining ?? 0
  return left / v.data_limit < LOW_SHARE && left < LOW_BYTES ? 'low' : 'ok'
}

const TONE_TEXT: Record<Tone, string> = {
  ok: 'text-foreground',
  low: 'text-amber-600 dark:text-amber-400',
  out: 'text-destructive',
  none: 'text-muted-foreground',
}
const TONE_BAR: Record<Tone, string> = {
  ok: 'bg-emerald-500',
  low: 'bg-amber-500',
  out: 'bg-destructive',
  none: 'bg-muted-foreground/40',
}

function VolumeRow({ row, compact = false }: { row: Row; compact?: boolean }) {
  const { t } = useTranslation()
  const { v, overall } = row
  const tone = toneOf(v, overall)
  const unlimited = v.data_limit == null
  const hasLimit = !unlimited && (v.data_limit ?? 0) > 0
  const share = hasLimit ? Math.max(0, Math.min(100, ((v.remaining ?? 0) / (v.data_limit as number)) * 100)) : 0

  // the size goes in its own left-to-right island, so «از 1.95 TB» keeps its order in Persian
  let note: ReactNode
  if (unlimited) note = t('trafficBaskets.unlimited', { defaultValue: 'Unlimited' })
  else if (tone === 'out' && overall) note = t('trafficBaskets.usedUp', { defaultValue: 'Used up' })
  else if (tone === 'out') note = t('trafficBaskets.cutOff', { defaultValue: 'Used up, this service is cut' })
  else if (overall && tone === 'none') note = t('trafficBaskets.noOverall', { defaultValue: 'No overall volume' })
  else if (tone === 'none') note = t('trafficBaskets.fromOverall', { defaultValue: 'Uses the overall volume' })
  else
    note = (
      <>
        {t('trafficBaskets.of', { defaultValue: 'of' })}{' '}
        <span dir="ltr" style={{ unicodeBidi: 'isolate' }}>
          {formatBytes(v.data_limit as number)}
        </span>
      </>
    )

  return (
    <div className={cn('flex flex-col', compact ? 'gap-1' : 'gap-1.5')}>
      <div className="flex items-baseline justify-between gap-2">
        <span className={cn('min-w-0 truncate font-medium', compact ? 'text-xs' : 'text-sm', tone === 'out' && 'text-destructive')}>{row.name}</span>
        <span dir="ltr" className={cn('shrink-0 font-bold tabular-nums', compact ? 'text-sm' : 'text-base', TONE_TEXT[tone])} style={{ unicodeBidi: 'isolate' }}>
          {unlimited ? '∞' : formatBytes(v.remaining ?? 0)}
        </span>
      </div>
      {!unlimited && <Progress dir="ltr" value={hasLimit ? share : tone === 'out' ? 100 : 0} className={cn('bg-muted', compact ? 'h-1.5' : 'h-2')} indicatorClassName={TONE_BAR[tone]} />}
      <span className={cn('text-[11px] leading-4', tone === 'out' ? 'text-destructive' : 'text-muted-foreground')}>{note}</span>
    </div>
  )
}

/** In the profile menu: the same volumes, a little smaller. */
export function BasketSummary() {
  const rows = useRows()
  if (!rows?.length) return null
  return (
    <div className="flex w-full flex-col gap-2.5 py-1">
      {rows.map(row => (
        <VolumeRow key={row.key} row={row} compact />
      ))}
    </div>
  )
}

/**
 * Always visible at the bottom of the sidebar for a reseller in basket mode: what is left of
 * every volume category the panel has, and of the overall volume.
 */
export function BasketRemaining() {
  const { t } = useTranslation()
  const rows = useRows()
  if (!rows?.length) return null
  return (
    <div className="bg-sidebar-accent/40 mx-2 mb-2 flex flex-col gap-3 rounded-lg border p-3">
      <span className="flex items-center gap-2 text-sm font-semibold">
        <span className="bg-primary/10 text-primary flex size-6 items-center justify-center rounded-md">
          <Layers className="size-3.5" />
        </span>
        {t('trafficBaskets.remaining', { defaultValue: 'Remaining volume' })}
      </span>
      {rows.map((row, i) => (
        <div key={row.key} className={cn(row.overall && i > 0 && 'border-t pt-3')}>
          <VolumeRow row={row} />
        </div>
      ))}
    </div>
  )
}
