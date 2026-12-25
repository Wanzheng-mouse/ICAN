/**
 * 认证 / 账户 API —— 真实后端实现
 *
 * 之前由 mockLogin / mockRegister / mockLogout / mockChangePassword /
 * mockUpdateProfile 提供的能力，现统一调用后端：
 *   - POST /api/v1/auth/login
 *   - POST /api/v1/auth/register
 *   - POST /api/v1/auth/logout
 *   - PUT  /api/v1/users/me           (更新资料)
 *   - POST /api/v1/auth/change-password
 *   - POST /api/v1/auth/forgot-password
 *   - POST /api/v1/auth/reset-password
 *   - POST /api/v1/auth/direct-reset-password
 *
 * DEMO_ACCOUNT_HINT 保留为登录页"演示账号"按钮的快捷填充值，
 * 实际账号需要在后端 seed 数据中存在。
 */

import { useMutation, useQuery, type UseMutationResult, type UseQueryResult } from '@tanstack/react-query';
import { request } from '@/api/client';
import { apiUrl } from '@/utils/apiUrl';

// ============================================================
// 类型
// ============================================================

export interface UserInfoRead {
  id: string;
  name: string;
  email: string;
  department: string;
  company?: string;
  occupation?: string;
  last_login_at?: string;
  profile_updated_at?: string;
  role: 'admin' | 'operator' | 'viewer';
  avatar: string;
  preferences?: {
    theme: 'light' | 'dark' | 'system';
    defaultPage: string;
    demoMode: boolean;
    notifyAlert: boolean;
    notifyTask: boolean;
    notifyReport: boolean;
    notifySystem: boolean;
  };
}

export interface AuthRead {
  token: string;
  user: UserInfoRead;
}

export interface LoginPayload {
  username: string;
  password: string;
  remember?: boolean;
}

export interface RegisterPayload {
  loginName: string;
  name: string;
  email: string;
  department?: string;
  password: string;
}

export interface ChangePasswordPayload {
  old_password: string;
  new_password: string;
}

export interface ForgotPasswordPayload {
  email: string;
}

export interface ForgotPasswordResponse {
  message: string;
  /** 仅当后端 ICAN_EXPOSE_RESET_TOKEN=true 时返回，开发环境调试用 */
  reset_token?: string | null;
}

export interface ResetPasswordPayload {
  token: string;
  new_password: string;
}

export interface DirectResetPasswordPayload {
  email: string;
  new_password: string;
}

export interface UpdateProfilePayload {
  name?: string;
  avatar?: string;
  department?: string;
  company?: string;
  occupation?: string;
  preferences?: Partial<NonNullable<UserInfoRead['preferences']>>;
}

// ============================================================
// 常量
// ============================================================

/**
 * 登录页"演示账号"按钮填充值。
 *
 * 口令不再硬编码在源码里：由 `VITE_DEMO_PASSWORD` 提供（仅本地/演示环境）。
 * 未配置时 `password` 为空字符串，登录页会隐藏演示入口而不是展示一个
 * 已被后端默认值取代的过期口令（后端 seed 默认为 ChangeMe-OnFirstLogin!）。
 */
export const DEMO_ACCOUNT_HINT = {
  username: import.meta.env.VITE_DEMO_USERNAME ?? 'admin',
  password: import.meta.env.VITE_DEMO_PASSWORD ?? '',
};

// ============================================================
// 通用请求
// ============================================================

export async function login(payload: LoginPayload): Promise<AuthRead> {
  return request<AuthRead>({
    url: apiUrl('/auth/login'),
    method: 'POST',
    data: {
      username: payload.username,
      password: payload.password,
      remember: payload.remember ?? false,
    },
  });
}

export async function register(payload: RegisterPayload): Promise<AuthRead> {
  return request<AuthRead>({
    url: apiUrl('/auth/register'),
    method: 'POST',
    data: {
      loginName: payload.loginName,
      name: payload.name,
      email: payload.email,
      department: payload.department ?? '未设置',
      password: payload.password,
      remember: true,
    },
  });
}

export async function logout(): Promise<void> {
  await request({
    url: apiUrl('/auth/logout'),
    method: 'POST',
  });
}

