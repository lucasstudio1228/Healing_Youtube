import { useState } from 'react';
import type {
  BatchCreate, CastMode, IntroMode, Project, ProjectCreate, VideoEffects, VideoFps, VideoSource,
} from '../../types';
import { useBatchStyles, useInstrumentCatalog } from '../../api/projects';
import { useChannelMappings, useChannelLooks } from '../../api/youtube';
import VideoOptionsFields, { DEFAULT_VIDEO_EFFECTS } from '../video/VideoOptionsFields';
import ArrangementBpmFields, { findGenre, type ArrangementValue } from './ArrangementBpmFields';
import NumberInput from '../common/NumberInput';
import CreationSettingsFields, {
  DEFAULT_CREATION_SETTINGS, toSunoSettings, tracksForDuration, type CreationSettings,
} from './CreationSettingsFields';

export type AutoRunMode = 'full' | 'audio';

interface Props {
  open: boolean;
  initial?: Project;
  saving?: boolean;
  /** Đang gửi yêu cầu tạo lô (AI sinh ý tưởng có thể mất vài giây). */
  batchSaving?: boolean;
  batchError?: string | null;
  /** Đang tải video tự quay lên project vừa tạo (thông báo tiến độ). */
  uploadStatus?: string | null;
  /** autoRun: tạo xong tự bấm nút tự động ở tab Suno — "full" = FULL AUTO
   *  (Suno → Mix → Video → nháp YouTube), "audio" = AUTO AUDIO (Suno → Mix rồi dừng). */
  onSubmit: (
    data: ProjectCreate,
    opts: { autoRun: false | AutoRunMode; ownFiles: File[] }
  ) => void;
  /** Bỏ qua → không hiện chế độ hàng loạt (vd khi đang sửa project). */
  onSubmitBatch?: (data: BatchCreate) => void;
  onClose: () => void;
}

const norm = (s: string) => s.trim().toLowerCase();
const CUSTOM = '__custom__';

/** Chọn nhạc cụ: danh mục chuẩn + nhạc cụ trong ánh xạ kênh + «Khác (tự nhập)».
 *  Giá trị lưu là nhãn tiếng Anh — khoá bảng nhân vật, cảnh clip và Styles Suno. */
