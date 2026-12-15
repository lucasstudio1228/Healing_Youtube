// Phối khí + BPM chọn khi tạo project (2026-12-01): 1 nhạc cụ chủ đạo (mặc định)
// | mỗi bài 1 nhạc cụ khác (xoay vòng theo lượt Create) | dàn nhạc giao hưởng.
// BPM: Tự động theo thể loại hoặc cố định (đổi trực tiếp «Tempo: N BPM» trong
// prompt Suno, mỗi bài lệch ±3). Luôn kèm gợi ý chậm / bình thường / nhanh.
import { useEffect, useMemo } from 'react';
import { useInstrumentCatalog } from '../../api/projects';
import NumberInput from '../common/NumberInput';

const BPM_MIN = 40;   // = backend project_settings.BPM_MIN / BPM_MAX
const BPM_MAX = 160;
import type { Arrangement, BpmGuideEntry, GenreOption, TempoLevel } from '../../types';

export interface ArrangementValue {
  arrangement: Arrangement;
  rotateInstruments: string[];
  rotateCustom: boolean; // false = tự theo gợi ý của thể loại / nhạc cụ
  bpm: number;           // 0 = Tự động
}

const GENRE_VI: Record<string, string> = {
  sleep: 'Ngủ sâu',
  meditation: 'Thiền',
  zen: 'Zen / phương Đông',
  ambient: 'Ambient',
  spa: 'Spa / thư giãn',
  lofi: 'Lofi',
  focus: 'Focus',
  relaxing: 'Relaxing',
  cafe: 'Cafe jazz / bossa',
  orchestral: 'Dàn nhạc giao hưởng',
};

const LEVEL_ICON: Record<TempoLevel, string> = { slow: '🐢', normal: '🚶', fast: '🏃' };

