import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from './client';

export interface BrowserWin {
  id: string;
  label: string;
  project_id: number | null;
  hidden: boolean;
  opened_at: number;
}

export interface BrowserAlert {
  id: string;
  label: string;
  message: string;
  browser_id: string | null;
  project_id: number | null;
  created_at: number;
  browser_open: boolean;
  browser_hidden: boolean;
  /** attention = captcha/đăng nhập… · hold = lỗi, đang GIỮ trình duyệt chờ
   *  kiểm tra (đóng popup = đóng trình duyệt) · error = job dừng vì lỗi. */
  kind?: 'attention' | 'hold' | 'error';
}

export interface BrowsersState {
  auto_hide: boolean;
  /** false = macOS/Linux: chưa ẩn được cửa sổ (popup vẫn báo). */
  supported?: boolean;
  browsers: BrowserWin[];
  alerts: BrowserAlert[];
}

const KEY = ['browsers'];

/** Cửa sổ trình duyệt automation (ẩn/hiện) + popup «cần bạn xử lý». Poll 2s. */
export function useBrowsers() {
  return useQuery<BrowsersState>({
    queryKey: KEY,
    queryFn: async () => (await api.get('/api/browsers')).data,
    refetchInterval: 2000,
    retry: false,
  });
}

function usePost<T>(path: (b: T) => string, method: 'post' | 'put' = 'post',
                    body?: (b: T) => unknown) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (b: T) => (await api[method](path(b), body ? body(b) : {})).data,
    onSettled: () => qc.invalidateQueries({ queryKey: KEY }),
  });
}

export const useShowBrowser = () => usePost<string>((id) => `/api/browsers/${id}/show`);
export const useHideBrowser = () => usePost<string>((id) => `/api/browsers/${id}/hide`);
export const useShowAllBrowsers = () => usePost<void>(() => '/api/browsers/show-all');
export const useHideAllBrowsers = () => usePost<void>(() => '/api/browsers/hide-all');
export const useDismissAlert = () =>
  usePost<string>((id) => `/api/browsers/alerts/${id}/dismiss`);
export const useSetAutoHide = () =>
  usePost<boolean>(() => '/api/browsers/auto-hide', 'put', (hide) => ({ hide }));
