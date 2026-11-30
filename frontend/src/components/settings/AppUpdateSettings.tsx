import { useApplyUpdate, useAppVersion, useCheckUpdate, useSetAutoUpdate } from '../../api/app';

function errText(e: unknown): string {
  const d = (e as any)?.response?.data?.detail;
  return typeof d === 'string' ? d : (e as Error)?.message || String(e);
}

function fmtDate(iso?: string) {
  if (!iso) return '';
  const d = new Date(iso);
  return isNaN(d.getTime()) ? iso : d.toLocaleString('vi-VN');
}

/** Cập nhật phần mềm từ GitHub: phiên bản đang dùng, kiểm tra bản mới, cập nhật
 *  ngay, bật/tắt tự cập nhật mỗi lần mở app (MashupMusicTool.exe / start.bat). */
export function AppUpdateSettings() {
  const { data: v, error, isLoading } = useAppVersion();
  const check = useCheckUpdate();
  const setAuto = useSetAutoUpdate();
  const apply = useApplyUpdate();
  const res = apply.data;

  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.02] p-4">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-sm font-semibold text-white">🔄 Cập nhật phần mềm</h3>
        {v && (
          <label className="flex items-center gap-2 text-xs text-gray-300">
            <input
              type="checkbox"
              checked={v.auto}
              disabled={setAuto.isPending}
              onChange={(e) => setAuto.mutate(e.target.checked)}
            />
            Tự cập nhật khi mở app
          </label>
        )}
      </div>

      {isLoading && <p className="mt-2 text-xs text-gray-500">Đang đọc phiên bản…</p>}
      {error && <p className="mt-2 text-xs text-red-300">{errText(error)}</p>}

      {v && (
        <div className="mt-2 space-y-1 text-xs text-gray-300">
          {v.current && (
            <p>
              Đang dùng: <span className="font-mono text-white">{v.current.short}</span>{' '}
              <span className="text-gray-500">· {fmtDate(v.current.date)}</span>
              {v.branch && v.branch !== v.branch_release && (
                <span className="text-amber-300/80"> · nhánh {v.branch}</span>
              )}
            </p>
          )}
          {v.latest && 'short' in v.latest && v.latest.short && (
            <p>
              Mới nhất trên GitHub: <span className="font-mono text-white">{v.latest.short}</span>{' '}
              <span className="text-gray-500">· {fmtDate(v.latest.date)}</span>
            </p>
          )}
          {v.reason && (
            <p className={v.can_update ? 'text-emerald-300' : 'text-gray-400'}>{v.reason}</p>
          )}
          {v.notes.length > 0 && (
            <ul className="ml-4 list-disc text-[11px] text-gray-400">
              {v.notes.slice(0, 8).map((n, i) => (
                <li key={i}>{n}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      <div className="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => check.mutate()}
          disabled={check.isPending || apply.isPending}
          className="rounded-lg border border-white/15 px-3 py-1.5 text-xs text-gray-200 hover:bg-white/5 disabled:opacity-40"
        >
          {check.isPending ? '⏳ Đang kiểm tra…' : '🔍 Kiểm tra bản mới'}
        </button>
        {v?.can_update && (
          <button
            type="button"
            onClick={() => apply.mutate()}
            disabled={apply.isPending}
            className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-40"
          >
            {apply.isPending ? '⏳ Đang cập nhật…' : '⬇ Cập nhật ngay'}
          </button>
        )}
      </div>

      {check.error && <p className="mt-2 text-xs text-red-300">{errText(check.error)}</p>}
      {apply.error && <p className="mt-2 text-xs text-red-300">{errText(apply.error)}</p>}
      {res && (
        <div className="mt-2 text-xs">
          {res.updated ? (
            <p className="text-emerald-300">
              ✅ Đã cập nhật lên bản {res.to?.short}. Hãy ĐÓNG app rồi mở lại để dùng bản mới
              {res.exe_updated ? ' (kể cả file MashupMusicTool.exe mới)' : ''}.
            </p>
          ) : (
            <p className="text-amber-300/90">{res.skipped || res.error || 'Không cập nhật.'}</p>
          )}
        </div>
      )}
      <p className="mt-2 text-[10px] text-gray-500">
        Chỉ lấy bản phát hành (nhánh {v?.branch_release ?? 'main'}) và chỉ cập nhật khi an toàn:
        không đụng dữ liệu (data, media, .env), không ghi đè file bạn sửa tay.
      </p>
    </div>
  );
}
