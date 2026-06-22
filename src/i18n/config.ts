import i18next from 'i18next'
import LanguageDetector from 'i18next-browser-languagedetector'
import { initReactI18next } from 'react-i18next'

import enUS from './locales/en-US/translation.json'
import viVN from './locales/vi-VN/translation.json'
import arSA from './locales/ar-SA/translation.json'

const CLOUD_NS = 'flyviewCloud'

export const ensureCloudBundles = () => {
  if (!i18next.hasResourceBundle('en-US', CLOUD_NS)) {
    i18next.addResourceBundle('en-US', CLOUD_NS, enUS, true, true)
  }
  if (!i18next.hasResourceBundle('vi-VN', CLOUD_NS)) {
    i18next.addResourceBundle('vi-VN', CLOUD_NS, viVN, true, true)
  }
  if (!i18next.hasResourceBundle('ar-SA', CLOUD_NS)) {
    i18next.addResourceBundle('ar-SA', CLOUD_NS, arSA, true, true)
  }
}

// When loaded as a federated remote, i18next is the shared singleton from the host.
// We just add our namespace to it — no need to re-init.
if (i18next.isInitialized) {
  ensureCloudBundles()
} else {
  i18next
    .use(LanguageDetector)
    .use(initReactI18next)
    .init({
      resources: {
        'en-US': { [CLOUD_NS]: enUS },
        'vi-VN': { [CLOUD_NS]: viVN },
        'ar-SA': { [CLOUD_NS]: arSA },
      },
      lng: 'en-US',
      fallbackLng: 'en-US',
      ns: [CLOUD_NS],
      defaultNS: CLOUD_NS,
      interpolation: { escapeValue: false },
    })
}

export { i18next as default, CLOUD_NS }
