// Ô nhập số KHÔNG ép giá trị trong lúc gõ (2026-12-02): trước đây mỗi phím bị
// kẹp ngay về [min, max] nên gõ «4» thành 30, gõ tiếp thành 1200… Giờ giữ chuỗi
// nháp, chỉ báo giá trị khi số hợp lệ nằm trong khoảng; rời ô / Enter thì kẹp
// về khoảng và hiện lại số chuẩn.
import { useEffect, useRef, useState } from 'react';

const fmt = (v: number, decimals: number) =>
  Number.isFinite(v) ? String(Number(v.toFixed(decimals))) : '';

export default function NumberInput({
  value, onChange, min, max, step = 1, decimals = 0, fallback, className, disabled,
}: {
  value: number;
  onChange: (n: number) => void;
  min: number;
  max: number;
  step?: number;
  /** Số chữ số thập phân cho phép (0 = số nguyên). */
  decimals?: number;
  /** Giá trị khi để trống / không hợp lệ lúc rời ô (mặc định = min). */
  fallback?: number;
  className?: string;
  disabled?: boolean;
}) {
  const [draft, setDraft] = useState(() => fmt(value, decimals));
  const editing = useRef(false);

  // Giá trị đổi từ bên ngoài (tải cấu hình, đổi project) → cập nhật ô khi không gõ.
  useEffect(() => {
    if (!editing.current) setDraft(fmt(value, decimals));
  }, [value, decimals]);

  const parse = (s: string) => Number(s.trim().replace(',', '.'));
  const round = (n: number) => Number(n.toFixed(decimals));

  const commit = () => {
    editing.current = false;
    const n = parse(draft);
    const v = draft.trim() && Number.isFinite(n)
      ? Math.max(min, Math.min(max, round(n)))
      : (fallback ?? min);
    setDraft(fmt(v, decimals));
    if (v !== value) onChange(v);
  };

  return (
    <input
      type="text"
      inputMode={decimals ? 'decimal' : 'numeric'}
      className={className}
      value={draft}
      disabled={disabled}
      onFocus={() => { editing.current = true; }}
      onChange={(e) => {
        const s = e.target.value;
        if (!/^\d*([.,]\d*)?$/.test(s)) return;          // chỉ nhận chữ số + 1 dấu thập phân
        if (!decimals && /[.,]/.test(s)) return;
        editing.current = true;
        setDraft(s);
        const n = parse(s);
        if (s.trim() && Number.isFinite(n) && n >= min && n <= max) onChange(round(n));
      }}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
        if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
          e.preventDefault();
          const base = Number.isFinite(parse(draft)) && draft.trim() ? parse(draft) : value;
          const v = Math.max(min, Math.min(max, round(base + (e.key === 'ArrowUp' ? step : -step))));
          setDraft(fmt(v, decimals));
          onChange(v);
        }
      }}
    />
  );
}

/** Thời lượng lưu bằng GIÂY nhưng nhập bằng PHÚT (bước 0,5 phút). */
export function MinutesInput({
  seconds, onChange, minSeconds, maxSeconds, fallbackSeconds, className, disabled,
}: {
  seconds: number;
  onChange: (seconds: number) => void;
  minSeconds: number;
  maxSeconds: number;
  fallbackSeconds?: number;
  className?: string;
  disabled?: boolean;
}) {
  return (
    <NumberInput
      value={seconds / 60}
      onChange={(m) => onChange(Math.round(m * 60))}
      min={minSeconds / 60}
      max={maxSeconds / 60}
      step={0.5}
      decimals={2}
      fallback={fallbackSeconds !== undefined ? fallbackSeconds / 60 : undefined}
      className={className}
      disabled={disabled}
    />
  );
}

/** «3 phút 30 giây» — hiển thị kèm ô phút cho dễ đọc. */
export function fmtMinutes(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return r ? `${m} phút ${r} giây` : `${m} phút`;
}
