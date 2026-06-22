import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { cloudApi, type Finding } from '@/utils/api/cloud.api'
import { QUERY_KEYS } from '@/utils/constants/query-keys'
import { CLOUD_NS } from '@/i18n/config'
import { cn } from '@/lib/utils'

const SEVERITY_COLOR: Record<Finding['severity'], string> = {
  CRITICAL: 'fc-bg-red-100 fc-text-red-700 dark:fc-bg-red-900/30 dark:fc-text-red-400',
  HIGH: 'fc-bg-orange-100 fc-text-orange-700 dark:fc-bg-orange-900/30 dark:fc-text-orange-400',
  MEDIUM: 'fc-bg-yellow-100 fc-text-yellow-700 dark:fc-bg-yellow-900/30 dark:fc-text-yellow-400',
  LOW: 'fc-bg-blue-100 fc-text-blue-700 dark:fc-bg-blue-900/30 dark:fc-text-blue-400',
  INFO: 'fc-bg-neutral-100 fc-text-neutral-600 dark:fc-bg-neutral-700 dark:fc-text-neutral-300',
}

const STATUS_COLOR: Record<Finding['status'], string> = {
  OPEN: 'fc-bg-red-50 fc-text-red-600 dark:fc-bg-red-900/20 dark:fc-text-red-400',
  IN_PROGRESS: 'fc-bg-blue-50 fc-text-blue-600 dark:fc-bg-blue-900/20 dark:fc-text-blue-400',
  RESOLVED: 'fc-bg-green-50 fc-text-green-600 dark:fc-bg-green-900/20 dark:fc-text-green-400',
  ACCEPTED_RISK: 'fc-bg-yellow-50 fc-text-yellow-600 dark:fc-bg-yellow-900/20 dark:fc-text-yellow-400',
  FALSE_POSITIVE: 'fc-bg-neutral-50 fc-text-neutral-500 dark:fc-bg-neutral-800 dark:fc-text-neutral-400',
}

function FindingsSkeleton() {
  return (
    <div className="fc-animate-pulse fc-space-y-3">
      {Array.from({ length: 5 }).map((_, i) => (
        <div
          key={i}
          className="fc-h-14 fc-rounded-lg fc-bg-neutral-200 dark:fc-bg-neutral-700"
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

export default function FindingsPage() {
  const { t } = useTranslation(CLOUD_NS)

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: [QUERY_KEYS.CLOUD.FINDINGS],
    queryFn: async () => {
      const res = await cloudApi.getFindings()
      return res.data
    },
    staleTime: 30_000,
  })

  return (
    <div className="fc-p-6">
      <div className="fc-mb-6">
        <h1 className="fc-text-2xl fc-font-semibold fc-text-neutral-900 dark:fc-text-neutral-100">
          {t('findings.title')}
        </h1>
        <p className="fc-mt-1 fc-text-sm fc-text-neutral-500 dark:fc-text-neutral-400">
          {t('findings.subtitle')}
        </p>
      </div>

      {isLoading && <FindingsSkeleton />}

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
          <div className="fc-w-12 fc-h-12 fc-rounded-full fc-bg-green-100 dark:fc-bg-green-900/30 fc-flex fc-items-center fc-justify-center fc-mb-4">
            <svg
              className="fc-w-6 fc-h-6 fc-text-green-600 dark:fc-text-green-400"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
            </svg>
          </div>
          <p className="fc-text-neutral-900 dark:fc-text-neutral-100 fc-font-medium">
            {t('findings.empty')}
          </p>
          <p className="fc-text-sm fc-text-neutral-500 dark:fc-text-neutral-400 fc-mt-1">
            {t('findings.emptyDescription')}
          </p>
        </div>
      )}

      {!isLoading && !isError && data && data.length > 0 && (
        <div className="fc-rounded-xl fc-border fc-border-neutral-200 dark:fc-border-neutral-700 fc-overflow-hidden">
          <div className="fc-overflow-x-auto">
            <table className="fc-w-full fc-text-sm">
              <thead>
                <tr className="fc-bg-neutral-50 dark:fc-bg-neutral-800/60 fc-border-b fc-border-neutral-200 dark:fc-border-neutral-700">
                  {(['title', 'severity', 'status', 'provider', 'region', 'detectedAt'] as const).map(
                    (col) => (
                      <th
                        key={col}
                        className="fc-px-4 fc-py-3 fc-text-left fc-text-xs fc-font-medium fc-text-neutral-500 dark:fc-text-neutral-400 fc-uppercase fc-tracking-wide"
                      >
                        {t(`findings.columns.${col}`)}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody className="fc-divide-y fc-divide-neutral-100 dark:fc-divide-neutral-700/70">
                {data.map((finding) => (
                  <tr
                    key={finding._id}
                    className="fc-bg-white dark:fc-bg-neutral-900 hover:fc-bg-neutral-50 dark:hover:fc-bg-neutral-800/40 fc-transition-colors"
                  >
                    <td className="fc-px-4 fc-py-3">
                      <p className="fc-font-medium fc-text-neutral-900 dark:fc-text-neutral-100 fc-line-clamp-1">
                        {finding.title}
                      </p>
                      <p className="fc-text-xs fc-text-neutral-500 dark:fc-text-neutral-400 fc-mt-0.5">
                        {finding.resourceType}
                      </p>
                    </td>
                    <td className="fc-px-4 fc-py-3">
                      <Badge
                        label={t(`severity.${finding.severity}`)}
                        className={SEVERITY_COLOR[finding.severity]}
                      />
                    </td>
                    <td className="fc-px-4 fc-py-3">
                      <Badge
                        label={t(`status.${finding.status}`)}
                        className={STATUS_COLOR[finding.status]}
                      />
                    </td>
                    <td className="fc-px-4 fc-py-3 fc-text-neutral-700 dark:fc-text-neutral-300">
                      {finding.cloudProvider}
                    </td>
                    <td className="fc-px-4 fc-py-3 fc-text-neutral-700 dark:fc-text-neutral-300">
                      {finding.region}
                    </td>
                    <td className="fc-px-4 fc-py-3 fc-text-neutral-500 dark:fc-text-neutral-400 fc-whitespace-nowrap">
                      {new Date(finding.detectedAt).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
