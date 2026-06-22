interface ComingSoonProps {
  title: string
  subtitle?: string
}

export default function ComingSoon({ title, subtitle }: ComingSoonProps) {
  return (
    <div className="fc-flex fc-flex-col fc-items-center fc-justify-center fc-min-h-[60vh] fc-p-6 fc-text-center">
      <div className="fc-w-16 fc-h-16 fc-rounded-full fc-bg-primary/10 dark:fc-bg-primary/20 fc-flex fc-items-center fc-justify-center fc-mb-4">
        <svg
          className="fc-w-8 fc-h-8 fc-text-primary"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={1.5}
            d="M12 6v6l4 2m6-2a10 10 0 11-20 0 10 10 0 0120 0z"
          />
        </svg>
      </div>
      <h2 className="fc-text-xl fc-font-semibold fc-text-neutral-900 dark:fc-text-neutral-100">
        {title}
      </h2>
      {subtitle && (
        <p className="fc-mt-2 fc-text-sm fc-text-neutral-500 dark:fc-text-neutral-400 fc-max-w-sm">
          {subtitle}
        </p>
      )}
      <p className="fc-mt-3 fc-text-xs fc-text-neutral-400 dark:fc-text-neutral-500">
        Coming soon
      </p>
    </div>
  )
}
