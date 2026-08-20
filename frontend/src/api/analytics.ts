import { apiRequest } from './client';
import type { components } from './schema';

export type PlanStatus = components['schemas']['PlanStatusOut'];
export type StudyPlan = components['schemas']['StudyPlanOut'];
export type StudyPlanUpdate = components['schemas']['StudyPlanUpdate'];
export type Metrics = components['schemas']['MetricsOut'];
export type MotivationCard = components['schemas']['MotivationCardOut'];
export type WeakWord = components['schemas']['WeakWordOut'];
export type ConfusionPair = components['schemas']['ConfusionPairOut'];
export type DailyActivity = components['schemas']['DailyActivityOut'];
export type GroupCompletion = components['schemas']['GroupCompletionOut'];

export function fetchPlanStatus(signal?: AbortSignal): Promise<PlanStatus> {
  return apiRequest<PlanStatus>('/analytics/plan', { signal });
}

export function fetchPlanSettings(signal?: AbortSignal): Promise<StudyPlan> {
  return apiRequest<StudyPlan>('/analytics/plan/settings', { signal });
}

export function updatePlanSettings(body: StudyPlanUpdate): Promise<StudyPlan> {
  return apiRequest<StudyPlan>('/analytics/plan/settings', { method: 'PUT', body });
}

export function fetchMetrics(signal?: AbortSignal): Promise<Metrics> {
  return apiRequest<Metrics>('/analytics/metrics', { signal });
}

export function fetchMotivation(signal?: AbortSignal): Promise<MotivationCard[]> {
  return apiRequest<MotivationCard[]>('/analytics/motivation', { signal });
}
