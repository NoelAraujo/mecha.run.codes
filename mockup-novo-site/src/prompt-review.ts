import { api } from './real-data';

export interface PromptReviewSettings {
  enabled: boolean;
  patterns: string[];
}

export interface PromptReviewResult {
  alerts: { scope: 'source'; rule: 'literal'; matches: number }[];
  partial: boolean;
}

const exercisePath = (id: number): string => `/exercises/${id}/teaching/prompt-review`;

export async function getPromptReview(id: number): Promise<PromptReviewSettings> {
  return await api(exercisePath(id)) as PromptReviewSettings;
}

export async function savePromptReview(id: number, settings: PromptReviewSettings): Promise<void> {
  await api(exercisePath(id), { method: 'PUT', body: JSON.stringify(settings) });
}

export async function reviewSubmission(id: number): Promise<PromptReviewResult> {
  return await api(`/submissions/${id}/teaching/prompt-review`) as PromptReviewResult;
}
