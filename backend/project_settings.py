"""Thông số Suno + Mix chọn ngay khi tạo project (2026-11-30).

project.suno_settings = JSON các khoá trong SUNO_KEYS (thiếu khoá = mặc định
SunoConfig). project.mix_sample_rate (0 = Auto) / mix_bit_depth (24|32) cùng
mix_duration_minutes / mix_crossfade_seconds có sẵn từ M010.
"""
from __future__ import annotations

import json
from typing import Any

SUNO_KEYS = ("preferred_model", "target_tracks", "preferred_duration_seconds_min",
             "preferred_duration_seconds_max", "minimum_duration_seconds",
             "allow_model_fallback", "auto_continue_workflow")
# Phối khí + BPM (2026-12-01) — chỉ dùng khi viết prompt Suno, KHÔNG phải khoá
# SunoConfig nên suno_overrides() không chuyển chúng sang cấu hình batch.
ARRANGEMENT_KEYS = ("arrangement", "rotate_instruments", "bpm")
ARRANGEMENTS = ("single", "rotate", "orchestral")
# Ý tưởng Style / Exclude Styles người dùng gõ khi tạo project (2026-12-02, thay ô
# Description). TUỲ CHỌN: trống → ChatGPT web tự đề xuất; có → chỉ là ý tưởng BỔ
# SUNG, producer vẫn kết hợp với ý tưởng riêng. Không phải khoá SunoConfig.
HINT_KEYS = ("style_hint", "exclude_hint")
HINT_MAX_CHARS = 600
BPM_MIN, BPM_MAX = 40, 160
MAX_ROTATE = 8
SAMPLE_RATES = (0, 44100, 48000, 88200, 96000, 176400, 192000)


