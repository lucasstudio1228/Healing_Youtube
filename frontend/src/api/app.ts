import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from './client';
import { newApi } from './storage';

export interface CommitInfo {
  sha: string;
  short: string;
  date: string;
  subject: string;
}

export interface AppVersion {
  mode: 'git' | 'zip' | 'nogit';
  auto: boolean;
  branch?: string;
  branch_release: string;
  current?: CommitInfo;
  latest?: CommitInfo | Record<string, never>;
  behind: number;
  ahead: number;
  dirty: string[];
  can_update: boolean;
  reason?: string;
  fetch_error?: string | null;
  notes: string[];
}

export interface UpdateResult {
  updated: boolean;
  skipped?: string;
  error?: string;
  to?: CommitInfo;
  count?: number;
  exe_updated?: boolean;
  restart_required?: boolean;
  log?: string[];
}

export function useAppVersion() {
  return useQuery({
    queryKey: ['app-version'],
    queryFn: () => newApi<AppVersion>(() => api.get('/api/app/version')),
    staleTime: 60_000,
    retry: false,
  });
}

export function useCheckUpdate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      newApi<AppVersion>(() => api.get('/api/app/version', { params: { fetch: 1 }, timeout: 90_000 })),
    onSuccess: (data) => qc.setQueryData(['app-version'], data),
  });
}

export function useSetAutoUpdate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (enabled: boolean) =>
      newApi<AppVersion>(() => api.post('/api/app/auto-update', { enabled })),
    onSuccess: (data) => qc.setQueryData(['app-version'], data),
  });
}

export function useApplyUpdate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      newApi<UpdateResult>(() => api.post('/api/app/update', null, { timeout: 300_000 })),
    onSettled: () => qc.invalidateQueries({ queryKey: ['app-version'] }),
  });
}
