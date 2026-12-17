import { statusColors } from '@/constants/UserSettings'
import { cn } from '@/lib/utils'
import { formatBytes } from '@/utils/formatByte'
import { useTranslation } from 'react-i18next'
import { Progress } from '@/components/ui/progress'
import useDirDetection from '@/hooks/use-dir-detection'

type UsageSliderProps = {
  used: number
  total: number | null | undefined
  totalUsedTraffic: number | undefined
  status: string
  isMobile?: boolean
  formatVolume?: (bytes: number) => string
  zeroIsUnlimited?: boolean
  showMobileQuota?: boolean
}

const UsageSliderCompact: React.FC<UsageSliderProps> = ({
  used,
  total = 0,
  status,
  totalUsedTraffic,
  isMobile,
  formatVolume = formatBytes,
  zeroIsUnlimited = true,
  showMobileQuota = false,
}) => {
  const isUnlimited = total === null || (zeroIsUnlimited && total === 0)
  const progressValue = isUnlimited ? 100 : total === 0 ? 0 : (used / total) * 100
  const color = statusColors[status]?.sliderColor
  const { t } = useTranslation()
  const isRTL = useDirDetection() === 'rtl'
  return (
    <div className={cn('text-muted-foreground flex w-full flex-col justify-between gap-y-1 text-left text-xs font-medium', isRTL ? 'md:text-end' : 'md:text-start')}>
      <Progress indicatorClassName={color} value={progressValue} className={cn(isMobile ? 'block' : 'hidden md:block')} />
      <div className="flex w-full flex-wrap items-center justify-between gap-y-1">
        <span className={cn(isMobile && !showMobileQuota ? 'hidden' : 'w-full', 'leading-tight')} dir="ltr">
          {formatVolume(used)} / {isUnlimited ? <span className="font-system-ui">∞</span> : formatVolume(total)}
        </span>
        <div className={cn(isMobile ? 'block' : 'hidden md:block', 'leading-tight')}>
          <span>{t('usersTable.total')}:</span> <span dir="ltr">{formatVolume(totalUsedTraffic || 0)}</span>
        </div>
      </div>
    </div>
  )
}
export default UsageSliderCompact