// Giống music_spec.find_genre: bỏ dấu, chuẩn hoá, khớp từ khoá nguyên cụm.
const fold = (s: string) =>
  (s || '')
    .normalize('NFKD')
    .replace(/[^\x00-\x7f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();

export function findGenre(style: string, genres: GenreOption[]): GenreOption | undefined {
  const n = ` ${fold(style)} `;
  return (
    genres.find((g) => (g.match ?? []).some((m) => n.includes(` ${fold(m)} `))) ??
    genres.find((g) => g.key === 'meditation')
  );
}

export function levelOf(entry: BpmGuideEntry | undefined, bpm: number): TempoLevel | null {
  if (!entry || !bpm) return null;
  const [s, n, f] = entry.levels;
  if (bpm < s.min || bpm > f.max) return null;
  if (bpm < n.min) return 'slow';
  if (bpm <= n.max) return 'normal';
  return 'fast';
}

const same = (a: string, b: string) => fold(a) === fold(b);

export default function ArrangementBpmFields({
  value,
  onChange,
  instrument,
  musicStyle,
  creates,
  parts = ['modes', 'rotation', 'bpm'],
  framed = true,
}: {
  value: ArrangementValue;
  onChange: (patch: Partial<ArrangementValue>) => void;
  instrument: string;
  musicStyle: string;
  creates: number; // số lượt Create dự kiến (để báo mỗi nhạc cụ được mấy lượt)
  /** Phần hiển thị — form tạo project đặt thẻ phối khí cạnh ô nhạc cụ, BPM ở dưới. */
  parts?: ('modes' | 'rotation' | 'bpm')[];
  /** false = không vẽ khung + tiêu đề (nhúng vào khối khác). */
  framed?: boolean;
}) {
  const has = (p: 'modes' | 'rotation' | 'bpm') => parts.includes(p);
  const { data: catalog } = useInstrumentCatalog();
  const genres = catalog?.genres ?? [];
  const guide = catalog?.bpm_guide ?? [];
  const genre = findGenre(musicStyle, genres);
  const genreGuide = guide.find((g) => g.genre === genre?.key);
  const orchGuide = guide.find((g) => g.genre === 'orchestral');
  const activeGuide =
    value.arrangement === 'orchestral' ? orchGuide ?? genreGuide : genreGuide;

  const viOf = (label: string) =>
    catalog?.instruments.find((i) => same(i.label, label))?.vi ?? label;

  // Gợi ý xoay vòng: nhạc cụ của project đứng đầu + gợi ý theo thể loại.
  const suggestion = useMemo(() => {
    const out: string[] = [];
    const lead = instrument.trim();
    const leadOpt = catalog?.instruments.find((i) => same(i.label, lead) || same(i.vi, lead));
    if (lead) out.push(leadOpt?.label ?? lead);
    for (const r of genre?.rotation ?? []) {
      if (!out.some((o) => same(o, r))) out.push(r);
    }
    return out.slice(0, 4);
  }, [instrument, genre, catalog]);

  // Chưa tự chỉnh danh sách → luôn bám gợi ý (đổi nhạc cụ / thể loại thì đổi theo).
  useEffect(() => {
    if (value.arrangement !== 'rotate' || value.rotateCustom) return;
    if (suggestion.join('|') !== value.rotateInstruments.join('|'))
      onChange({ rotateInstruments: suggestion });
  }, [value.arrangement, value.rotateCustom, suggestion, value.rotateInstruments, onChange]);

  const box = 'rounded-lg border border-white/10 bg-background/40 p-3';
  const head = 'mb-2 text-xs font-semibold uppercase tracking-wide text-gray-300';
  const lab = 'mb-1 block text-[11px] uppercase tracking-wide text-gray-500';
  const inp =
    'w-full rounded-lg border border-white/10 bg-background px-3 py-2 text-sm text-white outline-none focus:border-accent';

  const leadVi = instrument.trim() ? viOf(instrument.trim()) : 'nhạc cụ đã chọn';
  const soloVi = instrument.trim()
    ? viOf(instrument.trim())
    : `${viOf(genre?.orchestra_solo ?? 'Piano')} (tự chọn theo thể loại)`;
  const modes: { key: Arrangement; icon: string; title: string; desc: string }[] = [
    { key: 'single', icon: '🎹', title: '1 nhạc cụ chủ đạo',
      desc: `Mọi bài đều do ${leadVi} dẫn giai điệu (mặc định).` },
    { key: 'rotate', icon: '🔄', title: 'Mỗi bài 1 nhạc cụ khác',
      desc: 'Không cần chọn 1 nhạc cụ: mỗi lượt Create đổi nhạc cụ dẫn giai điệu theo vòng.' },
    { key: 'orchestral', icon: '🎻', title: 'Dàn nhạc giao hưởng',
      desc: `Dây, gỗ, kèn, harp cùng chơi; ${soloVi} là giọng solo nổi bật.` },
  ];

  const rot = value.rotateInstruments;
  const setRot = (list: string[]) => onChange({ rotateInstruments: list, rotateCustom: true });
  const addable = (catalog?.instruments ?? []).filter((i) => !rot.some((r) => same(r, i.label)));
  const perInstrument = rot.length ? Math.floor(creates / rot.length) : 0;

  const lv = levelOf(activeGuide, value.bpm);
  const outOfRange = value.bpm > 0 && activeGuide && !lv;
  const genreName = (g?: BpmGuideEntry) => (g ? GENRE_VI[g.genre] ?? g.label : '');

  const guideCard = (g: BpmGuideEntry) => (
    <div key={g.genre} className="rounded-md border border-white/10 bg-black/20 p-2">
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-gray-200">{genreName(g)}</span>
        <button
          type="button"
          className={`rounded px-2 py-0.5 text-[11px] ${
            value.bpm === g.suggest
              ? 'bg-accent text-white'
              : 'bg-accent/15 text-accent hover:bg-accent/25'
          }`}
          onClick={() => onChange({ bpm: g.suggest })}
          title="Dùng BPM đề xuất"
        >
          ⭐ Đề xuất {g.suggest} BPM
        </button>
      </div>
      <div className="grid grid-cols-3 gap-1.5">
        {g.levels.map((l) => {
          const mid = Math.round((l.min + l.max) / 2);
          const active = value.bpm > 0 && levelOf(g, value.bpm) === l.level;
          return (
            <button
              key={l.level}
              type="button"
              onClick={() => onChange({ bpm: mid })}
              className={`rounded-md border px-1.5 py-1 text-center text-[11px] transition ${
                active
                  ? 'border-accent bg-accent/20 text-white'
                  : 'border-white/10 text-gray-300 hover:border-white/30'
              }`}
              title={`Đặt ${mid} BPM`}
            >
              <span className="block">{LEVEL_ICON[l.level]} {l.label}</span>
              <span className="block text-gray-400">{l.min}–{l.max}</span>
            </button>
          );
        })}
      </div>
      <p className="mt-1.5 text-[10px] leading-snug text-gray-500">{g.note}</p>
    </div>
  );

  return (
    <div className={framed ? box : ''}>
      {framed && (
        <p className={head}>
          {has('modes') ? '🎼 Phối khí & BPM (prompt Suno)' : '🥁 BPM (prompt Suno)'}
        </p>
      )}

      {has('modes') && <>
      <span className={lab}>Phối khí</span>
      <div className="grid grid-cols-3 gap-2">
        {modes.map((m) => (
          <button
            key={m.key}
            type="button"
            onClick={() => onChange({ arrangement: m.key })}
            className={`rounded-lg border p-2 text-left transition ${
              value.arrangement === m.key
                ? 'border-accent bg-accent/15'
                : 'border-white/10 hover:border-white/30'
            }`}
          >
            <span className="block text-sm text-white">{m.icon} {m.title}</span>
            <span className="mt-0.5 block text-[10px] leading-snug text-gray-400">{m.desc}</span>
          </button>
        ))}
      </div>
      </>}

      {has('rotation') && value.arrangement === 'rotate' && (
        <div className={has('modes') ? 'mt-3' : ''}>
          <span className={lab}>Nhạc cụ xoay vòng * (≥ 2, theo thứ tự lượt Create)</span>
          <div className="flex flex-wrap items-center gap-1.5">
            {rot.map((r, i) => (
              <span
                key={r}
                className="flex items-center gap-1 rounded-full border border-white/15 bg-white/5 px-2 py-0.5 text-xs text-gray-200"
              >
                <span className="text-gray-500">{i + 1}.</span> {viOf(r)}
                <button
                  type="button"
                  className="ml-0.5 text-gray-500 hover:text-red-300 disabled:opacity-30"
                  disabled={rot.length <= 2}
                  onClick={() => setRot(rot.filter((x) => x !== r))}
                  title={rot.length <= 2 ? 'Cần ít nhất 2 nhạc cụ' : 'Bỏ'}
                >
                  ×
                </button>
              </span>
            ))}
            {rot.length < 8 && addable.length > 0 && (
              <select
                className="rounded-full border border-white/15 bg-background px-2 py-0.5 text-xs text-gray-300"
                value=""
                onChange={(e) => e.target.value && setRot([...rot, e.target.value])}
              >
                <option value="">+ Thêm nhạc cụ</option>
                {addable.map((i) => (
                  <option key={i.key} value={i.label}>{i.vi}</option>
                ))}
              </select>
            )}
            {value.rotateCustom && (
              <button
                type="button"
                className="text-[11px] text-accent hover:underline"
                onClick={() => onChange({ rotateCustom: false })}
              >
                ↺ Theo gợi ý thể loại
              </button>
            )}
          </div>
          <p className="mt-1 text-[10px] text-gray-500">
            {creates} lượt Create → mỗi nhạc cụ ≈ {Math.max(1, perInstrument)} lượt (2 bài/lượt).
            {rot.length > creates && ' Danh sách dài hơn số lượt Create — nhạc cụ cuối sẽ không được dùng.'}
            {' '}QC nhạc cụ chấm từng bài theo đúng nhạc cụ của lượt đó. Nhân vật trong
            ảnh/clip cầm nhạc cụ <b>đầu tiên</b> ({rot[0] ? viOf(rot[0]) : '—'}).
          </p>
        </div>
      )}

      {has('rotation') && value.arrangement === 'orchestral' && (
        <p className="mt-2 text-[10px] text-gray-500">
          Dàn nhạc nhiều nhạc cụ nên bỏ qua QC «chỉ 1 nhạc cụ»; Exclude chỉ loại vocals, trống
          nặng, EDM, guitar điện, synth lead.
        </p>
      )}

      {has('bpm') && <>
      <div className={`${has('modes') ? 'mt-3 ' : ''}grid grid-cols-[auto,1fr] items-end gap-3`}>
        <div>
          <span className={lab}>BPM</span>
          <div className="flex gap-3 pt-1 text-sm text-gray-200">
            <label className="flex cursor-pointer items-center gap-1.5">
              <input type="radio" checked={value.bpm === 0} onChange={() => onChange({ bpm: 0 })} />
              Tự động
            </label>
            <label className="flex cursor-pointer items-center gap-1.5">
              <input
                type="radio"
                checked={value.bpm > 0}
                onChange={() => onChange({ bpm: activeGuide?.suggest ?? 70 })}
              />
              Cố định
            </label>
          </div>
        </div>
        {value.bpm > 0 ? (
          <label className="block">
            {/* Không kẹp khi đang gõ (gõ «9» từng bị ép thành 40, xoá trống → 0 = nhảy
                sang Tự động); rời ô / Enter mới kẹp về 40–160, để trống = giữ số cũ. */}
            <NumberInput
              min={BPM_MIN}
              max={BPM_MAX}
              className={inp}
              value={value.bpm}
              fallback={value.bpm}
              onChange={(n) => onChange({ bpm: n })}
            />
          </label>
        ) : (
          <p className="pb-1 text-[11px] text-gray-500">
            AI chọn trong khoảng {genre ? `${genre.bpm[0]}–${genre.bpm[1]}` : 'của thể loại'} BPM,
            mỗi bài lệch nhẹ cho đa dạng.
          </p>
        )}
      </div>
      {value.bpm > 0 && activeGuide && (
        <p className={`mt-1 text-[11px] ${outOfRange ? 'text-amber-300/80' : 'text-gray-400'}`}>
          {lv
            ? `${value.bpm} BPM = ${LEVEL_ICON[lv]} ${activeGuide.levels.find((l) => l.level === lv)?.label} cho ${genreName(activeGuide)}`
            : `⚠️ ${value.bpm} BPM nằm ngoài khoảng khuyến nghị cho ${genreName(activeGuide)} (${activeGuide.levels[0].min}–${activeGuide.levels[2].max})`}
          {' '}· mỗi bài lệch ±3 BPM, đổi trực tiếp «Tempo» trong prompt Suno.
        </p>
      )}

      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        {genreGuide && guideCard(genreGuide)}
        {value.arrangement === 'orchestral' && orchGuide && orchGuide !== genreGuide &&
          guideCard(orchGuide)}
      </div>
      <details className="mt-2">
        <summary className="cursor-pointer text-[11px] text-gray-400 hover:text-gray-200">
          📋 Bảng BPM gợi ý cho mọi thể loại
        </summary>
        <table className="mt-1.5 w-full text-[11px] text-gray-300">
          <thead>
            <tr className="text-left text-gray-500">
              <th className="py-0.5 font-normal">Thể loại</th>
              <th className="font-normal">🐢 Chậm</th>
              <th className="font-normal">🚶 Bình thường</th>
              <th className="font-normal">🏃 Nhanh</th>
              <th className="font-normal">⭐</th>
            </tr>
          </thead>
          <tbody>
            {guide.map((g) => (
              <tr
                key={g.genre}
                className={`border-t border-white/5 ${g === activeGuide ? 'text-white' : ''}`}
                title={g.note}
              >
                <td className="py-0.5">{genreName(g)}</td>
                {g.levels.map((l) => (
                  <td key={l.level}>{l.min}–{l.max}</td>
                ))}
                <td>
                  <button
                    type="button"
                    className="text-accent hover:underline"
                    onClick={() => onChange({ bpm: g.suggest })}
                  >
                    {g.suggest}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
      </>}
    </div>
  );
}