function InstrumentPicker({
  value,
  onChange,
  extra,
  className,
  emptyLabel = '— chọn nhạc cụ —',
}: {
  value: string;
  onChange: (v: string) => void;
  extra: string[];
  className: string;
  emptyLabel?: string;
}) {
  const { data } = useInstrumentCatalog();
  const catalog = data?.instruments ?? [];
  const known = new Set(catalog.map((i) => norm(i.label)));
  const fromChannels = [...new Set(extra.filter((v) => v.trim() && !known.has(norm(v))))];
  const listed = new Set([...known, ...fromChannels.map(norm)]);
  const [custom, setCustom] = useState(Boolean(value) && !listed.has(norm(value)));
  const selectValue = custom ? CUSTOM : value;
  return (
    <>
      <select
        className={className}
        value={selectValue}
        onChange={(e) => {
          if (e.target.value === CUSTOM) {
            setCustom(true);
            onChange('');
          } else {
            setCustom(false);
            onChange(e.target.value);
          }
        }}
      >
        <option value="">{emptyLabel}</option>
        {catalog.map((i) => (
          <option key={i.key} value={i.label}>
            {i.vi}
          </option>
        ))}
        {fromChannels.length > 0 && (
          <optgroup label="Từ kênh đã cấu hình">
            {fromChannels.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </optgroup>
        )}
        <option value={CUSTOM}>Khác (tự nhập)…</option>
      </select>
      {custom && (
        <input
          className={`${className} mt-2`}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="vd: Đàn bầu, Ocarina, Dulcimer…"
          autoFocus
        />
      )}
    </>
  );
}

/** Thể loại nhạc: gợi ý từ danh mục thể loại + ánh xạ kênh (vẫn gõ tự do). */
function MusicStyleInput({
  id,
  value,
  onChange,
  extra,
  className,
}: {
  id: string;
  value: string;
  onChange: (v: string) => void;
  extra: string[];
  className: string;
}) {
  const { data } = useInstrumentCatalog();
  // Tên ngắn hay dùng (2026-12-15) đứng đầu → khớp thể loại ở music_spec.GENRES.
  // Không còn «Study» riêng (người dùng bỏ) — gõ Study vẫn hiểu là Focus.
  const options = [...new Set(['Relaxing', 'Lofi', 'Focus', ...extra,
                               ...(data?.genres ?? []).map((g) => g.label)])];
  return (
    <>
      <input
        className={className}
        list={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="vd: Relaxing, Lofi, Focus, Cafe Jazz, Chinese Zen Music, Deep Sleep…"
      />
      <datalist id={id}>
        {options.filter(Boolean).map((v) => (
          <option key={v} value={v} />
        ))}
      </datalist>
    </>
  );
}

export default function ProjectFormModal({
  open,
  initial,
  saving,
  batchSaving,
  batchError,
  uploadStatus,
  onSubmit,
  onSubmitBatch,
  onClose,
}: Props) {
  const [name, setName] = useState(initial?.name ?? '');
  const [description, setDescription] = useState(initial?.description ?? '');
  // Thay ô Description (2026-12-02): 2 ý tưởng TUỲ CHỌN cho AI Music Producer.
  const [styleHint, setStyleHint] = useState(initial?.suno_settings?.style_hint ?? '');
  const [excludeHint, setExcludeHint] = useState(initial?.suno_settings?.exclude_hint ?? '');
  const hintSettings = () => ({
    style_hint: styleHint.trim() || undefined,
    exclude_hint: excludeHint.trim() || undefined,
  });
  // Nhạc cụ + thể loại của project đơn lẻ (chung state với chế độ hàng loạt).

  // ── Chế độ hàng loạt ──
  const [batchMode, setBatchMode] = useState(false);
  const [count, setCount] = useState(3);
  const [instrument, setInstrument] = useState(initial?.instrument ?? '');
  const [musicStyle, setMusicStyle] = useState(initial?.music_style ?? '');
  // "channel" = theo phong cách riêng của kênh (mỗi kênh 1 phong cách, tự xoay vòng).
  const [videoStyle, setVideoStyle] = useState('channel');
  const [theme, setTheme] = useState('');
  // Thông số Suno + Mix chọn ngay khi tạo (đơn lẫn lô) — lưu theo project.
  const [settings, setSettings] = useState<CreationSettings>(DEFAULT_CREATION_SETTINGS);
  const tracksPerProject = tracksForDuration(settings.mixDuration, settings.crossfade);
  const [confirmed, setConfirmed] = useState(false);
  // Kênh YouTube đăng nháp: '' = tự chọn theo nhạc cụ; id = kênh người dùng chọn
  // (kênh nào cũng nhận nhạc cụ / thể loại nào — không cần khớp ánh xạ).
  const [channelId, setChannelId] = useState(
    initial?.channel_id ? String(initial.channel_id) : ''
  );
  // Project đơn lẻ: tạo xong tự chạy trọn chuỗi (mặc định BẬT theo yêu cầu).
  const [autoRun, setAutoRun] = useState<'off' | AutoRunMode>('full');
  const [batchAuto, setBatchAuto] = useState<AutoRunMode>('full');
  // Intro 00:00: ảnh thumbnail động (mặc định) | chữ font có sẵn (tuỳ chọn).
  const [introMode, setIntroMode] = useState<IntroMode>(initial?.intro_mode ?? 'thumbnail');
  // Nội dung video: nhân vật + linh thú/thú nuôi (mặc định) | chỉ cảnh vật.
  const [castMode, setCastMode] = useState<CastMode>(initial?.cast_mode ?? 'character_pet');
  // Video final: nguồn hình (AI / tự quay / trộn) + fps + hiệu ứng + file tự quay chọn sẵn.
  const [videoSource, setVideoSource] = useState<VideoSource>(initial?.video_source ?? 'ai');
  const [videoFps, setVideoFps] = useState<VideoFps>(initial?.video_fps ?? -1);
  const [videoEffects, setVideoEffects] = useState<VideoEffects>({
    ...DEFAULT_VIDEO_EFFECTS,
    ...(initial?.video_effects ?? {}),
  });
  const [ownFiles, setOwnFiles] = useState<File[]>([]);

  const { data: mappings } = useChannelMappings();
  const { data: styleData } = useBatchStyles();
  const { data: looks } = useChannelLooks();
  const { data: catalog } = useInstrumentCatalog();

  if (!open) return null;

  const isEdit = Boolean(initial);
  const canBatch = !isEdit && Boolean(onSubmitBatch);
  const styleList = styleData?.styles ?? [];
  // Mỗi lượt Create Suno ra 2 bài, tool giữ CẢ 2 (2026-11-30) → ⌈bài/2⌉ lượt.
  const createsPerProject = Math.ceil(tracksPerProject / 2);
  const totalCredits = count * createsPerProject;
  const channelInstruments = (mappings ?? []).map((m) => m.instrument);
  // Phối khí quyết định ô nhạc cụ: 1 nhạc cụ → bắt buộc chọn; mỗi bài 1 nhạc cụ →
  // chọn danh sách xoay vòng (nhạc cụ đầu = nhạc cụ nhân vật cầm); giao hưởng →
  // giọng solo tuỳ chọn (trống = tự chọn theo thể loại).
  const arrangement = isEdit ? 'single' : settings.arrangement;
  const genreOpt = findGenre(musicStyle, catalog?.genres ?? []);
  const viOf = (label: string) =>
    catalog?.instruments.find((i) => norm(i.label) === norm(label))?.vi ?? label;
  const leadInstrument =
    arrangement === 'rotate'
      ? settings.rotateInstruments[0] ?? ''
      : arrangement === 'orchestral' && !instrument.trim()
        ? genreOpt?.orchestra_solo ?? 'Piano'
        : instrument.trim();
  const instrumentOk =
    isEdit || (arrangement === 'rotate'
      ? settings.rotateInstruments.length >= 2
      : arrangement === 'orchestral' || Boolean(instrument.trim()));
  const arrValue: ArrangementValue = {
    arrangement: settings.arrangement,
    rotateInstruments: settings.rotateInstruments,
    rotateCustom: settings.rotateCustom,
    bpm: settings.bpm,
  };
  const setArr = (patch: Partial<ArrangementValue>) =>
    setSettings((cur) => ({ ...cur, ...patch }));
  const channelStyles = [...new Set((mappings ?? []).map((m) => m.music_style))];
  const instrumentChanged = isEdit && instrument.trim() !== (initial?.instrument ?? '');
  const introChanged = isEdit && introMode !== (initial?.intro_mode ?? 'thumbnail');
  const castChanged = isEdit && castMode !== (initial?.cast_mode ?? 'character_pet');
  const scenery = castMode === 'scenery';

  // Kênh người dùng chọn thắng tất cả; chưa chọn → kênh tự khớp theo cặp
  // (nhạc cụ, thể loại) như project cũ (so khớp không phân biệt hoa/thường).
  const chosenChannel = (mappings ?? []).find((m) => String(m.id) === channelId);
  const autoChannel = (mappings ?? []).find(
    (m) => Boolean(m.instrument.trim()) &&
           norm(m.instrument) === norm(leadInstrument) &&
           norm(m.music_style) === norm(musicStyle)
  );
  const matchedChannel = chosenChannel ?? (channelId ? undefined : autoChannel);
  const chosenIdOrNull = chosenChannel ? chosenChannel.id : null;
  const channelChanged = isEdit && chosenIdOrNull !== (initial?.channel_id ?? null);

  const channelLook = (looks ?? []).find((l) => l.key === matchedChannel?.visual_look);
  const lookStyleKeys = new Set((channelLook?.styles ?? []).map((s) => s.key));

  /** Ô chọn style ảnh: mặc định theo phong cách kênh; vẫn cho chọn cố định. */
  function styleSelect(note: string) {
    return (
      <div>
        <label className={labelCls}>Style ảnh {note}</label>
        <select
          className={inputCls}
          value={videoStyle}
          onChange={(e) => setVideoStyle(e.target.value)}
        >
          <option value="channel">🎯 Theo phong cách kênh (khuyên dùng)</option>
          {styleList.map((s) => (
            <option key={s.key} value={s.key}>
              {s.icon} {s.label}
              {lookStyleKeys.has(s.key) ? ' — hợp phong cách kênh' : ''}
            </option>
          ))}
        </select>
        <p className="mt-1 text-xs text-gray-500">
          {videoStyle === 'channel'
            ? channelLook
              ? <>Kênh này dùng phong cách <b>{channelLook.icon} {channelLook.label}</b>:{' '}
                  ảnh xoay vòng {channelLook.styles.map((s) => `${s.icon} ${s.label}`).join(' / ')},{' '}
                  kiểu chữ thumbnail, màu &amp; chuyển cảnh riêng — mỗi video tự đổi bố cục/font.</>
              : <>Chưa chọn kênh → dùng phong cách mặc định. Mỗi kênh có phong cách riêng
                  ở ⚙️ Settings → YouTube/GPMLogin.</>
            : lookStyleKeys.size > 0 && !lookStyleKeys.has(videoStyle)
              ? <span className="text-amber-300/80">⚠️ Style này không thuộc phong cách của
                  kênh — video có thể trông giống kênh khác.</span>
              : <>Giữ cố định style này; thumbnail vẫn tự đổi bố cục/font mỗi video.</>}
        </p>
      </div>
    );
  }

  /** Chọn kênh đăng nháp. Nhạc cụ/thể loại gợi ý của kênh chỉ điền vào ô ĐANG
   *  TRỐNG — không bao giờ ghi đè lựa chọn của người dùng. */
  function pickChannel(value: string) {
    setChannelId(value);
    const m = (mappings ?? []).find((x) => String(x.id) === value);
    if (!m) return;
    if (!instrument.trim() && m.instrument.trim()) setInstrument(m.instrument);
    if (!musicStyle.trim() && m.music_style.trim()) setMusicStyle(m.music_style);
  }

  /** Hai lựa chọn video: nội dung (nhân vật / chỉ cảnh vật) + kiểu intro 00:00. */
  function modeSelects(note: string) {
    return (
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className={labelCls}>Nội dung video {note}</label>
          <select
            className={inputCls}
            value={castMode}
            onChange={(e) => setCastMode(e.target.value as CastMode)}
          >
            <option value="character_pet">👤 Nhân vật + linh thú/thú nuôi (mặc định)</option>
            <option value="scenery">🏞️ Chỉ cảnh vật (không nhân vật)</option>
          </select>
        </div>
        <div>
          <label className={labelCls}>Intro mở đầu (00:00) {note}</label>
          <select
            className={inputCls}
            value={introMode}
            onChange={(e) => setIntroMode(e.target.value as IntroMode)}
          >
            <option value="thumbnail">🖼️ Thumbnail động (mặc định)</option>
            <option value="font">🔤 Chữ font có sẵn</option>
          </select>
        </div>
        <p className="col-span-2 -mt-1 text-xs text-gray-500">
          {scenery
            ? <>🏞️ Chỉ cảnh vật: không nhân vật chính, không linh thú / con vật — ảnh và{' '}
                clip chỉ có <b>khung cảnh theo «Ý tưởng của bạn»</b> nhưng là <b>cảnh động</b>,
                không phải ảnh tĩnh (nước chảy, mây trôi, gió lùa cây cỏ, mưa / tuyết / cánh hoa
                rơi, máy quay chuyển động bình thường). </>
            : <>👤 Nhân vật chính + linh thú / thú nuôi đồng bộ xuyên suốt, bám theo «Ý tưởng
                của bạn». </>}
          {introMode === 'thumbnail'
            ? <>🖼️ Video mở đầu từ 00:00 bằng <b>chính ảnh thumbnail</b> (chữ do AI thiết kế),
                đẩy máy chậm rồi hoà tan vào clip đầu.</>
            : <>🔤 Intro dùng chữ font có sẵn đè lên clip đầu (kiểu cũ).</>}
        </p>
        {castChanged && (
          <p className="col-span-2 -mt-1 text-xs text-amber-300/80">
            ⚠️ Đổi nội dung video khi project đã có ảnh: cần «Làm lại từ đầu» ở phần Video
            để vẽ lại bộ ảnh + cảnh clip theo lựa chọn mới.
          </p>
        )}
      </div>
    );
  }

  const lookLabel = (key?: string) => {
    const l = (looks ?? []).find((x) => x.key === key);
    return l ? `${l.icon} ${l.label}` : '';
  };

  /** Ô chọn kênh YouTube đăng nháp (dùng cho project lẻ và cả lô). */
  function channelSelect(note: string) {
    const list = mappings ?? [];
    return (
      <div>
        <label className={labelCls}>Kênh YouTube đăng nháp {note}</label>
        <select
          className={inputCls}
          value={channelId}
          onChange={(e) => pickChannel(e.target.value)}
        >
          <option value="">🤖 Tự chọn kênh theo nhạc cụ</option>
          {list.map((m) => {
            const hint = [m.instrument, m.music_style].filter((v) => v.trim()).join(' · ');
            const look = lookLabel(m.visual_look);
            return (
              <option key={m.id} value={m.id}>
                {m.channel_name || `(kênh #${m.id} chưa đặt tên)`}
                {look ? ` — ${look}` : ''}
                {hint ? ` (gợi ý: ${hint})` : ''}
              </option>
            );
          })}
        </select>
        {list.length === 0 ? (
          <p className="mt-1 text-xs text-amber-300/80">
            ⚠️ Chưa có kênh nào. Thêm kênh (tên kênh → profile GPMLogin) ở ⚙️ Settings →
            YouTube/GPMLogin; Suno / Mix / Video vẫn chạy, bước đăng nháp sẽ chờ bạn chọn kênh.
          </p>
        ) : chosenChannel ? (
          <p className="mt-1 text-xs text-green-300/80">
            ✅ Lưu nháp lên kênh «{chosenChannel.channel_name || `#${chosenChannel.id}`}» —
            nhạc cụ / thể loại nào cũng được.
          </p>
        ) : autoChannel ? (
          <p className="mt-1 text-xs text-gray-500">
            Tự chọn → kênh «{autoChannel.channel_name || `#${autoChannel.id}`}» (gợi ý khớp
            nhạc cụ + thể loại). Chọn kênh khác ở trên nếu muốn.
          </p>
        ) : (
          <p className="mt-1 text-xs text-gray-500">
            Tự chọn: ở bước Suno, AI chọn kênh có nhạc cụ gợi ý giống nhất; không có kênh nào
            thì tool dừng ở bước đăng nháp. <b>Chọn hẳn 1 kênh</b> ở trên để chắc chắn —
            kênh nào cũng nhận nhạc cụ nào.
          </p>
        )}
      </div>
    );
  }

  /** Chọn chế độ tự chạy: FULL AUTO / AUTO AUDIO (+ «Không tự chạy» cho 1 project). */
  function autoModeSelect(value: string, onChange: (v: string) => void, allowOff: boolean) {
    const opts: { v: string; label: string; hint: string }[] = [
      { v: 'full', label: '✨ FULL AUTO', hint: 'Suno → Mix → Video → nháp YouTube' },
      { v: 'audio', label: '🎵 AUTO AUDIO', hint: 'Suno → Mix rồi dừng (không video, không YouTube)' },
      ...(allowOff ? [{ v: 'off', label: 'Không tự chạy', hint: 'chỉ tạo project' }] : []),
    ];
    return (
      <div className="rounded-lg border border-accent/30 bg-accent/10 px-3 py-2 text-xs text-gray-200">
        <p className="mb-1.5 font-medium">Tạo xong tự chạy:</p>
        <div className="flex flex-wrap gap-2" role="radiogroup">
          {opts.map((o) => (
            <label
              key={o.v}
              className={`flex cursor-pointer items-start gap-1.5 rounded-md border px-2 py-1.5 ${
                value === o.v ? 'border-accent bg-accent/20' : 'border-white/10 bg-background/40'
              }`}
            >
              <input
                type="radio"
                className="mt-0.5"
                checked={value === o.v}
                onChange={() => onChange(o.v)}
              />
              <span>
                <b>{o.label}</b>
                <span className="block text-[10px] text-gray-400">{o.hint}</span>
              </span>
            </label>
          ))}
        </div>
        {value !== 'off' && (
          <p className="mt-1.5 text-[10px] text-gray-400">
            Chạy LIVE ngay, tốn credit Suno.{' '}
            {value === 'full'
              ? <>YouTube chỉ lưu <b>bản nháp</b>.</>
              : <>Dừng ở tab Audio — bấm «📂 Mở thư mục» để xem file mix.</>}
          </p>
        )}
      </div>
    );
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (batchMode) {
      if (!batchReady || !onSubmitBatch) return;
      onSubmitBatch({
        count,
        instrument: leadInstrument,
        music_style: musicStyle.trim(),
        channel_name: matchedChannel?.channel_name ?? '',
        channel_id: chosenIdOrNull,
        video_style: videoStyle,
        theme: theme.trim(),
        target_tracks: tracksPerProject,
        max_create_actions: createsPerProject,
        mix_duration_minutes: settings.mixDuration,
        mix_crossfade_seconds: settings.crossfade,
        mix_sample_rate: settings.sampleRate,
        mix_bit_depth: settings.bitDepth,
        suno_settings: { ...toSunoSettings(settings), ...hintSettings() },
        intro_mode: introMode,
        cast_mode: castMode,
        audio_only: batchAuto === 'audio',
        video_fps: videoFps,
        video_effects: videoEffects,
      });
      return;
    }
    if (!name.trim() || !instrumentOk) return;
    const data: ProjectCreate = { name: name.trim(), description };
    // Sửa project: chỉ gửi nhạc cụ/thể loại khi đổi (giữ chữ ký hồ sơ prompt cũ).
    if (!isEdit || instrumentChanged) data.instrument = isEdit ? instrument.trim() : leadInstrument;
    if (!isEdit || musicStyle.trim() !== (initial?.music_style ?? ''))
      data.music_style = musicStyle.trim();
    if (!isEdit) data.video_style = videoStyle;
    if (!isEdit || channelChanged) data.channel_id = chosenIdOrNull;
    if (!isEdit || introChanged) data.intro_mode = introMode;
    if (!isEdit || castChanged) data.cast_mode = castMode;
    data.video_source = videoSource;
    data.video_fps = videoFps;
    data.video_effects = videoEffects;
    const hintsChanged = styleHint.trim() !== (initial?.suno_settings?.style_hint ?? '')
      || excludeHint.trim() !== (initial?.suno_settings?.exclude_hint ?? '');
    if (isEdit && hintsChanged) {
      // PATCH thay cả suno_settings → gộp với thông số cũ của project.
      data.suno_settings = { ...(initial?.suno_settings ?? {}), ...hintSettings() };
    }
    if (!isEdit) {
      data.suno_settings = { ...toSunoSettings(settings), ...hintSettings() };
      data.mix_duration_minutes = settings.mixDuration;
      data.mix_crossfade_seconds = settings.crossfade;
      data.mix_sample_rate = settings.sampleRate;
      data.mix_bit_depth = settings.bitDepth;
    }
    onSubmit(data, {
      autoRun: !isEdit && autoRun !== 'off' ? autoRun : false,
      ownFiles: videoSource === 'ai' ? [] : ownFiles,
    });
  }

  const inputCls =
    'w-full rounded-lg border border-white/10 bg-background px-3 py-2 text-sm text-white outline-none focus:border-accent';
  const labelCls = 'mb-1 block text-xs font-medium text-gray-400';

  /** Ý tưởng Style / Exclude Styles (tuỳ chọn) — thay ô Description cũ. */
  function hintFields(suffix = '') {
    return (
      <div className="space-y-2 rounded-lg border border-white/10 bg-background/40 p-3">
        <div>
          <label className={labelCls}>Style (tuỳ chọn){suffix}</label>
          <textarea
            className={inputCls}
            value={styleHint}
            maxLength={600}
            onChange={(e) => setStyleHint(e.target.value)}
            rows={2}
            placeholder="vd: ấm áp như buổi sáng mùa thu, giai điệu chậm, có tiếng mưa nhẹ…"
          />
        </div>
        <div>
          <label className={labelCls}>Exclude Styles (tuỳ chọn){suffix}</label>
          <textarea
            className={inputCls}
            value={excludeHint}
            maxLength={600}
            onChange={(e) => setExcludeHint(e.target.value)}
            rows={2}
            placeholder="vd: không trống dồn, không synth điện tử, không tiếng chuông…"
          />
        </div>
        <p className="text-[11px] text-gray-500">
          Để trống → ChatGPT web tự đề xuất Style / Exclude. Nếu điền, ý của bạn <b>chắc
          chắn có trong Styles</b> và ChatGPT web thêm ý tưởng riêng của nó (không chỉ dùng
          mỗi các ý này); ý trái với nhạc cụ chủ đạo / thể loại được chuyển sang bản gần nhất
          (vd «năng lượng» ở nhạc thiền → «tươi sáng, nhẹ nhàng hứng khởi»). Exclude: ghi
          «beatless / không trống» đều hiểu là loại beat / trống. Gõ tiếng Việt được — tool tự
          dịch sang tiếng Anh.
        </p>
      </div>
    );
  }

  /** Tạo project (đơn lẻ / lô): phối khí → ô nhạc cụ đổi theo → thể loại → xoay vòng. */
  function arrangementBlock(batch: boolean) {
    const lot = batch ? ' (giữ nguyên cả lô)' : '';
    const genreField = (
      <div>
        <label className={labelCls}>Thể loại nhạc{batch ? ' *' : ''}{lot}</label>
        <MusicStyleInput
          id={batch ? 'batch-music-styles' : 'single-music-styles'}
          value={musicStyle}
          onChange={setMusicStyle}
          extra={channelStyles}
          className={inputCls}
        />
      </div>
    );
    return (
      <div className="space-y-3 rounded-lg border border-white/10 bg-background/40 p-3">
        <ArrangementBpmFields
          value={arrValue}
          onChange={setArr}
          instrument={instrument}
          musicStyle={musicStyle}
          creates={createsPerProject}
          parts={['modes']}
          framed={false}
        />
        {arrangement === 'rotate' ? (
          genreField
        ) : (
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>
                {arrangement === 'orchestral'
                  ? 'Giọng solo nổi bật (tuỳ chọn)'
                  : `Nhạc cụ chủ đạo *${lot}`}
              </label>
              <InstrumentPicker
                value={instrument}
                onChange={setInstrument}
                extra={channelInstruments}
                className={inputCls}
                emptyLabel={
                  arrangement === 'orchestral'
                    ? `🤖 Tự chọn theo thể loại (${viOf(genreOpt?.orchestra_solo ?? 'Piano')})`
                    : '— chọn nhạc cụ —'
                }
              />
            </div>
            {genreField}
          </div>
        )}
        <ArrangementBpmFields
          value={arrValue}
          onChange={setArr}
          instrument={instrument}
          musicStyle={musicStyle}
          creates={createsPerProject}
          parts={['rotation']}
          framed={false}
        />
        <p className="text-xs text-gray-500">
          {arrangement === 'rotate'
            ? <>Prompt Suno đổi nhạc cụ dẫn giai điệu theo từng lượt Create; thể loại quyết định
                BPM / nhịp / màu âm. </>
            : arrangement === 'orchestral'
              ? <>Prompt Suno là cả dàn nhạc giao hưởng; giọng solo chỉ nổi lên vài đoạn. </>
              : <>Styles Suno lấy nhạc cụ này làm lead cho mọi bài; thể loại quyết định BPM / nhịp /
                  màu âm. </>}
          {scenery
            ? <>Chế độ chỉ cảnh vật: không ai chơi nhạc cụ trong video.</>
            : <>Nhân vật trong ảnh bìa / clip chơi{' '}
                <b>{leadInstrument ? viOf(leadInstrument) : 'nhạc cụ chủ đạo'}</b>.</>}
        </p>
      </div>
    );
  }

  const batchReady =
    instrumentOk && Boolean(musicStyle.trim()) &&
    confirmed && count >= 1;
  const needOwnFiles =
    !isEdit && videoSource !== 'ai' && autoRun === 'full' && ownFiles.length === 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <form
        onSubmit={submit}
        className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-xl bg-surface p-6 shadow-xl"
      >
        <h3 className="mb-4 text-lg font-semibold text-white">
          {isEdit ? 'Edit Project' : 'New Project'}
        </h3>

        {canBatch && (
          <label className="mb-4 flex items-center gap-2 rounded-lg border border-white/10 bg-background px-3 py-2 text-sm text-gray-200">
            <input
              type="checkbox"
              checked={batchMode}
              onChange={(e) => setBatchMode(e.target.checked)}
            />
            <span>
              🏭 <b>Tạo hàng loạt</b> — sản xuất nhiều sản phẩm YouTube một lượt
            </span>
          </label>
        )}

        {!batchMode ? (
          <>
            <label className={labelCls}>Name *</label>
            <input
              className={`${inputCls} mb-4`}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="My meditation set"
              autoFocus
            />

            {isEdit && (initial?.description ?? '').trim() !== '' && (
              <>
                <label className={labelCls}>
                  Description (cũ — vẫn gửi cho AI; xoá trống nếu đã chuyển sang Style bên dưới)
                </label>
                <textarea
                  className={`${inputCls} mb-4`}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  rows={2}
                />
              </>
            )}
            <div className="mb-4">{hintFields()}</div>

            {!isEdit ? (
              <div className="mb-4">{arrangementBlock(false)}</div>
            ) : (
              <>
            <div className="mb-4 grid grid-cols-2 gap-3">
              <div>
                <label className={labelCls}>Nhạc cụ {isEdit ? '' : '*'}</label>
                <InstrumentPicker
                  value={instrument}
                  onChange={setInstrument}
                  extra={channelInstruments}
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls}>Thể loại nhạc</label>
                <MusicStyleInput
                  id="single-music-styles"
                  value={musicStyle}
                  onChange={setMusicStyle}
                  extra={channelStyles}
                  className={inputCls}
                />
              </div>
            </div>
            <p className="-mt-2 mb-4 text-xs text-gray-500">
              {scenery
                ? <>Chế độ chỉ cảnh vật: không ai chơi nhạc cụ — nhạc cụ chỉ là <b>lead của nhạc
                    Suno</b> (có thể đặt yên trong vài cảnh); </>
                : <>Nhân vật trong bảng tham chiếu, ảnh bìa và các cảnh clip sẽ <b>chơi đúng nhạc
                    cụ này</b> (piano → ngồi đánh piano); Styles Suno lấy nhạc cụ này làm lead, </>}
              thể loại quyết định BPM / nhịp / màu âm.
            </p>
              </>
            )}
            <div className="mb-4">{channelSelect('')}</div>
            {!isEdit && <div className="mb-4">{styleSelect('')}</div>}
            <div className="mb-4">{modeSelects('')}</div>
            <div className="mb-4">
              <VideoOptionsFields
                source={videoSource}
                onSource={setVideoSource}
                fps={videoFps}
                onFps={setVideoFps}
                effects={videoEffects}
                onEffects={setVideoEffects}
                files={isEdit ? undefined : ownFiles}
                onFiles={isEdit ? undefined : setOwnFiles}
                disabled={Boolean(uploadStatus)}
              />
              {isEdit && videoSource !== 'ai' && (
                <p className="mt-1 text-xs text-gray-500">
                  Thêm / bỏ video tự quay ở tab <b>Video</b> của project.
                </p>
              )}
              {needOwnFiles && (
                <p className="mt-1 text-xs text-amber-300/80">
                  ⚠️ FULL AUTO với «{videoSource === 'own' ? 'Video tự quay' : 'Trộn AI + tự quay'}»
                  cần chọn ít nhất 1 video ở trên (hoặc chọn «Không tự chạy» rồi thêm video sau).
                </p>
              )}
            </div>
            {!isEdit && (
              <div className="mb-4">
                <CreationSettingsFields
                  value={settings}
                  onChange={setSettings}
                  instrument={instrument}
                  musicStyle={musicStyle}
                />
              </div>
            )}
            {!isEdit && (
              <div className="mb-4">
                {autoModeSelect(autoRun, (v) => setAutoRun(v as 'off' | AutoRunMode), true)}
              </div>
            )}
            {instrumentChanged && (
              <p className="-mt-2 mb-4 text-xs text-amber-300/80">
                ⚠️ Đổi nhạc cụ khi project đã có ảnh: cần «Làm lại từ đầu» ở phần Video để
                vẽ lại bảng nhân vật theo nhạc cụ mới.
              </p>
            )}
          </>
        ) : (
          <div className="mb-4 space-y-3">
            <p className="rounded-lg border border-white/10 bg-background px-3 py-2 text-xs text-gray-400">
              AI tự nghĩ <b>tên project, ý tưởng video, mô tả và prompt khác nhau</b>{' '}
              cho từng sản phẩm. Giữ nguyên cả lô: <b>nhạc cụ</b>, <b>thể loại nhạc</b>,{' '}
              <b>kênh đăng nháp</b> và <b>chủ đề</b>; style ảnh theo <b>phong cách riêng của kênh</b> (xoay vòng). Mỗi sản phẩm chạy trọn: Suno → Mix →
              Video → lưu nháp YouTube, <b>tuần tự từng cái một</b>.
            </p>

            <div>
              <label className={labelCls}>Số lượng sản phẩm *</label>
              <NumberInput
                min={1}
                max={50}
                className={inputCls}
                value={count}
                fallback={count}
                onChange={setCount}
              />
            </div>

            {arrangementBlock(true)}

            {channelSelect('(cả lô)')}

            {styleSelect('(cả lô)')}

            {modeSelects('(cả lô)')}

            <VideoOptionsFields
              fps={videoFps}
              onFps={setVideoFps}
              effects={videoEffects}
              onEffects={setVideoEffects}
              note="(cả lô)"
            />
            <p className="-mt-1 text-[11px] text-gray-500">
              Lô dùng clip AI. Muốn dùng video tự quay → tạo project đơn lẻ.
            </p>

            <div>
              <label className={labelCls}>
                Chủ đề (tuỳ chọn — để trống thì AI tự chọn 1 mạch chung)
              </label>
              <input
                className={inputCls}
                value={theme}
                onChange={(e) => setTheme(e.target.value)}
                placeholder="vd: thiên nhiên bốn mùa, đêm mưa, thiền buổi sớm…"
              />
            </div>

            {hintFields(' (áp dụng cả lô)')}

            <CreationSettingsFields
              value={settings}
              onChange={setSettings}
              batch
              instrument={instrument}
              musicStyle={musicStyle}
            />

            {autoModeSelect(batchAuto, (v) => setBatchAuto(v as AutoRunMode), false)}

            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2.5">
              <p className="text-sm font-medium text-amber-200">
                ⚠️ Ước tính tiêu tốn ≈ {totalCredits} lượt tạo nhạc Suno (≈ {totalCredits * 20}{' '}
                credit — Max Mode luôn bật, 20 credit/lượt)
              </p>
              <p className="mt-1 text-xs text-amber-200/80">
                {count} sản phẩm × {createsPerProject} lượt Create (~{tracksPerProject} bài lẻ mới cho đủ {settings.mixDuration}' mix, không lặp bài — mỗi
                lượt ra 2 bài, giữ cả 2; 2 bài cùng lượt không xếp cạnh nhau trong Mix). Bài
                lỗi được thay bằng bài dư, hết bài dư mới Create bù. Nhạc tải dạng WAV qua Suno Studio
                (Export → Download) — gói Premier dùng Studio không bị tính vào hạn mức 60 lượt
                tải/tháng. Tool <b>không</b> tự mua thêm credit hay lượt tải — hết credit hoặc
                Suno báo hết lượt tải giữa chừng thì lô sẽ dừng an toàn và báo lại. Quá
                trình chạy rất lâu (tuần tự từng sản phẩm); có thể huỷ bất cứ lúc nào.
                Video chỉ được <b>lưu nháp</b> trên YouTube, không đăng công khai.
              </p>
              <label className="mt-2 flex items-center gap-2 text-xs text-amber-100">
                <input
                  type="checkbox"
                  checked={confirmed}
                  onChange={(e) => setConfirmed(e.target.checked)}
                />
                Tôi hiểu và xác nhận chạy lô này.
              </label>
            </div>

            {batchError && (
              <p role="alert" className="text-sm text-red-300">
                {batchError}
              </p>
            )}
          </div>
        )}

        {uploadStatus && (
          <p className="mb-3 rounded-lg border border-accent/30 bg-accent/10 px-3 py-2 text-xs text-gray-200">
            ⏫ {uploadStatus}
          </p>
        )}

        <div className="flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg px-4 py-2 text-sm text-gray-300 hover:bg-surface-2"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={
              batchMode
                ? batchSaving || !batchReady
                : saving || Boolean(uploadStatus) || needOwnFiles || !name.trim() ||
                  !instrumentOk
            }
            className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
          >
            {batchMode
              ? batchSaving
                ? 'Đang sinh ý tưởng…'
                : `🏭 Tạo & chạy ${count} sản phẩm (${batchAuto === 'audio' ? 'chỉ Audio' : 'Full auto'})`
              : isEdit
                ? 'Save Changes'
                : autoRun === 'full'
                  ? '✨ Tạo & FULL AUTO'
                  : autoRun === 'audio'
                    ? '🎵 Tạo & AUTO AUDIO'
                    : 'Create Project'}
          </button>
        </div>
      </form>
    </div>
  );
}
