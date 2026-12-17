// Pengu fork: an admin's traffic baskets next to its name (volumes are set in the admin dialog, features/admins/components/pengu-admin-baskets.tsx).
import { Progress } from '@/components/ui/progress'
import { cn } from '@/lib/utils'
import { fetcher } from '@/service/http'
import { formatAdminVolume } from '@/utils/formatByte'
import { useQuery } from '@tanstack/react-query'
import { Layers } from 'lucide-react'
import type { ReactNode } from 'react'
import { Trans, useTranslation } from 'react-i18next'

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
 * ok: has volume; low: little left (see LOW_SHARE); out: this service is cut (its own volume and
 * the overall one are both used up); none: nothing of its own left, but it still works from the
 * overall volume (or, for the overall row, there simply is no overall volume).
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
  ok: 'bg-primary',
  low: 'bg-amber-500',
  out: 'bg-destructive',
  none: 'bg-muted-foreground/40',
}

/**
 * One volume on one line: its name, then «8,172 GB left of 93,000 GB» (or what is going on when there
 * is nothing to count), and a thin bar of how much of it is used (fuller = less left).
 */
function VolumeRow({ row }: { row: Row }) {
  const { t } = useTranslation()
  const { v, overall } = row
  const tone = toneOf(v, overall)
  const unlimited = v.data_limit == null
  const hasLimit = !unlimited && (v.data_limit ?? 0) > 0
  const limit = v.data_limit ?? 0
  const usedShare = hasLimit ? Math.max(0, Math.min(100, ((limit - (v.remaining ?? 0)) / limit) * 100)) : 0

  // A volume with a size always says «X left of Y», also when X is 0 (then in red if the service
  // is cut); only a volume without a size of its own says what is going on in words.
  let status: ReactNode
  if (unlimited) status = t('trafficBaskets.unlimited', { defaultValue: 'Unlimited' })
  else if (hasLimit)
    status = (
      <Trans
        i18nKey="trafficBaskets.leftOf"
        defaults="<l>{{left}}</l> left of <t>{{total}}</t>"
        values={{ left: formatAdminVolume(v.remaining ?? 0), total: formatAdminVolume(limit) }}
        // each size is its own left-to-right island, or «از 2,000 GB» comes out as «از GB 2,000» in Persian
        components={{ l: <bdi dir="ltr" className={cn('font-semibold', TONE_TEXT[tone])} />, t: <bdi dir="ltr" /> }}
      />
    )
  else if (tone === 'out') status = overall ? t('trafficBaskets.usedUp', { defaultValue: 'Used up' }) : t('trafficBaskets.cut', { defaultValue: 'Used up, cut off' })
  else if (overall) status = t('trafficBaskets.none', { defaultValue: 'None' })
  else status = t('trafficBaskets.fromOverall', { defaultValue: 'Uses the overall volume' })

  return (
    <div className="flex flex-col gap-1">
      <div className="flex flex-wrap items-baseline justify-between gap-x-2 text-xs">
        <span className={cn('shrink-0 font-medium', tone === 'out' && 'text-destructive')}>{row.name}</span>
        <span className={cn('ms-auto text-end', tone === 'out' ? 'text-destructive' : 'text-muted-foreground')}>{status}</span>
      </div>
      {hasLimit && <Progress dir="ltr" value={usedShare} className="bg-muted h-1" indicatorClassName={TONE_BAR[tone]} />}
    </div>
  )
}

/** In the profile menu: the same volumes. */
export function BasketSummary() {
  const rows = useRows()
  if (!rows?.length) return null
  return (
    <div className="flex w-full flex-col gap-2 py-0.5">
      {rows.map(row => (
        <VolumeRow key={row.key} row={row} />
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
    <div className="bg-sidebar-accent/40 mx-2 mb-1 flex flex-col gap-2 rounded-md border px-3 py-2">
      <span className="text-muted-foreground flex items-center gap-1.5 text-xs font-medium">
        <Layers className="size-3" />
        {t('trafficBaskets.remaining', { defaultValue: 'Remaining volume' })}
      </span>
      {rows.map((row, i) => (
        <div key={row.key} className={cn(row.overall && i > 0 && 'border-t pt-2')}>
          <VolumeRow row={row} />
        </div>
      ))}
    </div>
  )
}
