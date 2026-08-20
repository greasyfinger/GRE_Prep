import { apiRequest } from './client';

export interface VersionInfo {
  name: string;
  version: string;
  environment: string;
}

export interface HealthInfo {
  status: string;
}

export function fetchVersion(signal?: AbortSignal): Promise<VersionInfo> {
  return apiRequest<VersionInfo>('/version', { signal });
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthInfo> {
  return apiRequest<HealthInfo>('/health', { signal });
}
