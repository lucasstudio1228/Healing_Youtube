import { useBatchStatus, useCancelBatch, useResumeBatch } from '../../api/projects';

interface Props {
  batchKey: string;
  /** Người dùng đóng thanh tiến độ (chỉ ẩn khỏi UI, không dừng lô). */
  onDismiss: () => void;
}

const STATUS_STYLE: Record<string, string> = {
  running: 'border-accent/40 bg-accent/10 text-gray-200',
  completed: 'border-green-500/30 bg-green-500/10 text-green-200',
  cancelled: 'border-white/15 bg-white/5 text-gray-300',
  blocked: 'border-amber-500/40 bg-amber-500/10 text-amber-200',
  failed: 'border-red-500/30 bg-red-500/10 text-red-200',
  interrupted: 'border-amber-500/40 bg-amber-500/10 text-amber-200',
};

const STATUS_LABEL: Record<string, string> = {
  running: '⏳ Đang chạy',
  completed: '✅ Hoàn tất',
  cancelled: '⛔ Đã huỷ',
  blocked: '⚠️ Đã dừng — cần xử lý',
  failed: '❌ Lỗi',
  interrupted: '⏸ Bị ngắt (server khởi động lại)',
};

export default function BatchProgressBar({ batchKey, onDismiss }: Props) {
  const { data: run } = useBatchStatus(batchKey);
  const cancelBatch = useCancelBatch();
  const resumeBatch = useResumeBatch();

  if (!run) return null;

  const running = run.status === 'running';
  // Tiếp tục được khi lô dừng/bị ngắt hoặc xong nhưng còn sản phẩm lỗi.
  const canResume = !running && (run.status !== 'completed' || run.failed > 0);
  const done = run.completed + run.failed;
  const percent = run.total > 0 ? Math.round((done / run.total) * 100) : 0;
  const current = run.projects.find((p) => p.project_id === run.current_project_id);

  return (
    <div
      className={`mb-4 rounded-xl border px-4 py-3 ${
        STATUS_STYLE[run.status] ?? STATUS_STYLE.running
      }`}
    >
      <div className="flex items-center justify-between gap-3">
        <div className="text-sm font-medium">
          🏭 Lô sản xuất — {STATUS_LABEL[run.status] ?? run.status} · sản phẩm{' '}
          {Math.min(run.current_index + 1, run.total)}/{run.total}
          {run.failed > 0 && ` · ${run.failed} lỗi`}
        </div>
        <div className="flex items-center gap-2">
          {running && (
            <button
              onClick={() => cancelBatch.mutate(batchKey)}
              disabled={cancelBatch.isPending}
              className="rounded-lg border border-red-500/30 px-2.5 py-1 text-xs font-medium text-red-300 hover:bg-red-950/30 disabled:opacity-40"
            >
              {cancelBatch.isPending ? 'Đang huỷ…' : '⛔ Huỷ lô'}
            </button>
          )}
          {canResume && (
            <button
              onClick={() => resumeBatch.mutate(batchKey)}
              disabled={resumeBatch.isPending}
              title="Bỏ qua sản phẩm đã xong, nối lại đúng chỗ dừng (Suno dùng lại batch cũ)"
              className="rounded-lg border border-emerald-500/30 px-2.5 py-1 text-xs font-medium text-emerald-300 hover:bg-emerald-950/30 disabled:opacity-40"
            >
              {resumeBatch.isPending ? 'Đang tiếp tục…' : '▶ Tiếp tục lô'}
            </button>
          )}
          {!running && (
            <button
              onClick={onDismiss}
              className="rounded-lg border border-white/15 px-2.5 py-1 text-xs text-gray-300 hover:bg-white/5"
            >
              Ẩn
            </button>
          )}
        </div>
      </div>

      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-black/30">
        <div
          className="h-full rounded-full bg-accent transition-all"
          style={{ width: `${percent}%` }}
        />
      </div>

      <p className="mt-2 text-xs opacity-80">{run.message}</p>
      {resumeBatch.isError && (
        <p className="mt-1 text-xs text-red-300">
          Không tiếp tục được:{' '}
          {(resumeBatch.error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
            ?? (resumeBatch.error as Error).message}
        </p>
      )}
      {current && (
        <p className="mt-0.5 text-xs opacity-70">
          Đang làm: «{current.name}»
          {current.suno_phase ? ` — Suno: ${current.suno_phase}` : ''}
        </p>
      )}
      {run.status === 'blocked' && (
        <p className="mt-1 text-xs">
          Xử lý sản phẩm đang kẹt (vd đăng nhập lại Suno / nạp credit) rồi bấm
          <b> ▶ Tiếp tục lô</b> — sản phẩm đã xong được bỏ qua, sản phẩm dở nối lại đúng chỗ dừng.
        </p>
      )}
    </div>
  );
}