def normalize_suno_settings(raw: Any) -> dict:
    """dict | JSON | rỗng → dict sạch (bỏ khoá lạ / None, ép kiểu)."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw.strip() else {}
        except ValueError:
            raw = {}
    if not isinstance(raw, dict):
        return {}
    out: dict = {}
    for key in SUNO_KEYS:
        val = raw.get(key)
        if val is None or val == "":
            continue
        try:
            if key == "preferred_model":
                out[key] = str(val).strip()[:40]
            elif key in ("allow_model_fallback", "auto_continue_workflow"):
                out[key] = bool(val)
            else:
                out[key] = max(1, int(val))
        except (TypeError, ValueError):
            continue
    out.update(_normalize_arrangement(raw))
    for key in HINT_KEYS:
        text = " ".join(str(raw.get(key) or "").split())[:HINT_MAX_CHARS]
        if text:
            out[key] = text
    lo, hi = out.get("preferred_duration_seconds_min"), out.get("preferred_duration_seconds_max")
    if lo and hi and lo > hi:
        out["preferred_duration_seconds_min"], out["preferred_duration_seconds_max"] = hi, lo
    return out


def _normalize_arrangement(raw: dict) -> dict:
    out: dict = {}
    mode = str(raw.get("arrangement") or "").strip().lower()
    if mode in ARRANGEMENTS and mode != "single":
        out["arrangement"] = mode
    names = raw.get("rotate_instruments")
    if isinstance(names, str):
        names = [n for n in names.split(",")]
    if isinstance(names, (list, tuple)):
        seen, clean = set(), []
        for n in names:
            n = str(n or "").strip()[:60]
            if n and n.lower() not in seen:
                seen.add(n.lower())
                clean.append(n)
        if clean:
            out["rotate_instruments"] = clean[:MAX_ROTATE]
    try:
        bpm = int(round(float(raw.get("bpm") or 0)))
    except (TypeError, ValueError):
        bpm = 0
    if bpm:
        out["bpm"] = max(BPM_MIN, min(BPM_MAX, bpm))
    return out


def arrangement_of(project) -> dict:
    """{"arrangement": single|rotate|orchestral, "rotate_instruments": [...],
    "bpm": 0 = tự động theo thể loại} của project (thiếu = mặc định cũ)."""
    ss = normalize_suno_settings(getattr(project, "suno_settings", "") or "")
    arrangement = ss.get("arrangement", "single")
    rotation = list(ss.get("rotate_instruments", []))
    if arrangement == "rotate" and len(rotation) < 2:
        # Chọn «mỗi bài 1 nhạc cụ» nhưng chưa đủ 2 nhạc cụ → gợi ý theo thể loại
        # (nhạc cụ của project đứng đầu) thay vì lặng lẽ về 1 nhạc cụ.
        from backend.video import music_spec
        lead = rotation[0] if rotation else (getattr(project, "instrument", "") or "")
        genre = music_spec.find_genre(getattr(project, "music_style", "") or "")
        rotation = music_spec.suggested_rotation(lead, genre["key"], 4)
    return {"arrangement": arrangement, "rotate_instruments": rotation,
            "bpm": int(ss.get("bpm") or 0)}


def music_hints(project) -> dict:
    """{"style": ..., "exclude": ...} — ý tưởng Style / Exclude Styles (có thể rỗng)."""
    ss = normalize_suno_settings(getattr(project, "suno_settings", "") or "")
    return {"style": ss.get("style_hint", ""), "exclude": ss.get("exclude_hint", "")}


def resolve_lead_instrument(instrument: str, music_style: str, suno_settings: Any) -> str:
    """Nhạc cụ lưu vào project theo phối khí (form tạo project chỉ bắt chọn 1 nhạc
    cụ ở chế độ «1 nhạc cụ chủ đạo»):
      • rotate     → nhạc cụ ĐẦU của danh sách xoay vòng (ảnh/clip dùng nhạc cụ này);
      • orchestral → giọng solo người dùng chọn, trống → tự chọn theo thể loại;
      • single     → giữ nguyên (rỗng = thiếu)."""
    from backend.video import music_spec
    ss = normalize_suno_settings(suno_settings)
    arrangement = ss.get("arrangement", "single")
    instrument = (instrument or "").strip()
    genre = music_spec.find_genre(music_style or "")
    if arrangement == "rotate":
        rot = ss.get("rotate_instruments") or []
        if rot:
            return rot[0]
        return instrument or music_spec.suggested_rotation("", genre["key"], 2)[0]
    if arrangement == "orchestral" and not instrument:
        return music_spec.orchestra_solo(genre["key"])
    return instrument


def dump_suno_settings(raw: Any) -> str:
    data = normalize_suno_settings(raw)
    return json.dumps(data, ensure_ascii=False) if data else ""


def suno_overrides(project, *, for_batch: bool = False) -> dict:
    """Override cấu hình Suno từ project. Lô: bỏ auto_continue (lô tự điều khiển
    chuỗi Mix → Video) và kèm trần tải = số bài mục tiêu."""
    ov = normalize_suno_settings(getattr(project, "suno_settings", "") or "")
    for key in (*ARRANGEMENT_KEYS, *HINT_KEYS):
        ov.pop(key, None)            # đọc thẳng từ project khi viết prompt
    if for_batch:
        ov.pop("auto_continue_workflow", None)
    if "target_tracks" in ov:
        ov["max_new_song_downloads"] = ov["target_tracks"]
    return ov


def normalize_sample_rate(v: Any) -> int:
    try:
        v = int(v or 0)
    except (TypeError, ValueError):
        return 0
    return v if v in SAMPLE_RATES else 0


def normalize_bit_depth(v: Any) -> int:
    try:
        return 24 if int(v) == 24 else 32
    except (TypeError, ValueError):
        return 32


# ══════════════════════════════════════════════════════════════════
# GỢI Ý BPM THEO THỂ LOẠI (chỉ hiển thị trên giao diện — tiếng Việt)
# ══════════════════════════════════════════════════════════════════
# Khoá = music_spec.GENRES[*].key. Mỗi thể loại: 3 mức chậm / vừa / nhanh (dải
# BPM) + giá trị gợi ý. "orchestral" = gợi ý khi chọn phối khí dàn giao hưởng.
BPM_GUIDE: dict[str, dict] = {
    "sleep": {"slow": (40, 48), "normal": (48, 56), "fast": (56, 62), "suggest": 52,
              "note": "Ngủ sâu: chậm hơn nhịp tim lúc nghỉ (~60) giúp dễ ngủ; trên 62 dễ bị tỉnh."},
    "meditation": {"slow": (50, 56), "normal": (56, 64), "fast": (64, 72), "suggest": 60,
                   "note": "Thiền: ~60 BPM khớp nhịp thở chậm; chậm hơn cho thiền sâu."},
    "zen": {"slow": (48, 56), "normal": (56, 64), "fast": (64, 72), "suggest": 60,
            "note": "Zen / nhạc cụ Á Đông: rubato tự do, nhịp chỉ là khung thở."},
    "ambient": {"slow": (50, 60), "normal": (60, 70), "fast": (70, 80), "suggest": 64,
                "note": "Ambient: lớp pad trôi chậm; nhanh hơn 80 mất cảm giác lơ lửng."},
    "spa": {"slow": (55, 62), "normal": (62, 70), "fast": (70, 78), "suggest": 66,
            "note": "Spa / healing / yoga: vừa phải, êm; yoga flow có thể lên 70–78."},
    "lofi": {"slow": (65, 72), "normal": (72, 85), "fast": (85, 95), "suggest": 80,
             "note": "Lofi: 70–85 là chuẩn học bài/làm việc; 85–95 có độ nhún rõ hơn."},
    "focus": {"slow": (56, 62), "normal": (62, 72), "fast": (72, 80), "suggest": 66,
              "note": "Focus: nhịp đều 60–72 giúp tập trung lâu; nhanh hơn 80 dễ gây xao nhãng."},
    "relaxing": {"slow": (58, 62), "normal": (62, 68), "fast": (68, 74), "suggest": 65,
                 "note": "Relaxing: đều đều ~65 BPM, không beat/drum/bass, màu tươi hướng thiên nhiên."},
    "cafe": {"slow": (70, 85), "normal": (85, 110), "fast": (110, 130), "suggest": 92,
             "note": "Cafe: chậm = jazz ballad, vừa = bossa nova, nhanh = swing nhẹ."},
    "orchestral": {"slow": (55, 70), "normal": (72, 90), "fast": (92, 112), "suggest": 66,
                   "note": "Dàn giao hưởng: Adagio (chậm) 55–70, Andante (vừa) 72–90, "
                           "Moderato (nhanh) 92–112."},
}
TEMPO_LABELS = {"slow": "Chậm", "normal": "Bình thường", "fast": "Nhanh"}


def bpm_guide() -> list[dict]:
    """Bảng gợi ý cho giao diện (kèm nhãn thể loại từ music_spec)."""
    from backend.video import music_spec
    labels = {g["key"]: g["label"] for g in music_spec.GENRES}
    labels["orchestral"] = "Dàn nhạc giao hưởng (phối khí)"
    out = []
    for key, g in BPM_GUIDE.items():
        out.append({"genre": key, "label": labels.get(key, key), "suggest": g["suggest"],
                    "note": g["note"],
                    "levels": [{"level": lv, "label": TEMPO_LABELS[lv],
                                "min": g[lv][0], "max": g[lv][1]}
                               for lv in ("slow", "normal", "fast")]})
    return out


def tempo_level(genre_key: str, bpm: int) -> str:
    """slow | normal | fast so với thể loại (dưới dải chậm = slow, trên = fast)."""
    g = BPM_GUIDE.get(genre_key) or BPM_GUIDE["meditation"]
    if bpm < g["normal"][0]:
        return "slow"
    if bpm > g["normal"][1]:
        return "fast"
    return "normal"
