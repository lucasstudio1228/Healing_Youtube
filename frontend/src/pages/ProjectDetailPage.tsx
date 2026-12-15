import { useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import AppShell from '../components/layout/AppShell';
import TrackList from '../components/tracks/TrackList';
import TrackQcPanel from '../components/tracks/TrackQcPanel';
import AddTracksPanel from '../components/tracks/AddTracksPanel';
import MixSettingsPanel from '../components/mixes/MixSettingsPanel';
import MixProgressModal from '../components/mixes/MixProgressModal';
import MixHistoryList from '../components/mixes/MixHistoryList';
import ProjectFormModal from '../components/projects/ProjectFormModal';
import RenameProjectDialog from '../components/projects/RenameProjectDialog';
import ConfirmDialog from '../components/shared/ConfirmDialog';
import { StemPanel } from '../components/stems/StemPanel';
import { StemSectionHeader } from '../components/stems/StemSectionHeader';
import { ApplyAllPanel } from '../components/stems/ApplyAllPanel';
import { StemPlayerBar } from '../components/stems/StemPlayerBar';
import VideoPanel from '../components/video/VideoPanel';
import SunoPanel from '../components/suno/SunoPanel';
import WorkflowStatusBar from '../components/shared/WorkflowStatusBar';
import Section from '../components/shared/Section';
import { StatePill, StepTrack } from '../components/projects/ProjectProgressView';
import { useStemPlayer } from '../hooks/useStemPlayer';
import { useProject, useProjectsProgress, useUpdateProject } from '../api/projects';
import { useTracks, useDeleteTrack } from '../api/tracks';
import { useMixes, useCreateMix, useDeleteMix } from '../api/mixes';
import type { Mix, MixCreate, ProgressStep } from '../types';

type Tab = 'audio' | 'suno' | 'video';

/** 3 tab = 3 chặng của quy trình; mỗi tab gộp các bước tương ứng. */
const TABS: { key: Tab; num: string; title: string; hint: string; steps: string[] }[] = [
  { key: 'suno', num: '1', title: 'Tạo nhạc', hint: 'Suno sáng tác các bài nhạc', steps: ['music'] },
  { key: 'audio', num: '2', title: 'Ghép nhạc', hint: 'Kiểm tra bài & mix thành 1 file dài', steps: ['mix'] },
  { key: 'video', num: '3', title: 'Video & YouTube', hint: 'Ảnh → clip → video → nháp YouTube → Short',
    steps: ['images', 'clips', 'final', 'youtube', 'short'] },
];

/** Trạng thái gộp của 1 chặng từ các bước con. */
function phaseState(steps: ProgressStep[]): { text: string; cls: string } {
  if (steps.length === 0) return { text: '', cls: 'text-gray-500' };
  const has = (st: string) => steps.some((s) => s.state === st);
  if (has('error')) return { text: '● Lỗi', cls: 'text-red-300' };
  if (has('blocked')) return { text: '● Cần xử lý', cls: 'text-amber-300' };
  if (has('running') || has('queued')) return { text: '● Đang chạy', cls: 'text-violet-200' };
  if (has('paused')) return { text: '● Tạm dừng', cls: 'text-amber-200' };
  if (steps.every((s) => s.state === 'done' || s.state === 'skipped')) return { text: '✓ Xong', cls: 'text-emerald-300' };
  if (steps.some((s) => s.state === 'done') || has('waiting') || has('stopped'))
    return { text: '◐ Làm dở', cls: 'text-amber-200' };
  return { text: '○ Chưa làm', cls: 'text-gray-500' };
}

export default function ProjectDetailPage() {
  const { id } = useParams();
  const projectId = Number(id);

  const { data: project, isLoading } = useProject(projectId);
  const { data: tracks } = useTracks(projectId);
  const { data: mixes } = useMixes(projectId);
  const updateProject = useUpdateProject(projectId);
  const deleteTrack = useDeleteTrack(projectId);
  const createMix = useCreateMix(projectId);
  const deleteMix = useDeleteMix(projectId);

  const [searchParams] = useSearchParams();
  const urlTab = searchParams.get('tab') as Tab | null;
  const [tab, setTab] = useState<Tab>(urlTab ?? 'suno');
  // Bấm tác vụ ở thanh dưới đáy → /projects/:id?tab=… → mở đúng tab.
  useEffect(() => {
    if (urlTab === 'suno' || urlTab === 'audio' || urlTab === 'video') setTab(urlTab);
  }, [urlTab, projectId]);
  // Chuyển tab → tải lại track + mix (chuỗi tự động Suno → import → Mix chạy
  // ở backend; cache cũ làm tab Audio trống dù DB đã có đủ track).
  const qc = useQueryClient();
  useEffect(() => {
    qc.invalidateQueries({ queryKey: ['tracks', projectId] });
    qc.invalidateQueries({ queryKey: ['mixes', projectId] });
  }, [tab, projectId, qc]);
  // Đổi tab → về đầu trang (không giữ vị trí cuộn của tab trước).
  useEffect(() => {
    document.getElementById('main-scroll')?.scrollTo({ top: 0 });
  }, [tab]);
  const [editing, setEditing] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [activeMixId, setActiveMixId] = useState<number | null>(null);
  const [mixToDelete, setMixToDelete] = useState<Mix | null>(null);
  const [startError, setStartError] = useState<string | null>(null);

  const [playerState, playerControls] = useStemPlayer();
  const { data: progressData } = useProjectsProgress();
  const progress = progressData?.projects.find((p) => p.project_id === projectId);

  function handlePlayTrack(trackId: number) {
    if (playerState.activeTrackId === trackId && playerState.isPlaying) {
      playerControls.pause();
    } else if (playerState.activeTrackId === trackId && !playerState.isPlaying) {
      playerControls.resume();
    } else {
      playerControls.play(trackId);
    }
  }

  if (isLoading || !project) {
    return (
      <AppShell title="Project" breadcrumb={<Link to="/projects" className="hover:text-white">Dự án</Link>}>
        <p className="text-gray-400">Đang tải…</p>
      </AppShell>
    );
  }

  const trackList = tracks ?? [];
  const mixList = mixes ?? [];

  function startMix(settings: MixCreate) {
    setStartError(null);
    createMix.mutate(settings, {
      onSuccess: (mix) => setActiveMixId(mix.id),
      onError: (err: any) =>
        setStartError(err?.response?.data?.detail ?? 'Không bắt đầu mix được'),
    });
  }

  const tags = [project.instrument, project.music_style, project.effective_channel_name].filter(Boolean);

  return (
    <AppShell
      title={
        <span className="flex min-w-0 items-center gap-2">
          <span className="truncate">{project.name}</span>
          <span className="shrink-0 text-sm font-normal text-gray-500">#{project.id}</span>
          {progress && <StatePill state={progress.state} />}
        </span>
      }
      breadcrumb={<Link to="/projects" className="hover:text-white">← Dự án</Link>}
      subtitle={tags.length > 0 ? tags.join(' · ') : undefined}
      actions={
        <>
          <button
            onClick={() => setRenaming(true)}
            title="Đổi tên project + chữ tiêu đề trên thumbnail/intro"
            className="rounded-lg bg-surface-2 px-3 py-2 text-sm text-gray-200 hover:bg-white/10"
          >
            ✏️ Đổi tên
          </button>
          <button
            onClick={() => setEditing(true)}
            title="Sửa nhạc cụ, thể loại, kênh, thời lượng… đã chọn lúc tạo project"
            className="rounded-lg bg-surface-2 px-3 py-2 text-sm text-gray-200 hover:bg-white/10"
          >
            ⚙ Sửa thông số
          </button>
        </>
      }
    >
      {/* Dính trên cùng: tiến độ cả project + 3 chặng (tab) theo đúng thứ tự quy trình */}
      <div className="sticky -top-5 z-20 -mx-6 -mt-5 mb-5 border-b border-white/5 bg-background/95 px-6 pb-3 pt-4 backdrop-blur">
        {progress && (
          <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2">
            <StepTrack steps={progress.steps} />
            <p className="min-w-0 flex-1 truncate text-xs text-gray-400" title={progress.summary}>
              {progress.summary}
            </p>
          </div>
        )}
        <div className="grid grid-cols-3 gap-2" role="tablist">
          {TABS.map((t) => {
            const active = tab === t.key;
            const st = phaseState((progress?.steps ?? []).filter((s) => t.steps.includes(s.key)));
            return (
              <button
                key={t.key}
                role="tab"
                aria-selected={active}
                onClick={() => setTab(t.key)}
                className={`flex items-center gap-3 rounded-xl border px-3 py-2 text-left transition ${
                  active ? 'border-accent bg-accent/15' : 'border-white/5 bg-surface hover:border-white/15'
                }`}
              >
                <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-sm font-bold ${
                  active ? 'bg-accent text-white' : 'bg-surface-2 text-gray-400'
                }`}>
                  {t.num}
                </span>
                <span className="min-w-0">
                  <span className="flex items-center gap-2">
                    <span className={`truncate text-sm font-semibold ${active ? 'text-white' : 'text-gray-200'}`}>{t.title}</span>
                    {st.text && <span className={`shrink-0 text-[11px] ${st.cls}`}>{st.text}</span>}
                  </span>
                  <span className="hidden truncate text-[11px] text-gray-500 md:block">{t.hint}</span>
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {tab === 'audio' && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {trackList.length > 0 && (
            <div className="lg:col-span-2">
              <Section icon="🔍" title="Kiểm tra từng bài"
                       hint="Tool tự chấm từng bài (quá ngắn, lẫn nhạc cụ, rè…). Bài đỏ có thể tạo lại bằng Suno, bài ổn bấm «✓ Ổn».">
                <TrackQcPanel projectId={projectId} />
              </Section>
            </div>
          )}
          {/* Left column: Tracks */}
          <div className="space-y-4">
            <Section icon="🎵" title={`Danh sách bài (${trackList.length})`}>
              <TrackList tracks={trackList} onDelete={(tid) => deleteTrack.mutate(tid)} />
            </Section>
            <Section icon="➕" title="Thêm bài từ máy" collapsible storageKey="detail-add-tracks"
                     defaultOpen={trackList.length === 0}
                     summary="Tải lên file nhạc có sẵn (không cần Suno)">
              <AddTracksPanel
                projectId={projectId}
                onGoToVideo={() => setTab('video')}
              />
            </Section>

            {trackList.length > 0 && (
              <Section icon="🎛️" title="Tách stem (giọng/trống/bass/khác)" badge="Nâng cao"
                       collapsible storageKey="detail-stems" summary="Không bắt buộc">
                <div className="space-y-2">
                  <StemSectionHeader projectId={projectId} />

                  <ApplyAllPanel projectId={projectId} />

                  <p className="text-xs text-gray-600">
                    ⚡ RTX 3060 · ~5–10 phút/track (chất lượng tối đa: shifts=5, overlap 0.5) · htdemucs_ft · -16 LUFS
                  </p>
                  <p className="text-xs text-gray-600">
                    🔄 Chạy nền — không ảnh hưởng render mix
                  </p>

                  <div className="space-y-1 max-h-[500px] overflow-y-auto
                                  pr-1 custom-scrollbar">
                    {trackList.map((track) => (
                      <StemPanel
                        key={track.id}
                        trackId={track.id}
                        trackName={track.filename}
                        isActiveTrack={playerState.activeTrackId === track.id}
                        isPlaying={playerState.isPlaying}
                        onPlayTrack={handlePlayTrack}
                        onSetVolume={playerControls.setVolume}
                      />
                    ))}
                  </div>
                </div>
              </Section>
            )}
          </div>

          {/* Right column: Mix settings + history */}
          <div className="space-y-4">
            <Section icon="🎚️" title="Ghép thành 1 file dài (Mix)" highlight
                     hint="Chọn thời lượng & độ chuyển bài rồi bấm bắt đầu. FULL AUTO đã tự làm bước này.">
              <MixSettingsPanel
                trackCount={trackList.length}
                disabled={createMix.isPending}
                onStart={startMix}
                savedDuration={project?.mix_duration_minutes}
                savedCrossfade={project?.mix_crossfade_seconds}
                onSave={(d, c) =>
                  updateProject.mutate({ mix_duration_minutes: d, mix_crossfade_seconds: c })
                }
                savedSampleRate={project?.mix_sample_rate}
                savedBitDepth={project?.mix_bit_depth}
                onSaveFormat={(sr, bd) =>
                  updateProject.mutate({ mix_sample_rate: sr, mix_bit_depth: bd })
                }
              />
              {startError && (
                <p className="mt-2 text-xs text-red-400">{startError}</p>
              )}
            </Section>
            <Section icon="🗂️" title={`Các bản mix đã làm (${mixList.length})`}>
              <MixHistoryList mixes={mixList} onDelete={setMixToDelete} />
            </Section>
          </div>
        </div>
      )}

      {tab === 'suno' && <SunoPanel projectId={projectId} />}

      {tab === 'video' && <VideoPanel projectId={projectId} />}

      {editing && (
        <ProjectFormModal
          open={editing}
          initial={project}
          saving={updateProject.isPending}
          onSubmit={(data) =>
            updateProject.mutate(data, {
              onSuccess: () => setEditing(false),
              onError: (err: any) =>
                window.alert(err?.response?.data?.detail ?? 'Không lưu được project.'),
            })
          }
          onClose={() => setEditing(false)}
        />
      )}

      <RenameProjectDialog
        open={renaming}
        projectId={projectId}
        currentName={project.name}
        onClose={() => setRenaming(false)}
        onJobStarted={() => setTab('video')}
      />

      {activeMixId !== null && (
        <MixProgressModal
          mixId={activeMixId}
          projectId={projectId}
          onClose={() => setActiveMixId(null)}
        />
      )}

      <ConfirmDialog
        open={mixToDelete !== null}
        title="Xoá bản mix"
        message={`Xoá "${mixToDelete?.title}" và file kết quả của nó?`}
        confirmLabel="Xoá"
        danger
        onConfirm={() => {
          if (mixToDelete) deleteMix.mutate(mixToDelete.id);
          setMixToDelete(null);
        }}
        onCancel={() => setMixToDelete(null)}
      />

      <WorkflowStatusBar projectId={projectId} onReopenMix={setActiveMixId} />

      {playerState.activeTrackId !== null && (
        <StemPlayerBar
          trackName={
            trackList.find(t => t.id === playerState.activeTrackId)?.filename ?? ""
          }
          isPlaying={playerState.isPlaying}
          isLoading={playerState.isLoading}
          currentTime={playerState.currentTime}
          duration={playerState.duration}
          error={playerState.error}
          onPlay={() => playerControls.play(playerState.activeTrackId!)}
          onPause={playerControls.pause}
          onResume={playerControls.resume}
          onStop={playerControls.stop}
          onSeek={playerControls.seek}
        />
      )}
    </AppShell>
  );
}
