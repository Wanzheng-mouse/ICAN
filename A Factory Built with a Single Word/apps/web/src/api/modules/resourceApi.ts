/**
 * 资源中心 API
 */

import { useMutation, useQuery, useQueryClient, type UseMutationResult, type UseQueryResult } from '@tanstack/react-query';
import { request } from '@/api/client';
import { apiUrl } from '@/utils/apiUrl';
import type { FeaturedCase, HotResource, LearningPathStep, ResourceCategory, SceneTemplate } from '@ican/contracts';
import type { ScenarioData } from '@/api/dtos/backend';

export interface ResourceTemplateCreate {
  title: string;
  description: string;
  category: string;
  cover: string;
  industry: string;
  difficulty: 'easy' | 'medium' | 'hard';
  scenario: ScenarioData;
}

export interface TemplateEventInput {
  templateId: string;
  eventType: 'view' | 'preview' | 'apply' | 'download' | 'favorite';
  projectId?: string | null;
}

export async function getFeaturedCases(): Promise<FeaturedCase[]> {
  return request({ url: apiUrl('/resource/featured-cases') });
}
export async function getHotResources(): Promise<HotResource[]> {
  return request({ url: apiUrl('/resource/hot-resources') });
}
export async function getLearningPath(): Promise<LearningPathStep[]> {
  return request({ url: apiUrl('/resource/learning-path') });
}
export async function getResourceCategories(): Promise<ResourceCategory[]> {
  return request({ url: apiUrl('/resource/categories') });
}
export async function getResourceTemplates(): Promise<SceneTemplate[]> {
  return request({ url: apiUrl('/resource/templates') });
}
export async function createResourceTemplate(payload: ResourceTemplateCreate): Promise<SceneTemplate> {
  return request({ url: apiUrl('/resource/templates'), method: 'POST', data: payload });
}
export async function trackTemplateEvent(input: TemplateEventInput): Promise<{ status: string }> {
  return request({
    url: apiUrl(`/resource/templates/${input.templateId}/events`),
    method: 'POST',
    data: { event_type: input.eventType, project_id: input.projectId ?? null },
  });
}

export function useFeaturedCases(): UseQueryResult<FeaturedCase[]> {
  return useQuery({ queryKey: ['resource', 'featured'], queryFn: getFeaturedCases });
}
export function useHotResources(): UseQueryResult<HotResource[]> {
  return useQuery({ queryKey: ['resource', 'hot'], queryFn: getHotResources });
}
export function useLearningPath(): UseQueryResult<LearningPathStep[]> {
  return useQuery({ queryKey: ['resource', 'learning'], queryFn: getLearningPath });
}
export function useResourceCategories(): UseQueryResult<ResourceCategory[]> {
  return useQuery({ queryKey: ['resource', 'categories'], queryFn: getResourceCategories });
}
export function useResourceTemplates(): UseQueryResult<SceneTemplate[]> {
  return useQuery({ queryKey: ['resource', 'templates'], queryFn: getResourceTemplates });
}
export function useCreateResourceTemplate(): UseMutationResult<SceneTemplate, Error, ResourceTemplateCreate> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createResourceTemplate,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['resource', 'templates'] });
      void queryClient.invalidateQueries({ queryKey: ['resource', 'categories'] });
    },
  });
}
export function useTrackTemplateEvent(): UseMutationResult<{ status: string }, Error, TemplateEventInput> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: trackTemplateEvent,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['resource', 'hot'] });
      void queryClient.invalidateQueries({ queryKey: ['resource', 'templates'] });
    },
  });
}