export async function changePassword(payload: ChangePasswordPayload): Promise<void> {
  await request({
    url: apiUrl('/auth/change-password'),
    method: 'POST',
    data: {
      old_password: payload.old_password,
      new_password: payload.new_password,
    },
  });
}

export async function requestPasswordReset(
  payload: ForgotPasswordPayload,
): Promise<ForgotPasswordResponse> {
  return request<ForgotPasswordResponse>({
    url: apiUrl('/auth/forgot-password'),
    method: 'POST',
    data: { email: payload.email },
  });
}

export async function resetPassword(payload: ResetPasswordPayload): Promise<void> {
  await request({
    url: apiUrl('/auth/reset-password'),
    method: 'POST',
    data: {
      token: payload.token,
      new_password: payload.new_password,
    },
  });
}

export async function directResetPassword(payload: DirectResetPasswordPayload): Promise<void> {
  await request({
    url: apiUrl('/auth/direct-reset-password'),
    method: 'POST',
    data: {
      email: payload.email,
      new_password: payload.new_password,
    },
  });
}

export async function getMyProfile(): Promise<UserInfoRead> {
  return request<UserInfoRead>({ url: apiUrl('/users/me') });
}

export async function updateMyProfile(payload: UpdateProfilePayload): Promise<UserInfoRead> {
  return request<UserInfoRead>({
    url: apiUrl('/users/me'),
    method: 'PUT',
    data: payload,
  });
}

// ============================================================
// React Query Hooks
// ============================================================

export function useMyProfile(): UseQueryResult<UserInfoRead> {
  return useQuery({
    queryKey: ['auth', 'me'],
    queryFn: getMyProfile,
    staleTime: 60_000,
  });
}

export function useLogin(): UseMutationResult<AuthRead, Error, LoginPayload> {
  return useMutation({ mutationFn: login });
}

export function useRegister(): UseMutationResult<AuthRead, Error, RegisterPayload> {
  return useMutation({ mutationFn: register });
}

export function useLogout(): UseMutationResult<void, Error, void> {
  return useMutation({ mutationFn: logout });
}

export function useChangePassword(): UseMutationResult<void, Error, ChangePasswordPayload> {
  return useMutation({ mutationFn: changePassword });
}

export function useRequestPasswordReset(): UseMutationResult<ForgotPasswordResponse, Error, ForgotPasswordPayload> {
  return useMutation({ mutationFn: requestPasswordReset });
}

export function useResetPassword(): UseMutationResult<void, Error, ResetPasswordPayload> {
  return useMutation({ mutationFn: resetPassword });
}

export function useDirectResetPassword(): UseMutationResult<void, Error, DirectResetPasswordPayload> {
  return useMutation({ mutationFn: directResetPassword });
}

export function useUpdateProfile(): UseMutationResult<UserInfoRead, Error, UpdateProfilePayload> {
  return useMutation({ mutationFn: updateMyProfile });
}

// ============================================================
// 兼容旧调用 —— 让 Login/Register/Settings/Profile/MainLayout
// 这些页面继续使用 mockLogin / mockRegister / mockLogout /
// mockChangePassword / mockUpdateProfile 的旧名。
// 语义：旧名直接调用对应真实实现。
// ============================================================

/** 兼容旧名：mockLogin —— 调用真实登录接口 */
export const mockLogin = login;
/** 兼容旧名：mockRegister —— 调用真实注册接口 */
export const mockRegister = register;
/** 兼容旧名：mockLogout —— 调用真实登出接口 */
export const mockLogout = logout;
/** 兼容旧名：mockChangePassword —— 参数顺序 (userId, oldPwd, newPwd) 兼容旧调用 */
export async function mockChangePassword(_userId: string, oldPassword: string, newPassword: string): Promise<void> {
  return changePassword({ old_password: oldPassword, new_password: newPassword });
}
/** 兼容旧名：mockUpdateProfile —— 参数顺序 (userId, {name, avatar}) 兼容旧调用 */
export async function mockUpdateProfile(
  _userId: string,
  payload: { name?: string; avatar?: string; department?: string },
): Promise<UserInfoRead> {
  return updateMyProfile(payload);
}
