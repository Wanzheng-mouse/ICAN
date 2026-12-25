import { request } from '@/api/client';
import { apiUrl } from '@/utils/apiUrl';
import type {
  GenerationCandidatesRead,
  RequirementAnalyzeCreate,
  RequirementAnalysisRead,
  ScenarioRead,
} from '@/api/dtos/backend';

const AGNES_ANALYSIS_TIMEOUT_MS = 5 * 60 * 1000;

export function analyzeRequirement(payload: RequirementAnalyzeCreate): Promise<RequirementAnalysisRead> {
  return request({
    url: apiUrl('/generation/analyze'),
    method: 'POST',
    data: payload,
    timeout: AGNES_ANALYSIS_TIMEOUT_MS,
  });
}

export interface GenerationJobStatus {
  job_id: string;
  status: string;
  stage?: string;
  error?: string;
}

export function startRequirementAnalysis(payload: RequirementAnalyzeCreate): Promise<GenerationJobStatus> {
  return request({ url: apiUrl('/generation/analyze-async'), method: 'POST', data: payload });
}

export function getRequirementAnalysisJob(jobId: string): Promise<RequirementAnalysisRead | GenerationJobStatus> {
  return request({ url: apiUrl(`/generation/${jobId}`), method: 'GET' });
}

export function waitForRequirementAnalysis(
  jobId: string,
  onProgress?: (status: GenerationJobStatus) => void,
): Promise<RequirementAnalysisRead> {
  // Poll the durable backend job directly. This avoids a speculative SSE
  // request returning 404 when a reverse proxy does not expose event streams.
  return pollRequirementAnalysis(jobId, onProgress);
}

async function pollRequirementAnalysis(jobId: string, onProgress?: (status: GenerationJobStatus) => void): Promise<RequirementAnalysisRead> {
  const deadline = Date.now() + AGNES_ANALYSIS_TIMEOUT_MS;
  for (let attempt = 0; Date.now() < deadline; attempt += 1) {
    // Exponential backoff: 2s → 3s → 4.5s → 6.75s → 10s (cap), every 5 attempts
    const delay = Math.min(2000 * Math.pow(1.5, Math.floor(attempt / 5)), 10000);
    await new Promise<void>((resolve) => window.setTimeout(resolve, delay));
    const current = await getRequirementAnalysisJob(jobId);
    onProgress?.(current as GenerationJobStatus);
    if (current.status === 'failed') throw new Error(('error' in current && current.error) || 'AI 分析失败');
    if (current.status === 'analyzed' && 'profile' in current) return current as RequirementAnalysisRead;
  }
  throw new Error('AI 分析超过 5 分钟，请稍后重试');
}

export interface GenerationCandidatesPayload {
  job_id: string;
  profile?: Record<string, unknown>;
  assumptions?: string[];
  questions?: Record<string, string>;
}

export function generatePlanCandidates(payload: string | GenerationCandidatesPayload): Promise<GenerationCandidatesRead> {
  const isJobId = typeof payload === 'string';
  return request({
    url: apiUrl(`/generation/${isJobId ? payload : (payload as GenerationCandidatesPayload).job_id}/candidates`),
    method: 'POST',
    data: isJobId ? undefined : payload,
  });
}

export function applyGenerationCandidate(jobId: string, candidateId: string, projectId: string, name?: string): Promise<ScenarioRead> {
  return request({
    url: apiUrl(`/generation/${jobId}/candidates/${candidateId}/apply`),
    method: 'POST',
    data: { project_id: projectId, name },
  });
}
