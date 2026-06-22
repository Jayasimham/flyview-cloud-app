import '@/i18n/config'
import '@/styles/index.css'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ErrorBoundary, type FallbackProps } from 'react-error-boundary'
import { CloudRoutes } from '@/router/routes/cloud-routes'

// Each remote needs its own QueryClient instance so its cache is isolated
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
})

function RemoteFallback({ error }: FallbackProps) {
  return (
    <div
      className="fc-flex fc-flex-col fc-items-center fc-justify-center fc-min-h-[40vh] fc-gap-4 fc-p-6"
      role="alert"
    >
      <p className="fc-text-sm fc-text-neutral-500 dark:fc-text-neutral-400 fc-text-center">
        FlyView Cloud failed to load.
        {error instanceof Error ? ` (${error.message})` : ''}
      </p>
      <button
        className="fc-text-sm fc-underline fc-text-primary"
        onClick={() => window.location.reload()}
      >
        Reload
      </button>
    </div>
  )
}

// This is the component the host mounts via Module Federation.
// React, react-dom, react-router, and i18next are shared singletons — we do NOT
// reinitialise them here. We just provide a QueryClient and our route tree.
export default function FlyviewCloudApp() {
  return (
    <ErrorBoundary FallbackComponent={RemoteFallback}>
      <QueryClientProvider client={queryClient}>
        <CloudRoutes />
      </QueryClientProvider>
    </ErrorBoundary>
  )
}
