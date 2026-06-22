export const QUERY_KEYS = {
  CLOUD: {
    FINDINGS: 'cloud.findings',
    FINDINGS_DETAIL: (id: string) => ['cloud.findings.detail', id] as const,
    ACCOUNTS: 'cloud.accounts',
    ACCOUNTS_DETAIL: (id: string) => ['cloud.accounts.detail', id] as const,
    IDENTITIES: 'cloud.identities',
    AUDIT_LOG: 'cloud.auditLog',
  },
} as const
