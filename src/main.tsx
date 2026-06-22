// Standalone dev entry — used only when running `npm run dev` directly.
// When loaded as a federated remote, apps/main-app.tsx is the entry point.
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import '@/i18n/config'
import '@/styles/index.css'
import { CloudRoutes } from './router/routes/cloud-routes'

const queryClient = new QueryClient()

createRoot(document.getElementById('root')!).render(
  <BrowserRouter basename="/flyview-cloud">
    <QueryClientProvider client={queryClient}>
      <CloudRoutes />
    </QueryClientProvider>
  </BrowserRouter>,
)
