import { Link, useLocation } from 'react-router-dom';
import { useProjectsProgress } from '../../api/projects';
import { useSettings } from '../../api/settings';

interface Props {
  onOpenSettings: () => void;
}

function NavItem({ to, icon, label, active, badge, badgeCls }: {
  to: string; icon: string; label: string; active: boolean; badge?: number; badgeCls?: string;
}) {
  return (
    <Link
      to={to}
      className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
        active ? 'bg-accent/20 text-white' : 'text-gray-400 hover:bg-surface-2 hover:text-white'
      }`}
    >
      <span className="w-5 text-center">{icon}</span>
      <span className="flex-1">{label}</span>
      {!!badge && (
        <span className={`rounded-full px-1.5 text-[11px] font-semibold ${badgeCls}`}>{badge}</span>
      )}
    </Link>
  );
}

export default function Sidebar({ onOpenSettings }: Props) {
  const { pathname } = useLocation();
  const { data: progress } = useProjectsProgress();
  const { data: settings } = useSettings();
  const items = progress?.projects ?? [];
  const running = items.filter((p) => ['running', 'queued', 'paused'].includes(p.state)).length;
  const attention = items.filter((p) => ['blocked', 'error'].includes(p.state)).length;
  const isProjects = pathname === '/' || pathname.startsWith('/projects');

  return (
    <aside className="flex w-56 shrink-0 flex-col border-r border-white/5 bg-surface p-3">
      <Link to="/projects" className="mb-6 flex items-center gap-2 px-2 pt-1 text-white">
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-base">🎵</span>
        <span className="leading-tight">
          <span className="block text-sm font-bold">MeditationMixer</span>
          <span className="block text-[10px] text-gray-500">Nhạc thiền → video YouTube</span>
        </span>
      </Link>

      <nav className="flex flex-col gap-1">
        <NavItem to="/projects" icon="📁" label="Dự án" active={isProjects}
                 badge={attention || undefined} badgeCls="bg-amber-500 text-black" />
        <NavItem to="/guide" icon="🧭" label="Hướng dẫn" active={pathname.startsWith('/guide')} />
        <button
          onClick={onOpenSettings}
          className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium text-gray-400 transition-colors hover:bg-surface-2 hover:text-white"
        >
          <span className="w-5 text-center">⚙️</span>
          <span className="flex-1">Cài đặt</span>
          {settings && !settings.has_api_key && (
            <span className="h-2 w-2 rounded-full bg-yellow-400" title="Chưa cấu hình API key" />
          )}
        </button>
      </nav>

      {/* Tóm tắt nhanh — nhìn là biết có gì đang chạy / cần mình xử lý */}
      {items.length > 0 && (
        <div className="mt-6 space-y-1.5 rounded-xl border border-white/5 bg-background/60 p-3 text-xs">
          <p className="mb-1 font-semibold uppercase tracking-wide text-gray-500">Tình hình</p>
          <p className="flex justify-between text-gray-400">
            <span>⏳ Đang chạy</span><b className="text-violet-200">{running}</b>
          </p>
          <Link to="/projects?filter=problem"
                className={`flex justify-between rounded ${attention ? 'text-amber-300 hover:underline' : 'text-gray-400'}`}>
            <span>⚠️ Cần xử lý</span><b>{attention}</b>
          </Link>
          <p className="flex justify-between text-gray-400">
            <span>✅ Hoàn thành</span>
            <b className="text-emerald-300">{items.filter((p) => p.state === 'done').length}</b>
          </p>
        </div>
      )}

      <div className="mt-auto px-2 text-[10px] leading-relaxed text-gray-600">
        Chạy trên máy · WAV không nén
        <br />
        YouTube chỉ lưu <b className="text-gray-500">bản nháp</b>
      </div>
    </aside>
  );
}
