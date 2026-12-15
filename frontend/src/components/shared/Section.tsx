import { useState } from 'react';
import type { ReactNode } from 'react';

interface Props {
  title: ReactNode;
  children: ReactNode;
  /** Biểu tượng nhỏ trước tiêu đề. */
  icon?: string;
  /** Một dòng giải thích ngắn dưới tiêu đề (cho người mới). */
  hint?: ReactNode;
  /** Có thể thu gọn/mở ra (mục nâng cao). */
  collapsible?: boolean;
  /** Trạng thái ban đầu khi collapsible (mặc định đóng). */
  defaultOpen?: boolean;
  /** Nhớ trạng thái đóng/mở qua lần mở sau (localStorage). */
  storageKey?: string;
  /** Tóm tắt hiện cạnh tiêu đề khi đang thu gọn (vd «Model: latest»). */
  summary?: ReactNode;
  /** Nhãn nhỏ cạnh tiêu đề: «Nâng cao», «Bắt buộc»… */
  badge?: string;
  /** Nhấn mạnh mục chính của trang. */
  highlight?: boolean;
  className?: string;
}

const STORE = 'section-open:';

/** Khối nội dung chuẩn của mọi trang: tiêu đề + gợi ý + (tuỳ chọn) thu gọn. */
export default function Section({
  title, children, icon, hint, collapsible = false, defaultOpen = false, storageKey,
  summary, badge, highlight = false, className = '',
}: Props) {
  const [open, setOpen] = useState<boolean>(() => {
    if (!collapsible) return true;
    const saved = storageKey ? localStorage.getItem(STORE + storageKey) : null;
    return saved === null ? defaultOpen : saved === '1';
  });
  const toggle = () => {
    const next = !open;
    setOpen(next);
    if (storageKey) localStorage.setItem(STORE + storageKey, next ? '1' : '0');
  };

  const head = (
    <>
      <span className="flex min-w-0 items-center gap-2">
        {icon && <span className="shrink-0 text-base leading-none">{icon}</span>}
        <span className="truncate text-sm font-semibold text-gray-100">{title}</span>
        {badge && (
          <span className="shrink-0 rounded-full border border-white/10 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-gray-400">
            {badge}
          </span>
        )}
      </span>
      {collapsible && (
        <span className="ml-auto flex min-w-0 items-center gap-2">
          {!open && summary && (
            <span className="truncate text-xs text-gray-500">{summary}</span>
          )}
          <span className={`shrink-0 text-gray-500 transition-transform ${open ? 'rotate-90' : ''}`}>
            ›
          </span>
        </span>
      )}
    </>
  );

  return (
    <section
      className={`rounded-2xl border bg-surface ${
        highlight ? 'border-accent/40 shadow-lg shadow-accent/5' : 'border-white/5'
      } ${className}`}
    >
      {collapsible ? (
        <button
          type="button"
          onClick={toggle}
          aria-expanded={open}
          className="flex w-full items-center gap-3 rounded-2xl px-4 py-3 text-left hover:bg-white/[0.02]"
        >
          {head}
        </button>
      ) : (
        <div className="flex items-center gap-3 px-4 pt-4">{head}</div>
      )}
      {open && (
        <div className={collapsible ? 'border-t border-white/5 px-4 pb-4 pt-3' : 'px-4 pb-4 pt-2'}>
          {hint && <p className="mb-3 text-xs leading-relaxed text-gray-500">{hint}</p>}
          {children}
        </div>
      )}
    </section>
  );
}
