import { federation } from '@module-federation/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'
import tsconfigPaths from 'vite-tsconfig-paths'
import { dependencies } from './package.json'
import { APP_REMOTE_NAME } from './src/utils/config'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const port = env.VITE_APP_PORT ? Number(env.VITE_APP_PORT) : 9001
  const hostUrl = env.VITE_MAIN_APP_URL || 'http://localhost:9000'

  return {
    plugins: [
      react(),
      tsconfigPaths(),
      federation({
        name: APP_REMOTE_NAME,
        filename: 'remoteEntry.js',
        dts: false,
        remotes: {
          flyviewHostApp: {
            type: 'module',
            name: 'flyviewHostApp',
            entry: `${hostUrl}/remoteEntry.js`,
            entryGlobalName: 'flyviewHostApp',
            shareScope: 'default',
          },
        },
        exposes: {
          './main-app': './src/apps/main-app.tsx',
        },
        shared: {
          react: {
            requiredVersion: dependencies.react,
            singleton: true,
          },
          'react/jsx-runtime': {
            requiredVersion: dependencies.react,
            singleton: true,
          },
          'react-dom': {
            requiredVersion: dependencies['react-dom'],
            singleton: true,
          },
          'react-router': {
            requiredVersion: dependencies['react-router'],
            singleton: true,
          },
          '@tanstack/react-query': {
            requiredVersion: dependencies['@tanstack/react-query'],
            singleton: true,
          },
          i18next: {
            requiredVersion: dependencies.i18next,
            singleton: true,
          },
          'react-i18next': {
            requiredVersion: dependencies['react-i18next'],
            singleton: true,
          },
        },
        shareStrategy: 'loaded-first',
      }),
    ],
    server: {
      port,
      open: false,
      hmr: { overlay: true },
      host: true,
      cors: {
        origin: [hostUrl],
        methods: ['GET'],
      },
    },
    preview: { port },
    build: {
      target: 'esnext',
      minify: false,
      sourcemap: false,
      rollupOptions: {
        output: { format: 'es' },
      },
    },
    optimizeDeps: {
      include: ['react', 'react-dom', 'react-router', 'axios', 'zustand'],
    },
  }
})
