import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router'
import { useTranslation } from 'react-i18next'
import { CLOUD_NS } from '@/i18n/config'

const FindingsPage = lazy(() => import('@/pages/Findings'))
const AccountsPage = lazy(() => import('@/pages/Accounts'))

function PageLoader() {
  return (
    <div className="fc-flex fc-items-center fc-justify-center fc-min-h-[40vh]">
      <div className="fc-w-8 fc-h-8 fc-border-2 fc-border-primary fc-border-t-transparent fc-rounded-full fc-animate-spin" />
    </div>
  )
}

function IdentitiesPlaceholder() {
  const { t } = useTranslation(CLOUD_NS)
  return (
    <div className="fc-p-6 fc-text-center fc-py-16 fc-text-neutral-500 dark:fc-text-neutral-400">
      <p className="fc-font-medium fc-text-neutral-900 dark:fc-text-neutral-100">
        {t('identities.title')}
      </p>
      <p className="fc-text-sm fc-mt-1">{t('identities.subtitle')}</p>
    </div>
  )
}

function AuditLogPlaceholder() {
  const { t } = useTranslation(CLOUD_NS)
  return (
    <div className="fc-p-6 fc-text-center fc-py-16 fc-text-neutral-500 dark:fc-text-neutral-400">
      <p className="fc-font-medium fc-text-neutral-900 dark:fc-text-neutral-100">
        {t('auditLog.title')}
      </p>
      <p className="fc-text-sm fc-mt-1">{t('auditLog.subtitle')}</p>
    </div>
  )
}

export function CloudRoutes() {
  return (
    <Routes>
      <Route index element={<Navigate to="findings" replace />} />
      <Route
        path="findings"
        element={
          <Suspense fallback={<PageLoader />}>
            <FindingsPage />
          </Suspense>
        }
      />
      <Route
        path="accounts"
        element={
          <Suspense fallback={<PageLoader />}>
            <AccountsPage />
          </Suspense>
        }
      />
      <Route path="identities" element={<IdentitiesPlaceholder />} />
      <Route path="audit-log" element={<AuditLogPlaceholder />} />
      <Route path="*" element={<Navigate to="findings" replace />} />
    </Routes>
  )
}
