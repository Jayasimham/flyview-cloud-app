import { api } from './request'

export interface Finding {
  _id: string
  tenantId: string
  title: string
  severity: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW' | 'INFO'
  status: 'OPEN' | 'IN_PROGRESS' | 'RESOLVED' | 'ACCEPTED_RISK' | 'FALSE_POSITIVE'
  resourceType: string
  resourceId: string | null
  cloudProvider: 'AWS' | 'GCP' | 'AZURE' | 'OCI'
  region: string
  ruleId: string | null
  ruleTitle: string
  remediationSteps: string[]
  tags: string[]
  detectedAt: string
  resolvedAt: string | null
  acceptedRiskExpiresAt: string | null
  createdAt: string
  updatedAt: string
}

export interface Account {
  _id: string
  tenantId: string
  cloudProvider: 'AWS' | 'GCP' | 'AZURE' | 'OCI'
  accountId: string
  displayName: string
  status: 'ACTIVE' | 'INACTIVE' | 'PENDING' | 'ERROR'
  regions: string[]
  lastScannedAt: string | null
  scanEnabled: boolean
  createdAt: string
  updatedAt: string
}

export interface Identity {
  _id: string
  tenantId: string
  cloudProvider: 'AWS' | 'GCP' | 'AZURE' | 'OCI'
  identityType: 'USER' | 'SERVICE_ACCOUNT' | 'ROLE' | 'GROUP'
  displayName: string
  email: string | null
  isActive: boolean
  isMfaEnabled: boolean
  riskScore: number
  createdAt: string
  updatedAt: string
}

export interface AuditLog {
  _id: string
  tenantId: string
  action: string
  actorId: string
  actorPrincipalId: string | null
  actorIpAddress: string | null
  targetType: string
  targetId: string
  result: string
  metadata: Record<string, unknown>
  createdAt: string
}

export const cloudApi = {
  getFindings: () => api.get<Finding[]>('/v1/flyview/cloud/findings'),
  getAccounts: () => api.get<Account[]>('/v1/flyview/cloud/accounts'),
  getIdentities: () => api.get<Identity[]>('/v1/flyview/cloud/identities'),
  getAuditLog: () => api.get<AuditLog[]>('/v1/flyview/cloud/audit-log'),
}
