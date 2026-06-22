import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { cloudApi, type Account } from '@/utils/api/cloud.api'
import { QUERY_KEYS } from '@/utils/constants/query-keys'
import { CLOUD_NS } from '@/i18n/config'
import { cn } from '@/lib/utils'

const STATUS_COLOR: Record<Account['status'], string> = {
  ACTIVE: 'fc-bg-green-50 fc-text-green-700 dark:fc-bg-green-900/30 dark:fc-text-green-400',
  INACTIVE: 'fc-bg-neutral-100 fc-text-neutral-600 dark:fc-bg-neutral-700 dark:fc-text-neutral-400',
  PENDING: 'fc-bg-yellow-50 fc-text-yellow-700 dark:fc-bg-yellow-900/30 dark:fc-text-yellow-400',
  ERROR: 'fc-bg-red-50 fc-text-red-700 dark:fc-bg-red-900/30 dark:fc-text-red-400',
}

const PROVIDER_ICON: Record<Account['cloudProvider'], string> = {
  AWS: '🟠',
  GCP: '🔵',
  AZURE: '🔷',
  OCI: '🔴',
}

function AccountsSkeleton() {
  return (
    <div className="fc-grid fc-grid-cols-1 md:fc-grid-cols-2 lg:fc-grid-cols-3 fc-gap-4 fc-animate-pulse">
      {Array.from({ length: 3 }).map((_, i) => (
        <div
          key={i}
          className="fc-h-40 fc-rounded-xl fc-bg-neutral-200 dark:fc-bg-neutral-700"
        />
      ))}
    </div>
  )
}

function Badge({ label, className }: { label: string; className: string }) {
  return (
    <span
      className={cn(
        'fc-inline-flex fc-items-center fc-px-2 fc-py-0.5 fc-rounded fc-text-xs fc-font-medium',
        className,
      )}
    >
      {label}
    </span>
  )
}

export default function AccountsPage() {
  const { t } = useTranslation(CLOUD_NS)

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: [QUERY_KEYS.CLOUD.ACCOUNTS],
    queryFn: async () => {
      const res = await cloudApi.getAccounts()
      return res.data
    },
    staleTime: 6 * 60 * 60 * 1000,
  })

  return (
    <div className="fc-p-6">
      <div className="fc-mb-6">
        <h1 className="fc-text-2xl fc-font-semibold fc-text-neutral-900 dark:fc-text-neutral-100">
          {t('accounts.title')}
        </h1>
        <p className="fc-mt-1 fc-text-sm fc-text-neutral-500 dark:fc-text-neutral-400">
          {t('accounts.subtitle')}
        </p>
      </div>

      {isLoading && <AccountsSkeleton />}

      {isError && (
        <div
          className="fc-flex fc-flex-col fc-items-center fc-py-16 fc-gap-4"
          role="alert"
        >
          <p className="fc-text-neutral-600 dark:fc-text-neutral-400">
            {t('common.error')}
          </p>
          <button
            onClick={() => refetch()}
            className="fc-text-sm fc-text-primary fc-underline"
          >
            {t('common.retry')}
          </button>
        </div>
      )}

      {!isLoading && !isError && data?.length === 0 && (
        <div className="fc-flex fc-flex-col fc-items-center fc-py-16 fc-text-center">
          <p className="fc-text-neutral-900 dark:fc-text-neutral-100 fc-font-medium">
            {t('accounts.empty')}
          </p>
          <p className="fc-text-sm fc-text-neutral-500 dark:fc-text-neutral-400 fc-mt-1">
            {t('accounts.emptyDescription')}
          </p>
        </div>
      )}

      {!isLoading && !isError && data && data.length > 0 && (
        <div className="fc-grid fc-grid-cols-1 md:fc-grid-cols-2 lg:fc-grid-cols-3 fc-gap-4">
          {data.map((account) => (
            <div
              key={account._id}
              className="fc-rounded-xl fc-border fc-border-neutral-200 dark:fc-border-neutral-700 fc-bg-white dark:fc-bg-neutral-900 fc-p-5 fc-flex fc-flex-col fc-gap-3"
            >
              <div className="fc-flex fc-items-center fc-justify-between">
                <div className="fc-flex fc-items-center fc-gap-2">
                  <span className="fc-text-xl" aria-hidden="true">
                    {PROVIDER_ICON[account.cloudProvider]}
                  </span>
                  <span className="fc-font-medium fc-text-neutral-900 dark:fc-text-neutral-100">
                    {account.displayName}
                  </span>
                </div>
                <Badge
                  label={t(`status.${account.status}`)}
                  className={STATUS_COLOR[account.status]}
                />
              </div>

              <div className="fc-space-y-1 fc-text-sm">
                <div className="fc-flex fc-justify-between">
                  <span className="fc-text-neutral-500 dark:fc-text-neutral-400">
                    {t('accounts.columns.accountId')}
                  </span>
                  <span className="fc-text-neutral-900 dark:fc-text-neutral-100 fc-font-mono">
                    {account.accountId}
                  </span>
                </div>
                <div className="fc-flex fc-justify-between">
                  <span className="fc-text-neutral-500 dark:fc-text-neutral-400">
                    {t('accounts.columns.provider')}
                  </span>
                  <span className="fc-text-neutral-900 dark:fc-text-neutral-100">
                    {account.cloudProvider}
                  </span>
                </div>
                <div className="fc-flex fc-justify-between">
                  <span className="fc-text-neutral-500 dark:fc-text-neutral-400">
                    {t('accounts.columns.regions')}
                  </span>
                  <span className="fc-text-neutral-900 dark:fc-text-neutral-100">
                    {account.regions.length > 0 ? account.regions.join(', ') : '—'}
                  </span>
                </div>
                <div className="fc-flex fc-justify-between">
                  <span className="fc-text-neutral-500 dark:fc-text-neutral-400">
                    {t('accounts.columns.lastScanned')}
                  </span>
                  <span className="fc-text-neutral-900 dark:fc-text-neutral-100">
                    {account.lastScannedAt
                      ? new Date(account.lastScannedAt).toLocaleDateString()
                      : t('common.never')}
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
