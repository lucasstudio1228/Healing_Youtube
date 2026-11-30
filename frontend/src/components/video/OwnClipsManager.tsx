import { useState } from 'react';
import type { OwnClip } from '../../types';
import { ownClipUrl, useRemoveOwnClip, useUploadOwnClips } from '../../api/video';
import { apiErrorText } from '../../api/youtube';
import { VIDEO_ACCEPT, formatSize } from './VideoOptionsFields';
import FileDropZone from '../common/FileDropZone';

function fmt(sec: number | null): string {
  if (sec == null) return '?';
  const s = Math.round(sec);
  return s >= 60 ? `${Math.floor(s / 60)}m${String(s % 60).padStart(2, '0')}s` : `${s}s`;
}

/** Danh sách video tự quay của project: thêm (nhiều file), xem, bỏ khỏi project. */
export default function OwnClipsManager({
  projectId,
  clips,
  busy,
}: {
  projectId: number;
  clips: OwnClip[];
  busy: boolean;
}) {
  const upload = useUploadOwnClips(projectId);
  const remove = useRemoveOwnClip(projectId);
  const [progress, setProgress] = useState<string | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const total = clips.reduce((a, c) => a + (c.duration ?? 0), 0);

  function onPick(files: File[]) {
    if (!files.length) return;
    upload.mutate(
      {
        files,
        onProgress: (done, n, name, pct) =>
          setProgress(done >= n ? null : `Đang tải ${done + 1}/${n}: ${name} — ${pct}%`),
      },
      {
        onError: (err) => {
          setProgress(null);
          alert(apiErrorText(err));
        },
      }
    );
  }

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-gray-400">
          🎥 {clips.length} video tự quay{clips.length ? ` · tổng ${fmt(total)}` : ''}
        </span>
      </div>
      <FileDropZone
        accept={VIDEO_ACCEPT}
        disabled={upload.isPending}
        onFiles={onPick}
        compact
        hint="Chọn thư mục / kéo thả thư mục → tải mọi video trong đó (kể cả thư mục con), theo thứ tự tên file."
      />
      {progress && <p className="text-[11px] text-accent">⏫ {progress}</p>}
      {clips.length === 0 ? (
        <p className="text-[11px] text-amber-300/80">
          Chưa có video nào — kéo thả vào ô trên, hoặc chọn file / cả thư mục.
        </p>
      ) : (
        <ul className="max-h-48 space-y-1 overflow-y-auto text-xs text-gray-300">
          {clips.map((c, i) => (
            <li
              key={c.name}
              className="flex items-center justify-between gap-2 rounded-md border border-white/5 bg-background px-2 py-1"
            >
              <span className="min-w-0 truncate">
                {i === 0 ? '⭐ ' : '🎬 '}
                {c.name}{' '}
                <span className="text-gray-500">
                  ({fmt(c.duration)} · {formatSize(c.size)})
                </span>
              </span>
              <span className="flex shrink-0 gap-2">
                <button
                  type="button"
                  className="text-gray-400 hover:text-white"
                  onClick={() => setPreview(preview === c.name ? null : c.name)}
                >
                  {preview === c.name ? 'Ẩn' : 'Xem'}
                </button>
                <button
                  type="button"
                  className="text-gray-400 hover:text-red-300 disabled:opacity-40"
                  disabled={busy || remove.isPending}
                  title="Bỏ khỏi project (chuyển vào final/_removed_own, không xoá vĩnh viễn)"
                  onClick={() => {
                    if (window.confirm(`Bỏ «${c.name}» khỏi project? (file được chuyển vào thư mục final/_removed_own, không xoá vĩnh viễn)`))
                      remove.mutate(c.name, { onError: (err) => alert(apiErrorText(err)) });
                  }}
                >
                  Bỏ
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
      {preview && (
        <video
          key={preview}
          src={ownClipUrl(projectId, preview)}
          controls
          muted
          className="w-full rounded-md border border-white/10"
        />
      )}
      <p className="text-[11px] text-gray-500">
        ⭐ Video đầu (theo tên file) mở đầu ngay sau thumbnail — khung hình đầu tiên của nó là
        ảnh nền thumbnail (chế độ «Video tự quay»); các video còn lại vào vòng lặp tới hết nhạc. Thêm/bỏ video xong bấm «Ghép video» để làm lại final.
      </p>
    </div>
  );
}
