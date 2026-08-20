import { apiRequest } from './client';
import type { components } from './schema';

export type VersionInfo = components['schemas']['VersionResponse'];
export type HealthInfo = components['schemas']['HealthResponse'];
export type ReadinessInfo = components['schemas']['ReadinessResponse'];

export function fetchVersion(signal?: AbortSignal): Promise<VersionInfo> {
  return apiRequest<VersionInfo>('/version', { signal });
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthInfo> {
  return apiRequest<HealthInfo>('/health', { signal });
}

export function fetchReadiness(signal?: AbortSignal): Promise<ReadinessInfo> {
  return apiRequest<ReadinessInfo>('/ready', { signal });
}
