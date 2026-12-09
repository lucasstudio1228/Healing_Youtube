import { useEffect, useRef, useState } from 'react';
import {
  useBrowsers, useDismissAlert, useHideAllBrowsers, useHideBrowser, useSetAutoHide,
  useShowAllBrowsers, useShowBrowser,
} from '../../api/browsers';

const btn =
  'rounded-md border border-white/10 px-2 py-1 text-xs text-gray-300 transition-colors hover:border-violet-500/50 hover:text-white disabled:opacity-40';

/** Nút «🖥 Trình duyệt» trên header: bật/tắt tự ẩn + Hiện/Ẩn từng cửa sổ
 * trình duyệt tool đang điều khiển (Suno, ChatGPT, Gemini, Muse, YouTube…). */
export function BrowserControl() {
  const { data } = useBrowsers();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const show = useShowBrowser();
  const hide = useHideBrowser();
  const showAll = useShowAllBrowsers();
  const hideAll = useHideAllBrowsers();
  const setAuto = useSetAutoHide();

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, [open]);

  if (!data) return null;
  const list = data.browsers;
  const hiddenCount = list.filter((b) => b.hidden).length;

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-1.5 rounded-lg border border-white/10 px-3 py-2 text-sm text-gray-400 transition-colors hover:border-violet-500/50 hover:text-white"
        title="Hiện / Ẩn cửa sổ trình duyệt mà tool đang điều khiển"
      >
        <span>🖥</span>
        <span>Trình duyệt</span>
        {list.length > 0 && (
          <span className="rounded bg-white/10 px-1.5 text-[11px] tabular-nums">
            {list.length}
            {hiddenCount ? ` · ${hiddenCount} ẩn` : ''}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-96 rounded-xl border border-white/10 bg-[#16161f] p-3 shadow-2xl">
          {data.supported === false && (
            <p className="mb-2 rounded-md bg-amber-500/10 px-2 py-1.5 text-xs text-amber-200">
              Ẩn cửa sổ trình duyệt hiện chỉ hỗ trợ Windows. Trên macOS cửa sổ luôn hiện;
              popup «cần bạn xử lý» vẫn hoạt động.
            </p>
          )}
          <label className="flex cursor-pointer items-start gap-2 text-sm text-gray-200">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={data.auto_hide}
              disabled={setAuto.isPending || data.supported === false}
              onChange={(e) => setAuto.mutate(e.target.checked)}
            />
            <span>
              Tự ẩn trình duyệt khi chạy
              <span className="block text-xs text-gray-500">
                Cửa sổ chạy ngầm ngoài màn hình. Khi cần bạn xử lý (xác minh, đăng nhập…),
                tool hiện popup để bạn chọn mở trình duyệt hoặc đóng popup.
              </span>
            </span>
          </label>
          <div className="mt-3 border-t border-white/5 pt-2">
            {list.length === 0 ? (
              <p className="py-2 text-center text-xs text-gray-500">
                Chưa có trình duyệt nào đang mở.
              </p>
            ) : (
              <>
                <ul className="space-y-1">
                  {list.map((b) => (
                    <li
                      key={b.id}
                      className="flex items-center gap-2 rounded-md px-1 py-1 text-sm hover:bg-white/5"
                    >
                      <span
                        className={`h-2 w-2 shrink-0 rounded-full ${b.hidden ? 'bg-gray-500' : 'bg-green-400'}`}
                      />
                      <span className="min-w-0 flex-1 truncate text-gray-200">
                        {b.label}
                        {b.project_id != null && (
                          <span className="text-gray-500"> · #{b.project_id}</span>
                        )}
                        <span className="ml-1 text-xs text-gray-500">
                          {b.hidden ? '(đang ẩn)' : '(đang hiện)'}
                        </span>
                      </span>
                      {b.hidden ? (
                        <button className={btn} disabled={show.isPending}
                                onClick={() => show.mutate(b.id)}>
                          Hiện
                        </button>
                      ) : (
                        <button className={btn} disabled={hide.isPending}
                                onClick={() => hide.mutate(b.id)}>
                          Ẩn
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
                {list.length > 1 && (
                  <div className="mt-2 flex justify-end gap-2">
                    <button className={btn} onClick={() => showAll.mutate()}>
                      Hiện tất cả
                    </button>
                    <button className={btn} onClick={() => hideAll.mutate()}>
                      Ẩn tất cả
                    </button>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

/** Popup «cần bạn xử lý» từ trình duyệt đang chạy ngầm:
 * chọn «Hiện trình duyệt» hoặc «Đóng popup». */
export function BrowserAlertPopup() {
  const { data } = useBrowsers();
  const show = useShowBrowser();
  const dismiss = useDismissAlert();
  const alerts = data?.alerts ?? [];
  // Popup đang GIỮ trình duyệt (job chờ người dùng) ưu tiên hiện trước.
  const alert = alerts.find((a) => a.kind === 'hold') ?? alerts[0];
  if (!alert) return null;
  const more = alerts.length - 1;
  const time = new Date(alert.created_at * 1000).toLocaleTimeString('vi-VN');
  const busy = show.isPending || dismiss.isPending;
  const holding = alert.kind === 'hold' && alert.browser_open;
  const isError = alert.kind === 'hold' || alert.kind === 'error';
  const canShow = alert.browser_open && !!alert.browser_id;

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/50 p-4">
      <div
        className={`w-full max-w-md rounded-2xl border bg-[#1a1a24] p-5 shadow-2xl ${
          isError ? 'border-red-500/50' : 'border-amber-500/40'
        }`}
      >
        <h2 className={`text-base font-semibold ${isError ? 'text-red-300' : 'text-amber-300'}`}>
          {isError ? `❌ ${alert.label} lỗi — cần bạn kiểm tra` : `⚠️ ${alert.label} cần bạn xử lý`}
        </h2>
        <p className="mt-1 text-xs text-gray-500">
          {time}
          {alert.project_id != null && ` · project #${alert.project_id}`}
          {more > 0 && ` · còn ${more} thông báo khác`}
        </p>
        <p className="mt-3 whitespace-pre-wrap break-words text-sm text-gray-200">{alert.message}</p>
        {alert.browser_id && !alert.browser_open && (
          <p className="mt-2 text-xs text-gray-500">Cửa sổ trình duyệt này đã đóng.</p>
        )}
        {holding && !alert.browser_hidden && (
          <p className="mt-2 text-xs text-emerald-400">
            Trình duyệt đang hiện — kiểm tra xong quay lại đây bấm «Đóng trình duyệt».
          </p>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <button
            className="rounded-lg border border-white/10 px-4 py-2 text-sm text-gray-300 hover:text-white disabled:opacity-40"
            disabled={busy}
            onClick={() => dismiss.mutate(alert.id)}
            title={holding ? 'Tool sẽ đóng trình duyệt đang giữ để kiểm tra' : undefined}
          >
            {holding ? 'Đóng trình duyệt' : 'Đóng popup'}
          </button>
          {canShow && (
            <button
              className="rounded-lg bg-violet-600 px-4 py-2 text-sm font-medium text-white hover:bg-violet-500 disabled:opacity-40"
              disabled={busy || (holding && !alert.browser_hidden)}
              onClick={() => {
                show.mutate(alert.browser_id as string);
                // Popup GIỮ trình duyệt: không đóng popup (đóng = đóng trình duyệt).
                if (!holding) dismiss.mutate(alert.id);
              }}
            >
              🖥 Hiện trình duyệt
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
