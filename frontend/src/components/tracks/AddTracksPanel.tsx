import { useState } from 'react';
import {
  useScanFolder,
  useUploadTrack,
  useDeleteAllTracks,
  pickFolderDialog,
} from '../../api/tracks';
import FileDropZone from '../common/FileDropZone';

const AUDIO_ACCEPT = '.wav,.flac,.mp3,.m4a,.aac,.ogg,.opus,.wma,audio/*';
import type { ScanResult, Track } from '../../types';

interface Props {
  projectId: number;
  onGoToVideo?: () => void;   // chuyển sang tab Video sau khi upload
}

export default function AddTracksPanel({ projectId, onGoToVideo }: Props) {
  const [folder, setFolder] = useState('');
  const [result, setResult] = useState<ScanResult | null>(null);
  const [uploaded, setUploaded] = useState<Track[]>([]);
  const [upProgress, setUpProgress] = useState<string | null>(null);
  const [upErrors, setUpErrors] = useState<string[]>([]);
  const [picking, setPicking] = useState(false);

  const scan = useScanFolder(projectId);
  const upload = useUploadTrack(projectId);
  const deleteAll = useDeleteAllTracks(projectId);

  function runScan(path = folder) {
    if (!path.trim()) return;
    scan.mutate(path.trim(), { onSuccess: (r) => setResult(r) });
  }

  async function browseFolder() {
    setPicking(true);
    try {
      const p = await pickFolderDialog('Chọn thư mục nhạc để scan', folder.trim());
      if (p) {
        setFolder(p);
        runScan(p);
      }
    } catch (err: any) {
      alert(err?.response?.data?.detail ?? 'Không mở được hộp thoại chọn thư mục — hãy gõ đường dẫn.');
    } finally {
      setPicking(false);
    }
  }

  async function uploadFiles(files: File[]) {
    if (!files.length) return;
    setUploaded([]);
    setUpErrors([]);
    const ok: Track[] = [];
    const errs: string[] = [];
    // Tải lần lượt (file dài, tránh nghẽn ổ đĩa); lỗi 1 file không dừng cả lô.
    for (let i = 0; i < files.length; i++) {
      const f = files[i];
      setUpProgress(`Đang tải ${i + 1}/${files.length}: ${f.name}`);
      try {
        ok.push(await upload.mutateAsync(f));
      } catch (err: any) {
        errs.push(`${f.name}: ${err?.response?.data?.detail ?? err?.message ?? 'lỗi'}`);
      }
    }
    setUpProgress(null);
    setUploaded(ok);
    setUpErrors(errs);
  }

  const inputCls =
    'min-w-0 flex-1 rounded-lg border border-white/10 bg-background px-3 py-2 text-sm text-white outline-none focus:border-accent';

  return (
    <div className="space-y-2">
      {/* Quét cả thư mục (nhiều track để mix) */}
      <p className="text-xs text-gray-400">Scan folder (nhiều track để mix)</p>
      <div className="flex gap-2">
        <input
          className={inputCls}
          value={folder}
          onChange={(e) => setFolder(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && runScan()}
          placeholder="D:/Music/Meditation"
        />
        <button
          onClick={browseFolder}
          disabled={picking || scan.isPending}
          title="Mở hộp thoại chọn thư mục của Windows rồi scan luôn"
          className="shrink-0 whitespace-nowrap rounded-lg bg-surface-2 px-3 py-2 text-sm text-gray-200 hover:bg-white/10 disabled:opacity-50"
        >
          {picking ? '⏳…' : '📁 Chọn'}
        </button>
        <button
          onClick={() => runScan()}
          disabled={scan.isPending || !folder.trim()}
          className="shrink-0 whitespace-nowrap rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
        >
          {scan.isPending ? 'Scanning…' : 'Scan'}
        </button>
      </div>

      {scan.isError && (
        <p className="text-xs text-red-400">
          {(scan.error as any)?.response?.data?.detail ?? 'Scan failed'}
        </p>
      )}

      {result && (
        <div className="rounded-lg bg-background/50 p-2 text-xs text-gray-300">
          <span className="text-green-400">{result.added} added</span>
          {result.skipped_duplicates > 0 && (
            <span>, {result.skipped_duplicates} duplicates</span>
          )}
          {result.skipped_errors > 0 && (
            <span className="text-red-400">, {result.skipped_errors} errors</span>
          )}
          {result.warning_lossy && (
            <div className="mt-1 text-yellow-300">
              ⚠️ Contains MP3 (lossy) sources.
            </div>
          )}
        </div>
      )}

      {/* Upload track TỪ MÁY: 1 hoặc nhiều file, cả thư mục, hoặc kéo thả */}
      <div className="border-t border-white/5 pt-3">
        <p className="mb-1 text-xs text-gray-400">
          Upload track (1 track dài → dùng trực tiếp làm nhạc nền video, không cần mix; nhiều
          track → thêm vào danh sách để mix)
        </p>
        <FileDropZone
          accept={AUDIO_ACCEPT}
          disabled={!!upProgress}
          onFiles={uploadFiles}
          hint="Chọn thư mục / kéo thả thư mục → tải mọi file audio trong đó (kể cả thư mục con). Muốn quét tại chỗ không chép file → dùng «Scan folder» ở trên."
        />
        {upProgress && (
          <p className="mt-1 text-xs text-accent">
            ⏫ {upProgress} — file dài có thể mất một lúc…
          </p>
        )}
        {upErrors.length > 0 && (
          <ul className="mt-1 text-xs text-red-400">
            {upErrors.map((e) => (
              <li key={e}>⚠ {e}</li>
            ))}
          </ul>
        )}

        {uploaded.length > 0 && (
          <div className="rounded-lg bg-green-500/10 border border-green-500/30 p-2 mt-2 text-xs">
            {uploaded.map((t) => (
              <div key={t.id} className="text-green-300">
                ✅ Uploaded: {t.filename}
                <span className="text-green-400/70">
                  {' '}
                  ({Math.round(t.duration_seconds / 60)} min
                  {t.is_lossy ? ' · lossy' : ''})
                </span>
              </div>
            ))}
            <div className="text-gray-400 mt-1">
              {uploaded.length === 1
                ? 'Sẽ được dùng làm nhạc nền khi tạo video.'
                : `Đã thêm ${uploaded.length} track — bấm Mix để ghép, hoặc file tải lên sau cùng làm nhạc nền nếu tạo video ngay.`}
            </div>
            {onGoToVideo && (
              <button
                onClick={onGoToVideo}
                className="mt-2 rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white hover:bg-accent-hover"
              >
                🎬 Sang phần Video để tạo video →
              </button>
            )}
          </div>
        )}
      </div>

      <button
        onClick={() => deleteAll.mutate()}
        disabled={deleteAll.isPending}
        className="text-xs text-gray-400 hover:text-red-400 pt-1"
      >
        Delete all tracks
      </button>
    </div>
  );
}
