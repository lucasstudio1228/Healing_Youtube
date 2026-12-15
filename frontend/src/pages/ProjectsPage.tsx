import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import AppShell from '../components/layout/AppShell';
import BatchProgressBar from '../components/projects/BatchProgressBar';
import ProjectCard from '../components/projects/ProjectCard';
import ProjectFormModal from '../components/projects/ProjectFormModal';
import StorageCleanupModal from '../components/projects/StorageCleanupModal';
import TrashModal from '../components/projects/TrashModal';
import ConfirmDialog from '../components/shared/ConfirmDialog';
import { StatePill } from '../components/projects/ProjectProgressView';
import {
  useActiveBatch,
  useBulkDeleteProjects,
  useCreateBatch,
  useCreateProject,
  useDeleteProject,
  useOrganizeFolders,
  useProjects,
  useProjectsProgress,
  useTrash,
} from '../api/projects';
import { formatBytes, useProjectDiskUsage } from '../api/storage';
import { uploadOwnClips } from '../api/video';
import type { Project } from '../types';
import {
  STATUS_FILTERS,
  groupByBatch,
  groupByDate,
  matchesSearch,
  sectionSummary,
  statusOf,
  type StatusFilter,
  type ViewMode,
} from '../components/projects/projectGroups';

// Lô chạy rất lâu (hàng giờ) → nhớ key qua reload để vẫn theo dõi được tiến độ.
const BATCH_KEY_STORAGE = 'activeBatchKey';
// Cách xem danh sách (theo ngày / theo lô) — nhớ qua lần mở sau.
const VIEW_MODE_STORAGE = 'projectsViewMode';
// Đã tắt khung «Mới dùng lần đầu?» trên trang Dự án.
const WELCOME_STORAGE = 'welcomeDismissed';

/** Ô thống kê bấm được để lọc danh sách. */
const TILES: { f: StatusFilter; label: string; icon: string; cls: string }[] = [
  { f: 'all', label: 'Tất cả', icon: '📁', cls: 'text-gray-100' },
  { f: 'doing', label: 'Đang chạy', icon: '⏳', cls: 'text-violet-200' },
  { f: 'problem', label: 'Cần xử lý', icon: '⚠️', cls: 'text-amber-300' },
  { f: 'half', label: 'Làm dở', icon: '⏸', cls: 'text-amber-200' },
  { f: 'done', label: 'Hoàn thành', icon: '✅', cls: 'text-emerald-300' },
  { f: 'new', label: 'Chưa chạy', icon: '🆕', cls: 'text-gray-300' },
];

