// Thông số Suno + Mix chọn NGAY khi tạo project (2026-11-30). Lưu theo project:
// tab Suno / Mix Settings và chuỗi tự động (Suno → Mix → Video, lô) dùng đúng
// các số này.
import type { Arrangement, ProjectSunoSettings } from '../../types';
import ArrangementBpmFields, { type ArrangementValue } from './ArrangementBpmFields';
import NumberInput, { MinutesInput, fmtMinutes } from '../common/NumberInput';

export interface CreationSettings {
  model: string;
  targetTracks: number;
  durMin: number;
  durMax: number;
  durMinimum: number;
  allowFallback: boolean;
  autoContinue: boolean;
  mixDuration: number;
  crossfade: number;
  sampleRate: number;
  bitDepth: 24 | 32;
  // Phối khí + BPM (prompt Suno) — xem ArrangementBpmFields.
  arrangement: Arrangement;
  rotateInstruments: string[];
  rotateCustom: boolean;
  bpm: number; // 0 = Tự động theo thể loại
}

// Khớp SunoConfig (backend/video/config.py) + mặc định Mix.
export const DEFAULT_CREATION_SETTINGS: CreationSettings = {
  model: 'latest',
  targetTracks: 15,
  durMin: 180,
  durMax: 300,
  durMinimum: 120,
  allowFallback: false,
  autoContinue: true,
  mixDuration: 120,
  crossfade: 5,
  sampleRate: 0,
  bitDepth: 32,
  arrangement: 'single',
  rotateInstruments: [],
  rotateCustom: false,
  bpm: 0,
};

// Ưu tiên DURATION (2026-12-09): số bài lẻ MỚI = đủ thời lượng mix, không lặp bài.
// Khớp backend/video/suno_service.tracks_for_duration (ước ~150 s/bài,
// mỗi bài đóng góp ≈ 150 − crossfade − 3 s).
export const EST_TRACK_SECONDS = 150;
export const MAX_DURATION_TRACKS = 80;
export function tracksForDuration(minutes: number, crossfade = 5): number {
  const per = Math.max(30, EST_TRACK_SECONDS - Math.max(0, crossfade) - 3);
  const n = Math.ceil((Math.max(0, minutes) * 60) / per);
  return Math.max(1, Math.min(MAX_DURATION_TRACKS, n));
}

export const SAMPLE_RATES = [0, 44100, 48000, 88200, 96000, 176400, 192000];
export const SR_LABEL = (sr: number) => (sr ? `${sr} Hz` : 'Auto (gốc cao nhất)');

export function toSunoSettings(s: CreationSettings): ProjectSunoSettings {
  return {
    preferred_model: s.model.trim() || 'latest',
    target_tracks: tracksForDuration(s.mixDuration, s.crossfade),
    preferred_duration_seconds_min: Math.min(s.durMin, s.durMax),
    preferred_duration_seconds_max: Math.max(s.durMin, s.durMax),
    minimum_duration_seconds: s.durMinimum,
    allow_model_fallback: s.allowFallback,
    auto_continue_workflow: s.autoContinue,
    arrangement: s.arrangement,
    rotate_instruments: s.arrangement === 'rotate' ? s.rotateInstruments : [],
    bpm: s.bpm > 0 ? s.bpm : 0,
  };
}

