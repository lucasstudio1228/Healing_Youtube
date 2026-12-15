import { useEffect, useState } from 'react';
import type { MixCreate } from '../../types';

interface Props {
  trackCount: number;
  disabled?: boolean;
  onStart: (settings: MixCreate) => void;
  // Duration/crossfade đã lưu theo project — chuỗi tự động Suno→Mix→Video
  // cũng dùng đúng 2 số này.
  savedDuration?: number;
  savedCrossfade?: number;
  onSave?: (durationMinutes: number, crossfadeSeconds: number) => void;
  // Sample rate / bit depth chọn lúc tạo project (2026-11-30) — đổi ở đây cũng lưu lại.
  savedSampleRate?: number;
  savedBitDepth?: number;
  onSaveFormat?: (sampleRate: number, bitDepth: 24 | 32) => void;
}

// 0 = Auto (lấy sample rate gốc cao nhất của library, không upsample giả).
const SAMPLE_RATES = [0, 44100, 48000, 88200, 96000, 176400, 192000];
const SR_LABEL: Record<number, string> = {
  0: 'Auto (gốc cao nhất)',
  44100: '44100 Hz',
  48000: '48000 Hz',
  88200: '88200 Hz',
  96000: '96000 Hz',
  176400: '176400 Hz',
  192000: '192000 Hz',
};
// 2026-12-02 bỏ luật bắt buộc 15 bài — chỉ cần có ít nhất 1 track.
const MIN_TRACKS = 1;

export default function MixSettingsPanel({
  trackCount, disabled, onStart, savedDuration, savedCrossfade, onSave,
  savedSampleRate, savedBitDepth, onSaveFormat,
}: Props) {
  const [duration, setDuration] = useState(savedDuration ?? 120);
  const [crossfade, setCrossfade] = useState(savedCrossfade ?? 5);

  // Đồng bộ khi dữ liệu project tải xong / đổi project.
  useEffect(() => { if (savedDuration != null) setDuration(savedDuration); }, [savedDuration]);
  useEffect(() => { if (savedCrossfade != null) setCrossfade(savedCrossfade); }, [savedCrossfade]);

  // Lưu khi rời ô nhập (chỉ khi hợp lệ và thực sự đổi).
  const persist = () => {
    if (!onSave) return;
    if (!(duration >= 1 && duration <= 720 && crossfade >= 1 && crossfade <= 60)) return;
    if (duration === savedDuration && crossfade === savedCrossfade) return;
    onSave(duration, crossfade);
  };
  const [sampleRate, setSampleRate] = useState(savedSampleRate ?? 0);   // mặc định Auto
  const [bitDepth, setBitDepth] = useState<24 | 32>(savedBitDepth === 24 ? 24 : 32);
  useEffect(() => { if (savedSampleRate != null) setSampleRate(savedSampleRate); }, [savedSampleRate]);
  useEffect(() => { if (savedBitDepth != null) setBitDepth(savedBitDepth === 24 ? 24 : 32); },
            [savedBitDepth]);
  const saveFormat = (sr: number, bd: 24 | 32) => {
    if (onSaveFormat && (sr !== savedSampleRate || bd !== savedBitDepth)) onSaveFormat(sr, bd);
  };

  const enoughTracks = trackCount >= MIN_TRACKS;

  const inputCls =
    'w-24 rounded-lg border border-white/10 bg-background px-2 py-1 text-sm text-white outline-none focus:border-accent';

  return (
    <div className="space-y-3">
      <Row label="Duration">
        <input
          type="number"
          min={1}
          max={720}
          className={inputCls}
          value={duration}
          onChange={(e) => setDuration(Number(e.target.value))}
          onBlur={persist}
        />
        <span className="text-xs text-gray-400">min</span>
      </Row>

      <Row label="Crossfade">
        <input
          type="number"
          min={1}
          max={60}
          className={inputCls}
          value={crossfade}
          onChange={(e) => setCrossfade(Number(e.target.value))}
          onBlur={persist}
        />
        <span className="text-xs text-gray-400">sec</span>
      </Row>

      <p className="text-xs text-gray-500">
        Duration = tổng thời lượng mix = độ dài video. Tự lưu theo project và
        dùng cả khi chạy tự động (Suno → Mix → Video). Bài được xếp shuffle theo
        vòng (mỗi vòng đủ {Math.max(trackCount, 0)} bài), 1 bài không lặp lại trong{' '}
        {Math.max(5, Math.floor(trackCount / 2))} bài kế tiếp (T+
        {Math.max(5, Math.floor(trackCount / 2))}).
      </p>

      <Row label="Sample Rate">
        <select
          className={inputCls + ' w-40'}
          value={sampleRate}
          onChange={(e) => {
            const sr = Number(e.target.value);
            setSampleRate(sr);
            saveFormat(sr, bitDepth);
          }}
        >
          {SAMPLE_RATES.map((sr) => (
            <option key={sr} value={sr}>
              {SR_LABEL[sr]}
            </option>
          ))}
        </select>
      </Row>

      <Row label="Bit Depth">
        <div className="flex gap-3 text-sm text-gray-200">
          {[24, 32].map((bd) => (
            <label key={bd} className="flex items-center gap-1">
              <input
                type="radio"
                checked={bitDepth === bd}
                onChange={() => {
                  setBitDepth(bd as 24 | 32);
                  saveFormat(sampleRate, bd as 24 | 32);
                }}
              />
              {bd === 32 ? '32 (float)' : '24'}
            </label>
          ))}
        </div>
      </Row>

      <p className="text-xs text-gray-600">
        🎧 Chất lượng tối đa: xuất WAV 32-bit float (không nén). Auto giữ đúng
        sample rate gốc cao nhất, không upsample giả.
      </p>
      <p className="text-xs text-gray-600">
        🎚 Tự động master từng bài trước khi ghép: khử click, khử ù 50/60 Hz, cắt
        đỉnh tần số lạ do AI, cân tông giữa các bài, -16 LUFS, true-peak ≤ -1 dBTP
        (kiểm 8×), dither 24-bit, đối chiếu ebur128. Kết quả từng bài ghi trong log Mix.
      </p>

      {!enoughTracks && (
        <div className="rounded-lg bg-yellow-500/10 px-3 py-2 text-xs text-yellow-300">
          ⚠️ Project chưa có track nào — thêm nhạc trước khi Mix.
        </div>
      )}

      <button
        disabled={disabled || !enoughTracks}
        onClick={() =>
          onStart({
            duration_minutes: duration,
            crossfade_seconds: crossfade,
            sample_rate: sampleRate,
            bit_depth: bitDepth,
          })
        }
        className="w-full rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
      >
        ▶ Start Mix
      </button>
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-sm text-gray-300">{label}</span>
      <div className="flex items-center gap-2">{children}</div>
    </div>
  );
}
