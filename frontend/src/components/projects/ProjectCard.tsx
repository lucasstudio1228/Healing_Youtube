import { useNavigate } from 'react-router-dom';
import { formatBytes } from '../../api/storage';
import type { Project, ProjectProgress } from '../../types';
import ProjectProgressView, { StatePill } from './ProjectProgressView';

interface Props {
  project: Project;
  onDelete: (project: Project) => void;
  /** Dung lượng thật trên đĩa (undefined = đang tính, null = không đo được). */
  sizeBytes?: number | null;
  /** Chế độ «Chọn nhiều»: bấm thẻ = chọn/bỏ chọn thay vì mở project. */
  selectable?: boolean;
  selected?: boolean;
  onToggle?: (project: Project) => void;
  /** Tình trạng các bước (undefined = đang tải). */
  progress?: ProjectProgress;
  progressUnavailable?: boolean;
}

/** Nút chính đổi chữ theo tình trạng để người mới biết bấm vào làm gì. */
function primaryLabel(state?: string): { text: string; cls: string } {
  if (state === 'blocked' || state === 'error')
    return { text: '⚠️ Mở để xử lý', cls: 'bg-amber-600 hover:bg-amber-500' };
  if (state === 'running' || state === 'queued' || state === 'paused')
    return { text: '👁 Xem tiến độ', cls: 'bg-accent hover:bg-accent-hover' };
  if (state === 'stopped') return { text: '▶ Mở & chạy tiếp', cls: 'bg-accent hover:bg-accent-hover' };
  if (state === 'done') return { text: '🎬 Xem kết quả', cls: 'bg-emerald-700 hover:bg-emerald-600' };
  return { text: '▶ Mở & bắt đầu', cls: 'bg-accent hover:bg-accent-hover' };
}

export default function ProjectCard({
  project,
  onDelete,
  sizeBytes,
  selectable = false,
  selected = false,
  onToggle,
  progress,
  progressUnavailable = false,
}: Props) {
  const navigate = useNavigate();
  const primary = primaryLabel(progress?.state);
  const tags = [project.instrument, project.music_style, project.effective_channel_name]
    .filter((t): t is string => Boolean(t && String(t).trim()));
  return (
    <div
      onClick={selectable ? () => onToggle?.(project) : undefined}
      className={`group flex flex-col rounded-2xl border bg-surface p-4 transition ${
        selected
          ? 'border-red-500/70 ring-1 ring-red-500/50'
          : progress?.state === 'blocked' || progress?.state === 'error'
          ? 'border-amber-500/30 hover:border-amber-400/60'
          : 'border-white/5 hover:border-accent/40'
      } ${selectable ? 'cursor-pointer select-none' : ''}`}
    >
      <div className="mb-1 flex items-start gap-2">
        {selectable && (
          <input
            type="checkbox"
            checked={selected}
            onChange={() => onToggle?.(project)}
            onClick={(e) => e.stopPropagation()}
            className="mt-1 h-4 w-4 shrink-0 accent-red-500"
            aria-label={`Chọn ${project.name}`}
          />
        )}
        <h3 className="min-w-0 flex-1 text-base font-semibold leading-snug text-white" title={project.name}>
          {project.name}
          <span className="ml-1.5 text-xs font-normal text-gray-600">#{project.id}</span>
        </h3>
        <StatePill state={progress?.state} />
      </div>
      {tags.length > 0 && (
        <div className="mb-2 flex flex-wrap gap-1">
          {tags.map((t) => (
            <span key={t} className="rounded-md bg-white/5 px-1.5 py-0.5 text-[11px] text-gray-400">
              {t}
            </span>
          ))}
        </div>
      )}
      <p className="mb-3 line-clamp-2 min-h-[2.25rem] text-xs leading-relaxed text-gray-500">
        {project.description
          || [project.suno_settings?.style_hint && `Style: ${project.suno_settings.style_hint}`,
              project.suno_settings?.exclude_hint && `Exclude: ${project.suno_settings.exclude_hint}`]
            .filter(Boolean).join(' · ')
          || 'Chưa có mô tả'}
      </p>
      <ProjectProgressView progress={progress} unavailable={progressUnavailable} />
      <div className="mb-3 flex flex-wrap gap-x-3 gap-y-1 text-xs text-gray-400">
        <span title="Số bài nhạc trong project">🎵 {project.track_count ?? 0} bài</span>
        <span title="Số bản mix đã render">🎚️ {project.mix_count ?? 0} mix</span>
        {sizeBytes !== null && (
          <span title="Dung lượng dữ liệu của project trên ổ đĩa">
            💾 {sizeBytes === undefined ? '…' : formatBytes(sizeBytes)}
          </span>
        )}
      </div>
      {!selectable && (
        <div className="mt-auto flex gap-2">
          <button
            onClick={() => navigate(`/projects/${project.id}`)}
            className={`flex-1 rounded-lg px-3 py-2 text-sm font-medium text-white ${primary.cls}`}
          >
            {primary.text}
          </button>
          <button
            onClick={() => onDelete(project)}
            className="rounded-lg bg-surface-2 px-3 py-2 text-sm text-gray-400 opacity-60 transition hover:bg-red-600 hover:text-white group-hover:opacity-100"
            title="Chuyển vào Thùng rác (giữ 7 ngày, khôi phục được)"
            aria-label={`Xoá ${project.name}`}
          >
            🗑
          </button>
        </div>
      )}
    </div>
  );
}