export default function CreationSettingsFields({
  value,
  onChange,
  batch = false,
  instrument = '',
  musicStyle = '',
}: {
  value: CreationSettings;
  onChange: (v: CreationSettings) => void;
  /** Lô: chuỗi tự chạy do chế độ lô điều khiển → ẩn ô «Tự chạy tiếp». */
  batch?: boolean;
  /** Nhạc cụ + thể loại đang chọn — để gợi ý nhạc cụ xoay vòng và BPM. */
  instrument?: string;
  musicStyle?: string;
}) {
  const set = (patch: Partial<CreationSettings>) => onChange({ ...value, ...patch });
  const tracks = tracksForDuration(value.mixDuration, value.crossfade);
  const arrangement: ArrangementValue = {
    arrangement: value.arrangement,
    rotateInstruments: value.rotateInstruments,
    rotateCustom: value.rotateCustom,
    bpm: value.bpm,
  };
  const box = 'rounded-lg border border-white/10 bg-background/40 p-3';
  const head = 'mb-2 text-xs font-semibold uppercase tracking-wide text-gray-300';
  const lab = 'mb-1 block text-[11px] uppercase tracking-wide text-gray-500';
  const inp =
    'w-full rounded-lg border border-white/10 bg-background px-3 py-2 text-sm text-white outline-none focus:border-accent';
  const hint = 'mt-0.5 block text-[10px] text-gray-500';

  const num = (
    label: string, v: number, lo: number, hi: number, dflt: number,
    on: (n: number) => void, note?: string,
  ) => (
    <label className="block">
      <span className={lab}>{label}</span>
      <NumberInput className={inp} value={v} min={lo} max={hi} fallback={dflt} onChange={on} />
      {note && <span className={hint}>{note}</span>}
    </label>
  );

  // Thời lượng bài: lưu GIÂY (SunoConfig) nhưng nhập PHÚT.
  const mins = (
    label: string, sec: number, lo: number, hi: number, dflt: number,
    on: (n: number) => void, note: string,
  ) => (
    <label className="block">
      <span className={lab}>{label}</span>
      <MinutesInput className={inp} seconds={sec} minSeconds={lo} maxSeconds={hi}
                    fallbackSeconds={dflt} onChange={on} />
      <span className={hint}>= {fmtMinutes(sec)} · {note}</span>
    </label>
  );

  return (
    <div className="space-y-3">
      <div className={box}>
        <p className={head}>🎵 Suno — model &amp; thông số tạo</p>
        <div className="grid grid-cols-2 gap-3">
          <label className="block">
            <span className={lab}>Model ưu tiên</span>
            <input
              className={inp}
              value={value.model}
              placeholder="latest"
              title="latest = model mới nhất của Suno (hiện là v6.1 Pro). Gõ tên cụ thể (vd v6.1, v6-wild) để khoá model."
              onChange={(e) => set({ model: e.target.value })}
            />
          </label>
          <div className="block">
            <span className={lab}>Số bài (tự tính theo Duration)</span>
            <div className={`${inp} cursor-default bg-background/60`} title="Ưu tiên thời lượng mix: đủ bài lẻ MỚI cho cả Duration, không lặp bài">
              ≈ {tracks} bài lẻ mới
            </div>
            <span className={hint}>
              Mix {value.mixDuration}' ÷ ~{EST_TRACK_SECONDS - value.crossfade - 3}s/bài · {Math.ceil(tracks / 2)} lượt Create (giữ cả 2 bài/lượt) · không lặp bài
            </span>
          </div>
          {mins('Thời lượng min (phút)', value.durMin, 30, 1200, 180,
            (n) => set({ durMin: n }), 'ưu tiên (mềm)')}
          {mins('Thời lượng max (phút)', value.durMax, 30, 1200, 300,
            (n) => set({ durMax: n }), 'ưu tiên (mềm)')}
          {mins('Tối thiểu (phút)', value.durMinimum, 30, 1200, 120,
            (n) => set({ durMinimum: n }), 'loại bài ngắn hơn')}
        </div>
        {value.durMin > value.durMax && (
          <p className="mt-2 text-[11px] text-amber-300/80">
            Min đang lớn hơn Max — khi lưu tool tự đổi chỗ 2 số.
          </p>
        )}
        <div className="mt-3 space-y-2">
          <label className="flex cursor-pointer items-center gap-2 text-xs text-gray-300">
            <input type="checkbox" className="h-4 w-4 accent-accent" checked={value.allowFallback}
                   onChange={(e) => set({ allowFallback: e.target.checked })} />
            Cho phép dùng model khác nếu không chọn được model ưu tiên
          </label>
          <label className="flex items-center gap-2 text-xs text-gray-400">
            <input type="checkbox" className="h-4 w-4 accent-accent" checked disabled readOnly />
            Max Mode: luôn bật (giữ nhất quán nhạc cụ suốt bài — ~20 credit/lượt Create)
          </label>
          {!batch && (
            <label className="flex cursor-pointer items-center gap-2 text-xs text-gray-300">
              <input type="checkbox" className="h-4 w-4 accent-accent" checked={value.autoContinue}
                     onChange={(e) => set({ autoContinue: e.target.checked })} />
              Tự chạy tiếp sau khi import đủ ~{tracks} WAV (đủ {value.mixDuration}'): Mix → render Video
            </label>
          )}
        </div>
      </div>

      <ArrangementBpmFields
        value={arrangement}
        onChange={set}
        instrument={instrument}
        musicStyle={musicStyle}
        creates={Math.ceil(tracks / 2)}
        parts={['bpm']}
      />

      <div className={box}>
        <p className={head}>🎚️ Mix settings</p>
        <div className="grid grid-cols-2 gap-3">
          {num('Duration (phút)', value.mixDuration, 1, 720, 120,
            (n) => set({ mixDuration: n }), `= độ dài video · quyết định số bài (~${tracks} bài, không lặp)`)}
          {num('Crossfade (giây)', value.crossfade, 1, 60, 5, (n) => set({ crossfade: n }))}
          <label className="block">
            <span className={lab}>Sample rate</span>
            <select
              className={inp}
              value={value.sampleRate}
              onChange={(e) => set({ sampleRate: Number(e.target.value) })}
            >
              {SAMPLE_RATES.map((sr) => (
                <option key={sr} value={sr}>{SR_LABEL(sr)}</option>
              ))}
            </select>
          </label>
          <div>
            <span className={lab}>Bit depth</span>
            <div className="flex gap-4 pt-2 text-sm text-gray-200">
              {([24, 32] as const).map((b) => (
                <label key={b} className="flex cursor-pointer items-center gap-1.5">
                  <input type="radio" checked={value.bitDepth === b}
                         onChange={() => set({ bitDepth: b })} />
                  {b === 32 ? '32 (float)' : '24'}
                </label>
              ))}
            </div>
          </div>
        </div>
        <p className="mt-2 text-[11px] text-gray-500">
          Nhạc lặp nhiều vòng, mỗi vòng shuffle đủ các bài, 1 bài không lặp lại trong ~nửa
          số bài kế tiếp; 2 bài cùng 1 lượt Create không đứng cạnh nhau. Auto giữ đúng sample
          rate gốc cao nhất, không upsample giả.
        </p>
      </div>
    </div>
  );
}
