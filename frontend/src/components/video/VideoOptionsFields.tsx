import { useState } from 'react';
import FileDropZone from '../common/FileDropZone';
import type { VideoEffects, VideoFps, VideoFraming, VideoSource } from '../../types';

export const DEFAULT_VIDEO_EFFECTS: VideoEffects = {
  grade: 'look',
  transition: 'look',
  blend_seconds: 0,
  vignette: false,
  grain: false,
  letterbox: false,
  slowmo: true,
  shuffle: true,
  framing: 'fit',
};

export const VIDEO_SOURCES: { key: VideoSource; icon: string; label: string; hint: string }[] = [
  { key: 'ai', icon: '🤖', label: 'Clip AI', hint: 'AI vẽ 3 ảnh → tạo 10 clip' },
  { key: 'own', icon: '🎥', label: 'Video tự quay', hint: 'chỉ dùng video bạn chọn — bỏ qua ảnh/clip AI' },
  { key: 'mixed', icon: '🔀', label: 'Trộn AI + tự quay', hint: '10 clip AI + video của bạn trong cùng vòng lặp' },
];

const GRADES: [string, string][] = [
  ['look', '🎯 Theo phong cách kênh'],
  ['none', 'Màu gốc (không chỉnh)'],
  ['warm', '🔆 Ấm áp'],
  ['golden', '🌅 Nắng vàng (golden hour)'],
  ['cool', '❄️ Mát, xanh dịu'],
  ['film', '🎞️ Film (tương phản mềm, hơi bạc màu)'],
  ['dreamy', '☁️ Mơ màng (sáng, mềm)'],
  ['vivid', '🌈 Rực rỡ'],
  ['bw', '⚫ Đen trắng'],
];

const TRANSITIONS: [string, string][] = [
  ['look', '🎯 Theo phong cách kênh'],
  ['softfade', 'Hoà tan mềm'],
  ['dissolve', 'Tan hạt (dissolve)'],
  ['fadeblack', 'Mờ qua đen'],
  ['fadewhite', 'Mờ qua trắng'],
  ['fadegrays', 'Mờ qua xám'],
  ['hblur', 'Nhoè ngang'],
];

const BLENDS: [number, string][] = [
  [0, '🎯 Theo phong cách kênh (≥ 4.2s)'],
  [4.5, '4.5 giây'],
  [6, '6 giây — chậm rãi'],
  [8, '8 giây — rất chậm'],
];

const FRAMINGS: [VideoFraming, string][] = [
  ['fit', 'Vừa khung (viền đen nếu khác 16:9)'],
  ['fill', 'Lấp đầy (phóng to, cắt bớt mép)'],
  ['blur', 'Nền mờ phía sau (hợp video quay dọc)'],
];

