import { useState } from "react";
import { useSunoWindow, useOpenSunoBrowser, useCloseSunoBrowser } from "../../api/settings";
import { apiErrorText } from "../../api/youtube";

/** Cài đặt → mở trình duyệt Suno (profile của tool) để kiểm tra đăng nhập và
 * selector giao diện. Tool KHÔNG nhập mật khẩu, KHÔNG bấm CAPTCHA, KHÔNG Create
 * hay tải bài → không tốn credit. Cửa sổ giữ mở tới khi bấm Đóng (tối đa 15'). */
export function SunoBrowserSettings() {
  const { data: win } = useSunoWindow();
  const open = useOpenSunoBrowser();
  const close = useCloseSunoBrowser();
  const [error, setError] = useState("");

  async function act(fn: typeof open) {
    setError("");
    try {
      await fn.mutateAsync();
    } catch (e) {
      setError(apiErrorText(e));
    }
  }

  const s = win?.summary;
  const missing = s?.missing ?? [];
  const healed = s?.healed ?? [];

  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.02] p-4 space-y-2">
      <h3 className="text-sm font-semibold text-white">🎵 Suno — trình duyệt & kiểm tra</h3>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {!win?.open ? (
          <button
            onClick={() => act(open)}
            disabled={open.isPending}
            className="rounded-lg bg-violet-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-violet-500 disabled:opacity-40"
          >
            {open.isPending ? "⏳ Đang mở…" : "🌐 Mở trình duyệt Suno & kiểm tra"}
          </button>
        ) : (
          <button
            onClick={() => act(close)}
            disabled={close.isPending}
            className="rounded-lg border border-white/15 px-3 py-1.5 text-xs font-medium text-gray-200 hover:bg-white/5 disabled:opacity-40"
          >
            {close.isPending ? "⏳ Đang đóng…" : "✖ Đóng trình duyệt Suno"}
          </button>
        )}
        {win?.logged_in === true && <span className="text-green-400">● Đã đăng nhập</span>}
        {win?.logged_in === false && <span className="text-amber-400">○ Chưa đăng nhập</span>}
        {win?.checked_at && <span className="text-gray-500">kiểm tra lúc {win.checked_at}</span>}
      </div>

      {win?.open && win.message && (
        <p className="rounded-lg bg-violet-500/10 p-2 text-xs text-violet-200">{win.message}</p>
      )}
      {!win?.open && win?.status === "failed" && win.error && (
        <p className="rounded-lg bg-red-500/10 p-2 text-xs text-red-300">❌ {win.error}</p>
      )}
      {s && (
        <div className="text-xs text-gray-300">
          Selector giao diện: <b>{s.page_ok ?? 0}/{s.page_total ?? 0}</b> OK
          {healed.length > 0 && (
            <span className="text-emerald-300"> · tự sửa + lưu: {healed.join(", ")}</span>
          )}
          {missing.length > 0 && (
            <span className="text-red-300"> · cần sửa tay: {missing.join(", ")}</span>
          )}
        </div>
      )}
      {error && <p className="text-xs text-red-400">❌ {error}</p>}
      <ul className="list-disc space-y-0.5 pl-5 text-[11px] text-gray-500">
        <li>
          Mở suno.com/create bằng profile Suno của tool. Chưa đăng nhập thì bạn <b>tự đăng nhập</b>
          — tool không nhập mật khẩu/OTP và không bấm ô xác minh «human check» thay bạn.
        </li>
        <li>
          Đăng nhập xong tool tự kiểm tra các nút/ô của Suno (selector), tự lưu bản sửa nếu giao
          diện đổi. Không Create, không tải bài → <b>không tốn credit</b>.
        </li>
        <li>
          Chỉ mở được khi không có tác vụ video/Suno nào đang chạy (tránh 2 cửa sổ tranh 1 profile).
        </li>
      </ul>
    </div>
  );
}
