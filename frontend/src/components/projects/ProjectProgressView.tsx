import type { ProgressStep, ProjectProgress } from '../../types';

/** Biểu tượng + tên đầy đủ từng bước (backend chỉ trả nhãn ngắn). */
export const STEP_META: Record<string, { icon: string; name: string }> = {
  music: { icon: '🎼', name: 'Tạo nhạc' },
  mix: { icon: '🎚️', name: 'Ghép nhạc' },
  images: { icon: '🖼️', name: 'Ảnh' },
  clips: { icon: '🎥', name: 'Clip' },
  final: { icon: '🎬', name: 'Video' },
  youtube: { icon: '📤', name: 'Nháp YT' },
  short: { icon: '📱', name: 'Short' },
};

const STATE_TEXT: Record<string, string> = {
  done: 'đã xong', running: 'đang chạy', paused: 'tạm dừng', queued: 'xếp hàng',
  waiting: 'dừng giữa chừng', stopped: 'đã dừng', blocked: 'cần bạn xử lý',
  error: 'lỗi', pending: 'chưa làm', skipped: 'bỏ qua',
};

/** Vòng tròn từng bước: xong = xanh, đang chạy = tím, lỗi = đỏ, chờ xử lý = vàng. */
const DOT_CLS: Record<string, string> = {
  done: 'bg-emerald-500 text-white border-emerald-400',
  skipped: 'bg-surface-2 text-gray-600 border-white/5 opacity-60',
  running: 'bg-accent text-white border-violet-300 animate-pulse',
  queued: 'bg-accent/40 text-white border-accent/60',
  paused: 'bg-amber-500 text-white border-amber-300',
  waiting: 'bg-amber-500/40 text-amber-50 border-amber-400/60',
  stopped: 'bg-amber-500/40 text-amber-50 border-amber-400/60',
  blocked: 'bg-amber-500 text-white border-amber-300',
  error: 'bg-red-600 text-white border-red-400',
  pending: 'bg-background text-gray-500 border-white/10',
};

const LINE_CLS = (s: ProgressStep) =>
  s.state === 'done' || s.state === 'skipped' ? 'bg-emerald-500/60' : 'bg-white/10';

/** Trạng thái chung của project → nhãn + màu (dùng cho «pill» trên thẻ). */
export const PROJECT_STATE: Record<string, { text: string; icon: string; cls: string }> = {
  done: { text: 'Hoàn thành', icon: '✅', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' },
  running: { text: 'Đang chạy', icon: '⏳', cls: 'bg-accent/15 text-violet-200 border-accent/40' },
  queued: { text: 'Xếp hàng', icon: '🕒', cls: 'bg-sky-500/15 text-sky-300 border-sky-500/30' },
  paused: { text: 'Tạm dừng', icon: '⏸', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30' },
  stopped: { text: 'Làm dở', icon: '⏹', cls: 'bg-amber-500/10 text-amber-200 border-amber-500/20' },
  blocked: { text: 'Cần bạn xử lý', icon: '⚠️', cls: 'bg-amber-500/20 text-amber-200 border-amber-400/50' },
  error: { text: 'Lỗi', icon: '❌', cls: 'bg-red-500/15 text-red-300 border-red-500/40' },
  new: { text: 'Chưa chạy', icon: '🆕', cls: 'bg-white/5 text-gray-300 border-white/10' },
  unknown: { text: 'Chưa rõ', icon: '❔', cls: 'bg-white/5 text-gray-400 border-white/10' },
};

export function stepTitle(s: ProgressStep): string {
  const name = STEP_META[s.key]?.name ?? s.label;
  return `${name}: ${STATE_TEXT[s.state] ?? s.state}${s.detail ? ` — ${s.detail}` : ''}`;
}

export function StatePill({ state }: { state?: string }) {
  const meta = PROJECT_STATE[state ?? 'unknown'] ?? PROJECT_STATE.unknown;
  return (
    <span className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${meta.cls}`}>
      <span aria-hidden>{meta.icon}</span>
      {meta.text}
    </span>
  );
}

/** Dãy 7 bước có biểu tượng, nối bằng đường kẻ — «size=lg» cho trang chi tiết. */
export function StepTrack({ steps, size = 'sm' }: { steps: ProgressStep[]; size?: 'sm' | 'lg' }) {
  const big = size === 'lg';
  return (
    <ol className="flex w-full items-start">
      {steps.map((s, i) => {
        const meta = STEP_META[s.key] ?? { icon: '•', name: s.label };
        return (
          <li key={s.key} className="flex min-w-0 flex-1 flex-col items-center" title={stepTitle(s)}>
            <div className="flex w-full items-center">
              <span className={`h-0.5 flex-1 ${i === 0 ? 'opacity-0' : LINE_CLS(steps[i - 1])}`} />
              <span
                className={`flex shrink-0 items-center justify-center rounded-full border ${
                  big ? 'h-9 w-9 text-base' : 'h-6 w-6 text-[11px]'
                } ${DOT_CLS[s.state] ?? DOT_CLS.pending}`}
              >
                {s.state === 'done' ? '✓' : s.state === 'error' ? '!' : meta.icon}
              </span>
              <span className={`h-0.5 flex-1 ${i === steps.length - 1 ? 'opacity-0' : LINE_CLS(s)}`} />
            </div>
            <span
              className={`mt-1 w-full truncate text-center ${big ? 'text-xs' : 'text-[10px]'} ${
                s.state === 'pending' || s.state === 'skipped' ? 'text-gray-500' : 'text-gray-300'
              }`}
            >
              {big ? meta.name : s.label}
            </span>
            {big && s.state !== 'pending' && (
              <span className="w-full truncate text-center text-[10px] text-gray-500">
                {STATE_TEXT[s.state] ?? s.state}
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}

interface Props {
  progress?: ProjectProgress;
  /** true = backend chưa có API (chưa khởi động lại) hoặc lỗi đọc. */
  unavailable?: boolean;
}

const SUMMARY_CLS: Record<string, string> = {
  done: 'text-emerald-300', running: 'text-violet-200', queued: 'text-gray-300',
  paused: 'text-amber-300', blocked: 'text-amber-200', stopped: 'text-amber-200/90',
  error: 'text-red-300', new: 'text-gray-400', unknown: 'text-gray-400',
};

/** Tình trạng project trên thẻ: dãy 7 bước + dòng «đang ở đâu / làm gì tiếp». */
export default function ProjectProgressView({ progress, unavailable }: Props) {
  if (!progress) {
    return (
      <p className="mb-4 text-xs text-gray-500">
        {unavailable ? 'Chưa đọc được tình trạng (khởi động lại tool).' : 'Đang đọc tình trạng…'}
      </p>
    );
  }
  const pct = progress.percent;
  return (
    <div className="mb-4">
      <StepTrack steps={progress.steps} />
      <p
        className={`mt-2 line-clamp-2 text-xs ${SUMMARY_CLS[progress.state] ?? 'text-gray-300'}`}
        title={progress.summary}
      >
        {progress.summary}
        <span className="ml-1 text-gray-500">
          · {progress.done_steps}/{progress.total_steps} bước
        </span>
      </p>
      {pct !== null && pct !== undefined && progress.state !== 'done' && (
        <div className="mt-1.5 h-1 overflow-hidden rounded bg-surface-2">
          <div
            className="h-full bg-accent transition-all"
            style={{ width: `${Math.max(2, Math.min(100, pct))}%` }}
          />
        </div>
      )}
    </div>
  );
}
