import { useState } from 'react';
import type { ReactNode } from 'react';
import Sidebar from './Sidebar';
import TaskBar from './TaskBar';
import { BrowserAlertPopup, BrowserControl } from './BrowserControl';
import { SettingsModal } from '../settings/SettingsModal';

interface Props {
  title: ReactNode;
  /** Dòng nhỏ phía trên tiêu đề (vd «Dự án / #106»). */
  breadcrumb?: ReactNode;
  /** Dòng giải thích ngắn dưới tiêu đề. */
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}

export default function AppShell({ title, breadcrumb, subtitle, actions, children }: Props) {
  const [settingsOpen, setSettingsOpen] = useState(false);

  return (
    <div className="flex h-full flex-col bg-background">
      <div className="flex min-h-0 flex-1">
        <Sidebar onOpenSettings={() => setSettingsOpen(true)} />
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-white/5 px-6 py-3">
            <div className="min-w-0">
              {breadcrumb && <div className="mb-0.5 text-xs text-gray-500">{breadcrumb}</div>}
              <h1 className="truncate text-xl font-semibold text-white">{title}</h1>
              {subtitle && <p className="mt-0.5 text-xs text-gray-500">{subtitle}</p>}
            </div>
            <div className="flex flex-wrap items-center justify-end gap-2">
              {actions}
              <BrowserControl />
            </div>
          </header>
          <main id="main-scroll" className="flex-1 overflow-auto px-6 py-5">{children}</main>
        </div>
      </div>
      {/* Luôn hiện tác vụ đang chạy dù đang xem project nào */}
      <TaskBar />
      {/* Trình duyệt chạy ngầm cần người dùng xử lý → popup Hiện/Đóng */}
      <BrowserAlertPopup />

      <SettingsModal open={settingsOpen} onClose={() => setSettingsOpen(false)} />
    </div>
  );
}
