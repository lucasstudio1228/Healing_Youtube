import { useRef, useState } from 'react';

/** Đuôi file từ chuỗi accept (".mp4,.mov,video/*" → [".mp4", ".mov"]). */
export function extsFromAccept(accept: string): string[] {
  return accept
    .split(',')
    .map((s) => s.trim().toLowerCase())
    .filter((s) => s.startsWith('.'));
}

export function matchesExts(name: string, exts: string[]): boolean {
  if (!exts.length) return true;
  const n = name.toLowerCase();
  return exts.some((e) => n.endsWith(e));
}

// ── Đọc file từ thao tác kéo thả (cả thư mục, đệ quy) ─────────────────────
type Entry = {
  isFile: boolean;
  isDirectory: boolean;
  name: string;
  file?: (ok: (f: File) => void, err: (e: unknown) => void) => void;
  createReader?: () => { readEntries: (ok: (e: Entry[]) => void, err: (e: unknown) => void) => void };
};

function entryFiles(entry: Entry): Promise<File[]> {
  if (entry.isFile && entry.file) {
    return new Promise((res) => entry.file!((f) => res([f]), () => res([])));
  }
  if (entry.isDirectory && entry.createReader) {
    const reader = entry.createReader();
    return new Promise((res) => {
      const all: Entry[] = [];
      // readEntries trả từng đợt (~100 mục) → đọc tới khi rỗng.
      const next = () =>
        reader.readEntries(
          async (batch) => {
            if (batch.length) {
              all.push(...batch);
              next();
            } else {
              const nested = await Promise.all(all.map(entryFiles));
              res(nested.flat());
            }
          },
          () => res([])
        );
      next();
    });
  }
  return Promise.resolve([]);
}

export async function filesFromDrop(dt: DataTransfer): Promise<File[]> {
  const items = [...(dt.items ?? [])];
  const entries = items
    .map((it) => (it.kind === 'file' ? (it as any).webkitGetAsEntry?.() as Entry | null : null))
    .filter(Boolean) as Entry[];
  if (entries.length) return (await Promise.all(entries.map(entryFiles))).flat();
  return [...(dt.files ?? [])];
}

function byName(a: File, b: File) {
  const pa = (a as any).webkitRelativePath || a.name;
  const pb = (b as any).webkitRelativePath || b.name;
  return pa.localeCompare(pb, undefined, { numeric: true, sensitivity: 'base' });
}

/** Chọn file theo 3 cách: «Chọn file» (1 hoặc nhiều), «Chọn thư mục» (lấy mọi
 *  file đúng loại trong thư mục, kể cả thư mục con) hoặc KÉO THẢ file/thư mục.
 *  File sai loại bị bỏ qua (báo số lượng). */
export default function FileDropZone({
  accept,
  multiple = true,
  disabled = false,
  onFiles,
  title,
  hint,
  compact = false,
}: {
  accept: string;
  multiple?: boolean;
  disabled?: boolean;
  onFiles: (files: File[]) => void;
  title?: string;
  hint?: string;
  compact?: boolean;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const dirRef = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const exts = extsFromAccept(accept);

  function deliver(raw: File[]) {
    const ok = raw.filter((f) => matchesExts(f.name, exts)).sort(byName);
    const skipped = raw.length - ok.length;
    const picked = multiple ? ok : ok.slice(0, 1);
    if (!picked.length) {
      setNote(
        raw.length
          ? `Không có file đúng loại (${exts.join(', ')}) — đã bỏ qua ${raw.length} file.`
          : 'Không đọc được file nào.'
      );
      return;
    }
    setNote(
      skipped > 0 ? `Đã bỏ qua ${skipped} file không đúng loại.` : null
    );
    onFiles(picked);
  }

  const btn =
    'rounded-md bg-accent/30 px-2.5 py-1 text-xs text-white hover:bg-accent/50 disabled:pointer-events-none disabled:opacity-50';

  return (
    <div
      onDragOver={(e) => {
        if (disabled) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = 'copy';
        setOver(true);
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false);
      }}
      onDrop={async (e) => {
        e.preventDefault();
        setOver(false);
        if (disabled) return;
        deliver(await filesFromDrop(e.dataTransfer));
      }}
      className={`rounded-lg border border-dashed text-center transition-colors ${
        compact ? 'px-2 py-2' : 'px-3 py-3'
      } ${
        over
          ? 'border-accent bg-accent/15'
          : 'border-white/15 bg-background/40 hover:border-white/30'
      } ${disabled ? 'opacity-50' : ''}`}
    >
      <input
        ref={fileRef}
        type="file"
        multiple={multiple}
        accept={accept}
        className="hidden"
        onChange={(e) => {
          deliver([...(e.target.files ?? [])]);
          e.target.value = '';
        }}
      />
      <input
        ref={dirRef}
        type="file"
        multiple
        className="hidden"
        {...({ webkitdirectory: '', directory: '' } as Record<string, string>)}
        onChange={(e) => {
          deliver([...(e.target.files ?? [])]);
          e.target.value = '';
        }}
      />
      {title && <p className="mb-1 text-xs font-medium text-gray-200">{title}</p>}
      <p className="text-[11px] text-gray-400">
        ⤓ Kéo thả {multiple ? 'file hoặc cả thư mục' : '1 file'} vào đây, hoặc
      </p>
      <div className="mt-1.5 flex flex-wrap justify-center gap-2">
        <button type="button" className={btn} disabled={disabled} onClick={() => fileRef.current?.click()}>
          📄 Chọn file{multiple ? ' (1 hoặc nhiều)' : ''}
        </button>
        {multiple && (
          <button type="button" className={btn} disabled={disabled} onClick={() => dirRef.current?.click()}>
            📁 Chọn thư mục
          </button>
        )}
      </div>
      {hint && <p className="mt-1.5 text-[10px] text-gray-500">{hint}</p>}
      {note && <p className="mt-1 text-[11px] text-amber-300/80">{note}</p>}
    </div>
  );
}
