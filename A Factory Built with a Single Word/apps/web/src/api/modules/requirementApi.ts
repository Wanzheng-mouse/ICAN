import { request } from '@/api/client';
import { apiUrl } from '@/utils/apiUrl';

export interface RequirementSource {
  kind: 'floorplan' | 'orders' | 'robot' | 'rules' | 'other';
  name: string;
  file_id?: string | null;
  project_id?: string | null;
  content?: string | null;
  content_preview?: string | null;
}

export interface RequirementVersion {
  id: string;
  project_id: string;
  version: number;
  generation_job_id?: string | null;
  requirement_text: string;
  profile: Record<string, unknown>;
  assumptions: string[];
  questions: string[];
  risks: string[];
  confidence: number;
  analysis_method: string;
  candidate_guidance: Array<Record<string, unknown>>;
  sources: Array<Record<string, unknown>>;
  parent_version_id?: string | null;
  change_summary: string;
  status: string;
  created_at: string;
  updated_at?: string | null;
  approved_at?: string | null;
}

export interface RequirementConflict {
  id: string;
  requirement_version_id: string;
  project_id: string;
  conflict_type: string;
  field_a: string;
  field_b: string;
  value_a: string;
  value_b: string;
  description: string;
  severity: string;
  resolved: boolean;
  resolution?: string | null;
  resolved_value?: string | null;
}

export interface BlueprintVersion {
  id: string;
  project_id: string;
  requirement_version_id: string;
  version: number;
  status: string;
  blueprint_hash: string;
  blueprint: Record<string, unknown>;
  validation?: { status: string; issues: Array<{ code: string; severity: string; message: string }> };
  created_at: string;
}

export async function analyzeRequirement(
  projectId: string,
  requirementText: string,
  sources: RequirementSource[],
): Promise<RequirementVersion> {
  return request({
    url: apiUrl(`/projects/${projectId}/requirements/analyze`),
    method: 'POST',
    data: { requirement_text: requirementText, sources },
  });
}

export async function listRequirements(projectId: string): Promise<RequirementVersion[]> {
  return request({ url: apiUrl(`/projects/${projectId}/requirements`) });
}

export async function getRequirement(projectId: string, versionId: string): Promise<RequirementVersion> {
  return request({ url: apiUrl(`/projects/${projectId}/requirements/${versionId}`) });
}

export async function confirmRequirement(
  projectId: string,
  versionId: string,
  confirmedFields: Record<string, unknown>,
): Promise<RequirementVersion> {
  return request({
    url: apiUrl(`/projects/${projectId}/requirements/${versionId}/confirm`),
    method: 'POST',
    data: { confirmed_fields: confirmedFields },
  });
}

export async function approveRequirement(projectId: string, versionId: string): Promise<RequirementVersion> {
  return request({
    url: apiUrl(`/projects/${projectId}/requirements/${versionId}/approve`),
    method: 'POST',
    data: {},
  });
}

export async function getRequirementConflicts(
  projectId: string,
  versionId: string,
): Promise<RequirementConflict[]> {
  return request({ url: apiUrl(`/projects/${projectId}/requirements/${versionId}/conflicts`) });
}

export async function generateBlueprint(
  projectId: string,
  requirementVersionId: string,
): Promise<BlueprintVersion> {
  return request({
    url: apiUrl(`/projects/${projectId}/blueprints/generate`),
    method: 'POST',
    data: { requirement_version_id: requirementVersionId },
  });
}

export async function validateBlueprint(blueprintId: string): Promise<BlueprintVersion> {
  return request({ url: apiUrl(`/blueprints/${blueprintId}/validate`), method: 'POST', data: {} });
}

export async function approveBlueprint(blueprintId: string): Promise<BlueprintVersion> {
  return request({ url: apiUrl(`/blueprints/${blueprintId}/approve`), method: 'POST', data: {} });
}

export async function compileBlueprint(blueprintId: string): Promise<{ scene_model: Record<string, unknown>; scene_hash: string }> {
  return request({ url: apiUrl(`/blueprints/${blueprintId}/compile`), method: 'POST', data: {} });
}

export async function applyBlueprintScene(
  blueprintId: string,
  name: string,
): Promise<{ scenario_id: string; scene_hash: string; components: number }> {
  return request({ url: apiUrl(`/blueprints/${blueprintId}/apply-scene`), method: 'POST', data: { name } });
}