/** Menu gom các thao tác quản lý ít dùng (dọn dẹp, thùng rác, xoá nhiều…). */
function ManageMenu({ items }: { items: { label: string; hint?: string; onClick: () => void; hidden?: boolean }[] }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="whitespace-nowrap rounded-lg border border-white/10 px-3 py-2 text-sm text-gray-300 hover:border-white/20 hover:text-white"
      >
        🧰 Quản lý ▾
      </button>
      {open && (
        <div className="absolute right-0 z-30 mt-1 w-72 overflow-hidden rounded-xl border border-white/10 bg-surface-2 py-1 shadow-xl">
          {items.filter((i) => !i.hidden).map((i) => (
            <button
              key={i.label}
              onClick={() => { setOpen(false); i.onClick(); }}
              className="block w-full px-4 py-2 text-left hover:bg-white/5"
            >
              <span className="block text-sm text-gray-100">{i.label}</span>
              {i.hint && <span className="block text-[11px] text-gray-500">{i.hint}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function ProjectsPage() {
  const { data: projects, isLoading } = useProjects();
  const createProject = useCreateProject();
  const navigate = useNavigate();
  const createBatch = useCreateBatch();
  const deleteProject = useDeleteProject();
  const bulkDelete = useBulkDeleteProjects();
  const { data: usage, error: usageError } = useProjectDiskUsage();
  const [showForm, setShowForm] = useState(false);
  // Tải video tự quay lên project vừa tạo (null = không tải).
  const [uploadStatus, setUploadStatus] = useState<string | null>(null);
  const [showCleanup, setShowCleanup] = useState(false);
  const [showTrash, setShowTrash] = useState(false);
  const { data: progressData, error: progressError } = useProjectsProgress();
  const { data: trashData } = useTrash();
  const progressOf = (id: number) => progressData?.projects.find((x) => x.project_id === id);
  const trashCount = trashData?.items.length ?? 0;
  const retentionDays = trashData?.retention_days ?? 7;
  const [toDelete, setToDelete] = useState<Project | null>(null);
  // Chế độ «Chọn nhiều» để xoá hàng loạt.
  const [selectMode, setSelectMode] = useState(false);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [confirmBulk, setConfirmBulk] = useState(false);
  const [batchKey, setBatchKey] = useState<string | null>(() =>
    localStorage.getItem(BATCH_KEY_STORAGE)
  );
  // Tìm kiếm + lọc tình trạng + cách gom nhóm (theo ngày / theo lô) — như tool Cover nhạc.
  const [search, setSearch] = useState('');
  const [searchParams, setSearchParams] = useSearchParams();
  const urlFilter = searchParams.get('filter') as StatusFilter | null;
  const [statusFilter, setStatusFilterState] = useState<StatusFilter>(
    urlFilter && STATUS_FILTERS.some(([f]) => f === urlFilter) ? urlFilter : 'all');
  // Link «Cần xử lý» ở thanh bên → /projects?filter=problem
  useEffect(() => {
    if (urlFilter && STATUS_FILTERS.some(([f]) => f === urlFilter)) setStatusFilterState(urlFilter);
  }, [urlFilter]);
  const setStatusFilter = (f: StatusFilter) => {
    setStatusFilterState(f);
    if (searchParams.get('filter')) setSearchParams({}, { replace: true });
  };
  const [welcome, setWelcome] = useState(() => localStorage.getItem(WELCOME_STORAGE) !== '1');
  const attention = (projects ?? []).filter((p) => statusOf(progressOf(p.id)) === 'problem');
  const [viewMode, setViewMode] = useState<ViewMode>(() =>
    localStorage.getItem(VIEW_MODE_STORAGE) === 'batch' ? 'batch' : 'date'
  );
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const organize = useOrganizeFolders();
  const [confirmOrganize, setConfirmOrganize] = useState(false);
  const shown = (projects ?? []).filter((p) =>
    matchesSearch(p, search)
    && (statusFilter === 'all' || statusOf(progressOf(p.id)) === statusFilter));
  const statusCount = (f: StatusFilter) =>
    (projects ?? []).filter((p) => matchesSearch(p, search)
      && (f === 'all' || statusOf(progressOf(p.id)) === f)).length;
  const sections = viewMode === 'batch' ? groupByBatch(shown) : groupByDate(shown);

  function changeViewMode(mode: ViewMode) {
    localStorage.setItem(VIEW_MODE_STORAGE, mode);
    setViewMode(mode);
    setCollapsed(new Set());
  }

  function toggleSection(key: string) {
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  function selectSection(list: Project[]) {
    setSelected((prev) => {
      const next = new Set(prev);
      const all = list.every((p) => next.has(p.id));
      list.forEach((p) => (all ? next.delete(p.id) : next.add(p.id)));
      return next;
    });
  }

  // Server đang chạy lô khác lô đang hiện (vd request tạo lô timeout nên chưa lưu
  // key) → tự chuyển thanh tiến độ sang lô đang chạy thật.
  const { data: active } = useActiveBatch();
  const activeKey = active?.batch_key ?? null;
  useEffect(() => {
    if (activeKey && activeKey !== batchKey) {
      localStorage.setItem(BATCH_KEY_STORAGE, activeKey);
      setBatchKey(activeKey);
    }
  }, [activeKey, batchKey]);

  function dismissBatch() {
    localStorage.removeItem(BATCH_KEY_STORAGE);
    setBatchKey(null);
  }

  const sizeOf = (id: number) => usage?.projects?.[String(id)];
  const selectedProjects = (projects ?? []).filter((p) => selected.has(p.id));
  const selectedBytes = selectedProjects.reduce((sum, p) => sum + (sizeOf(p.id) ?? 0), 0);

  function toggle(project: Project) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(project.id)) next.delete(project.id);
      else next.add(project.id);
      return next;
    });
  }

  function exitSelectMode() {
    setSelectMode(false);
    setSelected(new Set());
  }

  function runBulkDelete() {
    const ids = selectedProjects.map((p) => p.id);
    setConfirmBulk(false);
    deleteProject.reset();
    bulkDelete.mutate(ids, {
      // Bỏ chọn những project đã xoá xong; project lỗi/bận vẫn được chọn để thử lại.
      onSuccess: (res) =>
        setSelected((prev) => {
          const next = new Set(prev);
          res.results.forEach((r) => r.ok && next.delete(r.id));
          return next;
        }),
    });
  }

  const bulkError =
    (bulkDelete.error as any)?.response?.data?.detail ??
    (bulkDelete.error as Error | null)?.message ??
    null;
  const bulkWarnings = (bulkDelete.data?.results ?? []).flatMap((r) =>
    (r.warnings ?? []).map((w) => `«${r.name}»: ${w}`)
  );

  const batchError =
    (createBatch.error as any)?.response?.data?.detail ??
    (createBatch.error as Error | null)?.message ??
    null;

  return (
    <AppShell
      title="Dự án"
      subtitle="Mỗi project = 1 video: nhạc → mix → ảnh → clip → video → nháp YouTube → Short."
      actions={
        <div className="flex flex-wrap justify-end gap-2">
          <ManageMenu
            items={[
              { label: `🗑 Thùng rác${trashCount > 0 ? ` (${trashCount})` : ''}`,
                hint: `Project đã xoá được giữ ${retentionDays} ngày — khôi phục hoặc xoá vĩnh viễn`,
                onClick: () => setShowTrash(true) },
              { label: selectMode ? '✕ Thoát chế độ chọn nhiều' : '☑ Chọn nhiều project để xoá',
                hint: 'Đánh dấu nhiều thẻ rồi chuyển vào Thùng rác một lần',
                onClick: () => (selectMode ? exitSelectMode() : setSelectMode(true)),
                hidden: !projects || projects.length === 0 },
              { label: '🧹 Dọn dữ liệu thừa',
                hint: 'Quét mix cũ, file tạm, dữ liệu project đã xoá… để giải phóng ổ đĩa',
                onClick: () => setShowCleanup(true) },
              { label: organize.isPending ? '📁 Đang sắp xếp thư mục…' : '📁 Sắp xếp thư mục theo tháng',
                hint: 'Xếp thư mục trên máy thành media/<năm-tháng>/<ngày tên project (#id)>',
                onClick: () => { if (!organize.isPending) { organize.reset(); setConfirmOrganize(true); } },
                hidden: !projects || projects.length === 0 },
            ]}
          />
          {selectMode && (
            <button
              onClick={exitSelectMode}
              className="whitespace-nowrap rounded-lg bg-red-600/80 px-3 py-2 text-sm text-white hover:bg-red-600"
            >
              ✕ Thoát chọn
            </button>
          )}
          <button
            onClick={() => setShowForm(true)}
            className="whitespace-nowrap rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-accent/20 hover:bg-accent-hover"
          >
            + Tạo project mới
          </button>
        </div>
      }
    >
      {batchKey && (
        <BatchProgressBar batchKey={batchKey} onDismiss={dismissBatch} />
      )}
      {welcome && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-2xl border border-accent/30 bg-accent/10 p-4">
          <span className="text-2xl">👋</span>
          <div className="min-w-0 flex-1 text-sm">
            <p className="font-semibold text-white">Mới dùng lần đầu?</p>
            <p className="text-gray-300">
              Bấm <b>+ Tạo project mới</b> → điền ý tưởng → chọn <b>✨ FULL AUTO</b>. Tool tự làm nhạc,
              video và lưu bản nháp YouTube. Xem <Link to="/guide" className="text-violet-200 underline">hướng dẫn 2 phút</Link>.
            </p>
          </div>
          <button
            onClick={() => { localStorage.setItem(WELCOME_STORAGE, '1'); setWelcome(false); }}
            className="rounded-lg px-3 py-1.5 text-xs text-gray-400 hover:bg-white/10 hover:text-white"
          >
            Đã hiểu, ẩn đi
          </button>
        </div>
      )}
      {organize.error && (
        <p role="alert" className="mb-3 text-sm text-red-300">
          {(organize.error as any)?.response?.data?.detail ?? (organize.error as Error).message}
        </p>
      )}
      {organize.data && (
        <div role="status" className="mb-3 rounded-lg bg-surface-2/60 p-3 text-sm">
          <p className="text-emerald-300">
            📁 Đã xếp {organize.data.moved.length} thư mục vào đúng tháng
            {organize.data.already > 0 && <> · {organize.data.already} thư mục đã đúng chỗ từ trước</>}
            {organize.data.no_files > 0 && <> · {organize.data.no_files} project chưa có file</>}.
          </p>
          {organize.data.skipped.map((s) => (
            <p key={s.id} className="text-amber-300">Chưa xếp được «{s.name}»: {s.reason}</p>
          ))}
          {organize.data.skipped.length > 0 && (
            <p className="text-gray-400">Đóng các cửa sổ đang mở file của project đó rồi bấm lại là xếp nốt.</p>
          )}
        </div>
      )}
      {usageError && (
        <p className="mb-3 text-sm text-amber-300">
          💾 Chưa đo được dung lượng: {(usageError as Error).message}
        </p>
      )}
      {selectMode && (
        <div className="sticky top-0 z-20 mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-red-500/30 bg-surface/95 p-3 backdrop-blur">
          <span className="text-sm text-gray-200">
            Đã chọn <b className="text-white">{selectedProjects.length}</b> project
            {selectedProjects.length > 0 && <> (≈ {formatBytes(selectedBytes)})</>}
          </span>
          <button
            onClick={() => setSelected(new Set(shown.map((p) => p.id)))}
            className="rounded-lg px-3 py-1.5 text-sm text-gray-300 hover:bg-surface-2"
          >
            Chọn tất cả
          </button>
          <button
            onClick={() => setSelected(new Set())}
            className="rounded-lg px-3 py-1.5 text-sm text-gray-300 hover:bg-surface-2"
          >
            Bỏ chọn
          </button>
          <button
            onClick={() => setConfirmBulk(true)}
            disabled={selectedProjects.length === 0 || bulkDelete.isPending}
            className="ml-auto rounded-lg bg-red-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
          >
            {bulkDelete.isPending
              ? 'Đang chuyển vào Thùng rác…'
              : `🗑 Xoá ${selectedProjects.length} project`}
          </button>
        </div>
      )}
      {bulkError && <p role="alert" className="mb-4 text-red-300">{bulkError}</p>}
      {bulkDelete.data && (
        <div role="status" className="mb-4 rounded-lg bg-surface-2/60 p-3 text-sm">
          <p className="text-emerald-300">
            {bulkDelete.data.trashed === false
              ? <>Đã xoá vĩnh viễn {bulkDelete.data.deleted} project, giải phóng {formatBytes(bulkDelete.data.freed_bytes)}.</>
              : <>Đã chuyển {bulkDelete.data.deleted} project vào 🗑 Thùng rác — tự xoá vĩnh viễn sau{' '}
                  {bulkDelete.data.retention_days ?? retentionDays} ngày, khôi phục được trong thời gian đó.</>}
          </p>
          {bulkDelete.data.results.filter((r) => !r.ok).map((r) => (
            <p key={r.id} className="text-red-300">Không xoá được «{r.name}»: {r.error}</p>
          ))}
          {bulkWarnings.length > 0 && (
            <div className="mt-1 text-amber-300">
              Một số thư mục đang bị khoá nên còn nằm tại chỗ (vẫn được khôi phục / dọn cùng project):
              {bulkWarnings.map((w) => <p key={w}>{w}</p>)}
            </div>
          )}
        </div>
      )}
      {deleteProject.error && <p role="alert" className="mb-4 text-red-300">
        {(deleteProject.error as any)?.response?.data?.detail ?? deleteProject.error.message}
      </p>}
      {deleteProject.data?.trashed && <p role="status" className="mb-4 text-sm text-emerald-300">
        Đã chuyển project vào 🗑 Thùng rác — tự xoá vĩnh viễn sau {retentionDays} ngày, mở
        «Thùng rác» để khôi phục.
      </p>}
      {deleteProject.data?.warnings?.length > 0 && <div role="alert" className="mb-4 text-amber-300">
        {deleteProject.data?.trashed
          ? 'Một số thư mục đang bị khoá nên còn nằm tại chỗ (vẫn được khôi phục / dọn cùng project):'
          : 'Project đã xoá khỏi danh sách nhưng còn file chờ dọn:'}
        {deleteProject.data.warnings.map((warning: string) => <p key={warning}>{warning}</p>)}
      </div>}
      {isLoading ? (
        <p className="text-gray-400">Đang tải…</p>
      ) : !projects || projects.length === 0 ? (
        <div className="mx-auto mt-12 max-w-lg rounded-2xl border border-white/5 bg-surface p-8 text-center">
          <p className="mb-2 text-4xl">🎵</p>
          <p className="mb-1 text-lg font-semibold text-white">Chưa có project nào</p>
          <p className="mb-5 text-sm text-gray-400">
            Mỗi project tạo ra 1 video nhạc thiền hoàn chỉnh. Chỉ cần nhập ý tưởng — tool lo phần còn lại.
          </p>
          <button
            onClick={() => setShowForm(true)}
            className="rounded-lg bg-accent px-5 py-2.5 text-sm font-semibold text-white hover:bg-accent-hover"
          >
            + Tạo project đầu tiên
          </button>
          <p className="mt-4 text-xs text-gray-500">
            Lần đầu dùng? Đọc <Link to="/guide" className="text-violet-300 hover:underline">🧭 Hướng dẫn</Link> trước để chuẩn bị đăng nhập.
          </p>
        </div>
      ) : (
        <>
        {/* Ô thống kê — bấm để lọc */}
        <div className="mb-4 grid grid-cols-3 gap-2 md:grid-cols-6">
          {TILES.map((t) => {
            const active = statusFilter === t.f;
            const n = statusCount(t.f);
            return (
              <button
                key={t.f}
                onClick={() => setStatusFilter(active && t.f !== 'all' ? 'all' : t.f)}
                className={`rounded-xl border px-3 py-2.5 text-left transition ${
                  active ? 'border-accent bg-accent/15' : 'border-white/5 bg-surface hover:border-white/15'
                } ${t.f === 'problem' && n > 0 && !active ? 'border-amber-500/40' : ''}`}
                title={`Lọc: ${t.label}`}
              >
                <span className={`block text-xl font-semibold tabular-nums ${t.cls}`}>{n}</span>
                <span className="block truncate text-xs text-gray-400">{t.icon} {t.label}</span>
              </button>
            );
          })}
        </div>

        {/* Việc cần bạn làm — nằm trên cùng để không bị sót */}
        {attention.length > 0 && statusFilter !== 'problem' && (
          <div className="mb-4 rounded-2xl border border-amber-500/30 bg-amber-500/5 p-3">
            <p className="mb-2 flex items-center gap-2 text-sm font-semibold text-amber-200">
              ⚠️ {attention.length} project đang chờ bạn xử lý
              <span className="text-xs font-normal text-amber-200/70">
                — thường là đăng nhập hết hạn hoặc trang web hỏi xác minh. Mở project để xem.
              </span>
            </p>
            <div className="space-y-1">
              {attention.slice(0, 5).map((p) => (
                <button
                  key={p.id}
                  onClick={() => navigate(`/projects/${p.id}`)}
                  className="flex w-full items-center gap-3 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-white/5"
                >
                  <StatePill state={progressOf(p.id)?.state} />
                  <span className="shrink-0 font-medium text-gray-100">{p.name}</span>
                  <span className="min-w-0 flex-1 truncate text-xs text-gray-400">
                    {progressOf(p.id)?.summary}
                  </span>
                  <span className="shrink-0 text-xs text-amber-200">Mở →</span>
                </button>
              ))}
              {attention.length > 5 && (
                <button onClick={() => setStatusFilter('problem')}
                        className="px-2 text-xs text-amber-200 hover:underline">
                  Xem cả {attention.length} project →
                </button>
              )}
            </div>
          </div>
        )}

        <div className="mb-4 flex flex-wrap items-center gap-2">
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="🔍 Tìm tên project, nhạc cụ, thể loại, kênh, #id…"
            className="w-full rounded-lg border border-white/10 bg-background px-3 py-2 text-sm text-white placeholder:text-gray-500 focus:border-accent focus:outline-none sm:w-80"
          />
          {statusFilter !== 'all' && (
            <button onClick={() => setStatusFilter('all')}
                    className="rounded-lg bg-accent/15 px-3 py-1.5 text-xs text-violet-200 hover:bg-accent/25">
              Đang lọc: {STATUS_FILTERS.find(([f]) => f === statusFilter)?.[1]} ✕
            </button>
          )}
          {usage && (
            <span className="text-xs text-gray-500" title="Tổng dữ liệu các project trên ổ đĩa">
              💾 {formatBytes(usage.total_bytes)}
            </span>
          )}
          <div className="ml-auto flex rounded-lg border border-white/10 bg-background p-0.5">
            {([['date', '📅 Theo ngày'], ['batch', '📦 Theo lô']] as const).map(([m, label]) => (
              <button
                key={m}
                type="button"
                onClick={() => changeViewMode(m)}
                className={`rounded-md px-3 py-1 text-xs font-medium ${
                  viewMode === m ? 'bg-accent text-white' : 'text-gray-400 hover:bg-white/10 hover:text-white'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        {shown.length === 0 && (
          <p className="mt-10 text-center text-sm text-gray-400">
            Không có project nào khớp tìm kiếm / bộ lọc.
          </p>
        )}
        <div className="space-y-5">
          {sections.map((section) => {
            const isClosed = collapsed.has(section.key);
            const allPicked = section.projects.every((p) => selected.has(p.id));
            return (
              <section key={section.key}>
                <div className="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-white/10 pb-1.5">
                  <button
                    type="button"
                    onClick={() => toggleSection(section.key)}
                    className="flex items-center gap-2 text-left text-sm font-semibold text-gray-100 hover:text-white"
                    title={isClosed ? 'Mở nhóm' : 'Thu gọn nhóm'}
                  >
                    <span className="w-3 text-gray-500">{isClosed ? '▸' : '▾'}</span>
                    {section.title}
                  </button>
                  <span className="text-xs text-gray-400">
                    {sectionSummary(section.projects, progressOf)}
                  </span>
                  {selectMode && (
                    <button
                      type="button"
                      onClick={() => selectSection(section.projects)}
                      className="ml-auto rounded px-2 py-0.5 text-xs text-gray-300 hover:bg-surface-2"
                    >
                      {allPicked ? 'Bỏ chọn nhóm này' : 'Chọn cả nhóm này'}
                    </button>
                  )}
                </div>
                {!isClosed && (
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    {section.projects.map((p) => (
                      <ProjectCard
                        key={p.id}
                        project={p}
                        onDelete={setToDelete}
                        sizeBytes={usageError ? null : usage ? sizeOf(p.id) ?? 0 : undefined}
                        selectable={selectMode}
                        selected={selected.has(p.id)}
                        onToggle={toggle}
                        progress={progressOf(p.id)}
                        progressUnavailable={Boolean(progressError)}
                      />
                    ))}
                  </div>
                )}
              </section>
            );
          })}
        </div>
        </>
      )}

      <ProjectFormModal
        open={showForm}
        saving={createProject.isPending}
        batchSaving={createBatch.isPending}
        batchError={batchError}
        uploadStatus={uploadStatus}
        onSubmit={(data, { autoRun, ownFiles }) =>
          createProject.mutate(data, {
            onSuccess: async (p) => {
              if (ownFiles.length) {
                try {
                  await uploadOwnClips(p.id, ownFiles, (done, total, name, pct) =>
                    setUploadStatus(
                      done >= total
                        ? `Đã tải ${total} video tự quay`
                        : `Đang tải video tự quay ${done + 1}/${total}: ${name} — ${pct}%`
                    )
                  );
                } catch (err) {
                  setUploadStatus(null);
                  setShowForm(false);
                  window.alert(
                    'Tải video tự quay lỗi — project đã tạo, hãy thêm lại video ở tab Video. ' +
                      String((err as Error)?.message ?? err)
                  );
                  navigate(`/projects/${p.id}?tab=video`);
                  return;
                }
                setUploadStatus(null);
              }
              setShowForm(false);
              // Tự bấm FULL AUTO / AUTO AUDIO ở tab Suno của project mới.
              if (autoRun) navigate(`/projects/${p.id}?tab=suno&autorun=${autoRun}`);
            },
          })
        }
        onSubmitBatch={(data) =>
          createBatch.mutate(data, {
            onSuccess: (run) => {
              localStorage.setItem(BATCH_KEY_STORAGE, run.batch_key);
              setBatchKey(run.batch_key);
              setShowForm(false);
            },
          })
        }
        onClose={() => {
          if (uploadStatus) return; // đang tải video lên — đợi xong
          createBatch.reset();
          setShowForm(false);
        }}
      />

      <ConfirmDialog
        open={toDelete !== null}
        title="Xoá project"
        message={`Chuyển "${toDelete?.name}" vào Thùng rác? Toàn bộ dữ liệu (ảnh, clip, video final, nhạc, mix, stems, Suno) được dời sang thư mục Trash/ và tự xoá vĩnh viễn sau ${retentionDays} ngày — trong thời gian đó có thể khôi phục.`}
        confirmLabel="🗑 Chuyển vào Thùng rác"
        danger
        onConfirm={() => {
          if (toDelete) {
            bulkDelete.reset();
            deleteProject.mutate(toDelete.id);
          }
          setToDelete(null);
        }}
        onCancel={() => setToDelete(null)}
      />

      {confirmBulk && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div className="flex max-h-[85vh] w-full max-w-lg flex-col rounded-xl bg-surface p-6 shadow-xl">
            <h3 className="mb-2 text-lg font-semibold text-white">
              Xoá {selectedProjects.length} project?
            </h3>
            <p className="mb-3 text-sm text-gray-300">
              Chuyển vào 🗑 Thùng rác cùng TOÀN BỘ dữ liệu (ảnh, clip, video final, mix, stems,
              nhạc Suno…). Tool tự xoá vĩnh viễn sau {retentionDays} ngày — trong thời gian đó có
              thể khôi phục. File nhạc gốc import từ thư mục ngoài không bị đụng tới.
            </p>
            <ul className="mb-3 min-h-0 flex-1 space-y-1 overflow-y-auto rounded-lg bg-surface-2/50 p-3 text-sm text-gray-200">
              {selectedProjects.map((p) => (
                <li key={p.id} className="flex justify-between gap-3">
                  <span>{p.name}</span>
                  <span className="whitespace-nowrap text-gray-400">{formatBytes(sizeOf(p.id))}</span>
                </li>
              ))}
            </ul>
            <p className="mb-4 text-sm text-gray-300">
              Tổng ≈ <b className="text-white">{formatBytes(selectedBytes)}</b> (giải phóng khi
              hết hạn hoặc khi xoá vĩnh viễn trong Thùng rác). Project đang chạy tác vụ sẽ được
              bỏ qua.
            </p>
            <div className="flex justify-end gap-3">
              <button
                onClick={() => setConfirmBulk(false)}
                className="rounded-lg px-4 py-2 text-sm text-gray-300 hover:bg-surface-2"
              >
                Huỷ
              </button>
              <button
                onClick={runBulkDelete}
                className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"
              >
                🗑 Chuyển {selectedProjects.length} project vào Thùng rác
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={confirmOrganize}
        title="📁 Sắp xếp thư mục theo tháng"
        message={'Tool sẽ dời thư mục của các project về dạng:\nmedia/2026-11/2026-11-30 Tên project (#77)\n\nTool tự sửa lại đường dẫn bên trong (nhạc Suno, video final, nháp YouTube) nên project vẫn mở và chạy bình thường; DB được sao lưu trước vào data/backups/. Chỉ làm được khi KHÔNG có tác vụ / lô nào đang chạy. Hãy đóng các cửa sổ Explorer / VLC / trình xem ảnh đang mở thư mục project trước khi bấm.'}
        confirmLabel="📁 Sắp xếp ngay"
        onConfirm={() => {
          setConfirmOrganize(false);
          organize.mutate();
        }}
        onCancel={() => setConfirmOrganize(false)}
      />

      <StorageCleanupModal open={showCleanup} onClose={() => setShowCleanup(false)} />
      <TrashModal open={showTrash} onClose={() => setShowTrash(false)} />
    </AppShell>
  );
}