export function formatSize(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export const FPS_LABEL: Record<VideoFps, string> = {
  [-1]: 'Không can thiệp', 0: 'Tự động', 120: '120 fps', 60: '60 fps',
};
const FPS_NOTE: Record<VideoFps, string> = {
  [-1]: '(mặc định) giữ nguyên video gốc',
  0: 'tool tự chọn 120 hoặc 60',
  120: 'mượt nhất, file nặng hơn',
  60: 'nhẹ hơn ~40%, ghép nhanh hơn',
};

export const VIDEO_ACCEPT = '.mp4,.mov,.m4v,.mkv,.avi,.webm,.mts,.m2ts,.wmv,video/*';

interface Props {
  /** Bỏ qua → không hiện bộ chọn nguồn hình (vd tạo hàng loạt chỉ dùng clip AI). */
  source?: VideoSource;
  onSource?: (v: VideoSource) => void;
  fps: VideoFps;
  onFps: (v: VideoFps) => void;
  effects: VideoEffects;
  onEffects: (v: VideoEffects) => void;
  /** File video tự quay chọn sẵn ở form tạo project (tải lên sau khi tạo). */
  files?: File[];
  onFiles?: (f: File[]) => void;
  note?: string;
  disabled?: boolean;
  /** Mở sẵn phần hiệu ứng. */
  defaultOpen?: boolean;
}

export default function VideoOptionsFields({
  source,
  onSource,
  fps,
  onFps,
  effects,
  onEffects,
  files,
  onFiles,
  note = '',
  disabled,
  defaultOpen,
}: Props) {
  const [open, setOpen] = useState(Boolean(defaultOpen));
  const inputCls =
    'w-full rounded-lg border border-white/10 bg-background px-3 py-2 text-sm text-white outline-none focus:border-accent disabled:opacity-50';
  const labelCls = 'mb-1 block text-xs font-medium text-gray-400';
  const set = <K extends keyof VideoEffects>(k: K, v: VideoEffects[K]) =>
    onEffects({ ...effects, [k]: v });
  const usesOwn = source === 'own' || source === 'mixed';
  const custom =
    (Object.keys(DEFAULT_VIDEO_EFFECTS) as (keyof VideoEffects)[]).filter(
      (k) => effects[k] !== DEFAULT_VIDEO_EFFECTS[k]
    ).length;

  function addFiles(list: File[]) {
    if (!list.length || !onFiles) return;
    const cur = files ?? [];
    const seen = new Set(cur.map((f) => `${f.name}|${f.size}`));
    const add = list.filter((f) => !seen.has(`${f.name}|${f.size}`));
    onFiles([...cur, ...add]);
  }

  return (
    <div className="space-y-3 rounded-lg border border-white/10 bg-background/40 p-3">
      {source && onSource && (
        <div>
          <label className={labelCls}>Hình ảnh video final {note}</label>
          <div className="grid grid-cols-3 gap-2" role="radiogroup">
            {VIDEO_SOURCES.map((o) => (
              <label
                key={o.key}
                className={`flex cursor-pointer flex-col rounded-md border px-2 py-1.5 text-xs ${
                  source === o.key ? 'border-accent bg-accent/20 text-white' : 'border-white/10 text-gray-300'
                } ${disabled ? 'pointer-events-none opacity-50' : ''}`}
              >
                <span className="flex items-center gap-1.5">
                  <input
                    type="radio"
                    checked={source === o.key}
                    onChange={() => onSource(o.key)}
                    disabled={disabled}
                  />
                  <b>
                    {o.icon} {o.label}
                  </b>
                </span>
                <span className="mt-0.5 text-[10px] text-gray-400">{o.hint}</span>
              </label>
            ))}
          </div>
          <p className="mt-1 text-[11px] text-gray-500">
            Luôn <b>lặp hình đến hết audio</b>: mở đầu bằng thumbnail → clip đầu một lần, sau đó
            vòng lặp các clip/video còn lại (chuyển cảnh mềm) cho tới hết nhạc.
          </p>
        </div>
      )}

      {usesOwn && onFiles && (
        <div>
          <label className={labelCls}>Video tự quay (chọn 1 hoặc nhiều)</label>
          <FileDropZone
            accept={VIDEO_ACCEPT}
            disabled={disabled}
            onFiles={addFiles}
            compact
            hint="Chọn thư mục / kéo thả thư mục → lấy mọi video trong đó (kể cả thư mục con), xếp theo tên file."
          />
          {(files ?? []).length > 0 ? (
            <ul className="mt-2 max-h-32 space-y-1 overflow-y-auto text-xs text-gray-300">
              {(files ?? []).map((f, i) => (
                <li key={`${f.name}-${f.size}`} className="flex items-center justify-between gap-2">
                  <span className="truncate">
                    🎬 {f.name} <span className="text-gray-500">({formatSize(f.size)})</span>
                  </span>
                  <button
                    type="button"
                    className="shrink-0 text-gray-400 hover:text-red-300"
                    onClick={() => onFiles((files ?? []).filter((_, k) => k !== i))}
                    disabled={disabled}
                  >
                    ✕
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-1 text-[11px] text-amber-300/80">
              Chưa chọn video — có thể thêm sau ở tab Video (phải có ít nhất 1 video trước khi ghép).
            </p>
          )}
          <p className="mt-1 text-[11px] text-gray-500">
            Video được tải lên ngay sau khi tạo project, giữ nguyên chất lượng. Video quay dọc /
            khác 16:9 → chọn «Khung hình» ở phần hiệu ứng.
            {source === 'own' && ' Thumbnail = khung hình ĐẦU TIÊN của video đầu (theo tên file), ChatGPT web thêm chữ + khung ảnh.'}
          </p>
        </div>
      )}

      <div>
        <label className={labelCls}>Độ mượt (fps) {note}</label>
        <div className="grid grid-cols-2 gap-2">
          {([-1, 0, 120, 60] as VideoFps[]).map((v) => (
            <label
              key={v}
              className={`flex flex-1 cursor-pointer items-center gap-1.5 rounded-md border px-2 py-1.5 text-xs ${
                fps === v ? 'border-accent bg-accent/20 text-white' : 'border-white/10 text-gray-300'
              } ${disabled ? 'pointer-events-none opacity-50' : ''}`}
            >
              <input type="radio" checked={fps === v} onChange={() => onFps(v)} disabled={disabled} />
              <span>
                <b>{FPS_LABEL[v]}</b>{' '}
                <span className="text-[10px] text-gray-400">{FPS_NOTE[v]}</span>
              </span>
            </label>
          ))}
        </div>
        <p className="mt-1 text-[11px] text-gray-500">
          {fps === -1 ? (
            <>
              <b>Không can thiệp</b>: video giữ nguyên tốc độ và fps gốc — không làm chậm, không nội suy
              khung (dùng khi bạn tự làm mượt rồi up video hoàn chỉnh). Chuyển cảnh, màu, khung hình vẫn
              theo phần «Hiệu ứng video final».
            </>
          ) : (
            <>
              Slow motion <b>0.7x</b> nội suy khung hình bằng AI (RIFE, GPU) — không giật, không lặp khung.{' '}
              <b>Tự động</b> = 120 fps khi có RIFE + slow motion, còn lại 60 fps.
            </>
          )}{' '}
          YouTube hiện phát tối đa 60 fps.
        </p>
      </div>

      <div>
        <button
          type="button"
          className="flex w-full items-center justify-between text-left text-xs font-medium text-gray-300"
          onClick={() => setOpen(!open)}
        >
          <span>
            🎨 Hiệu ứng video final{' '}
            <span className="text-gray-500">
              {custom ? `(${custom} tuỳ chỉnh)` : '(theo phong cách kênh)'}
            </span>
          </span>
          <span>{open ? '▲' : '▼'}</span>
        </button>
        {open && (
          <div className="mt-2 space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className={labelCls}>Màu (color grade)</label>
                <select
                  className={inputCls}
                  value={effects.grade}
                  disabled={disabled}
                  onChange={(e) => set('grade', e.target.value)}
                >
                  {GRADES.map(([k, l]) => (
                    <option key={k} value={k}>
                      {l}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelCls}>Chuyển cảnh</label>
                <select
                  className={inputCls}
                  value={effects.transition}
                  disabled={disabled}
                  onChange={(e) => set('transition', e.target.value)}
                >
                  {TRANSITIONS.map(([k, l]) => (
                    <option key={k} value={k}>
                      {l}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelCls}>Độ dài chuyển cảnh</label>
                <select
                  className={inputCls}
                  value={effects.blend_seconds}
                  disabled={disabled}
                  onChange={(e) => set('blend_seconds', Number(e.target.value))}
                >
                  {BLENDS.map(([k, l]) => (
                    <option key={k} value={k}>
                      {l}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelCls}>Khung hình</label>
                <select
                  className={inputCls}
                  value={effects.framing}
                  disabled={disabled}
                  onChange={(e) => set('framing', e.target.value as VideoFraming)}
                >
                  {FRAMINGS.map(([k, l]) => (
                    <option key={k} value={k}>
                      {l}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-xs text-gray-300">
              {(
                [
                  ['slowmo', '🐢 Slow motion 0.7x mượt (khuyên dùng)'],
                  ['shuffle', '🔀 Xáo thứ tự clip trong vòng lặp'],
                  ['vignette', '🌑 Viền tối (vignette)'],
                  ['grain', '🎞️ Hạt film nhẹ'],
                  ['letterbox', '🎬 Dải đen điện ảnh (letterbox)'],
                ] as [keyof VideoEffects, string][]
              ).map(([k, l]) => (
                <label key={k} className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={Boolean(effects[k])}
                    disabled={disabled}
                    onChange={(e) => set(k, e.target.checked as never)}
                  />
                  {l}
                </label>
              ))}
            </div>
            {custom > 0 && (
              <button
                type="button"
                className="text-[11px] text-gray-400 underline hover:text-white"
                onClick={() => onEffects({ ...DEFAULT_VIDEO_EFFECTS })}
                disabled={disabled}
              >
                ↺ Về mặc định (theo phong cách kênh)
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
