"""
premaster.py — LÀM SẠCH + CÂN TONE từng bài nhạc không lời TRƯỚC khi master/Mix.

2026-12-15 người dùng yêu cầu: «tất cả những công cụ master tốt nhất cho nhạc
không lời đều được đưa vào tool để xử lý các bản nhạc trước khi mix» + «mọi thứ
nằm trong quy trình automate workflow». Chạy TỰ ĐỘNG trong mastering_service
(mỗi lần Mix), không có bước tay.

Nguồn tham khảo (đã nghiên cứu + đo thật 43 bài Suno của tool):
  • Deezer — «A Fourier Explanation of AI-music Artifacts» (ISMIR 2025): lớp
    deconvolution của model nhạc AI sinh ĐỈNH PHỔ HẸP cách đều (Suno/Udio).
    Đo thật: đỉnh hẹp ≥2.5 kHz rơi đúng bội số 200 Hz gấp ~6× ngẫu nhiên
    (3200/3400/…/16000/17200 Hz), nhiều đỉnh lặp lại giữa các bài.
  • Hướng dẫn xử lý artifact Suno (shimmer 8–16 kHz, fizz 5–8 kHz, hiss chỉ
    trong đoạn lặng, không boost «air» khi không có nội dung, LPF ~18–20 kHz).
  • Matchering (khớp đáp tần theo bản tham chiếu) — ở đây tham chiếu = trung vị
    tone của chính các bài trong project → các bài liền mạch khi Mix.
  • Chạm Music Box / XONE Mastering Pro (dynamic EQ chống chói 3.5 kHz, de-ess
    6.8 kHz, chống hiss 11.5 kHz; de-click; limiter true-peak 4× oversampling).
  • Keel: chuỗi tone → limiter true-peak → khớp LUFS chính xác.

Chuỗi (mỗi bước chỉ chạy khi đo thấy cần):
  1. Phân tích: clip, đỉnh hẹp AI, tone 1/3 octave, độ chói theo từng khung,
     hiss đoạn lặng, băng thông (bài «đục»).
  2. De-clip (ffmpeg adeclip) — chỉ khi có mẫu chạm 0 dBFS; De-click (LPC + AR).
  3. Notch đỉnh AI (biquad rất hẹp) + De-Hum 50/60 Hz & hài (vạch đứng yên).
  4. STFT: khớp tone về tham chiếu project (±3 dB, không boost dải trống),
     dynamic EQ chói/fizz/shimmer, giảm hiss đoạn lặng, low-pass mềm ~19 kHz.
Sau đó mastering_service làm tiếp: highpass, mono bass, nén nhẹ, gain tuyến
tính đúng LUFS, limiter true-peak -1 dBTP, đo kiểm lại.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path

import numpy as np

N_FFT = 4096
HOP = 1024
TONE_REF_NAME = "_tone_ref.json"
_VERSION = 2

DEFAULT_PREMASTER: dict = {
    "enabled": True,
    "declip": {"enabled": True, "min_samples": 3, "level": 0.999},
    # De-click RIÊNG (không dùng ffmpeg adeclick: mặc định đổi 3–5 % mẫu nhạc sạch,
    # gọt attack 2–12 kHz; ngưỡng cao thì bỏ sót). Dò xung CÔ LẬP trong phần dư LPC
    # (mức trước/sau như nhau → không phải onset nhạc) rồi vá bằng nội suy AR
    # (LSAR) đúng vài ms. 43 bài Suno: 574 click, 1/3 rơi đúng lưới khung 20 ms.
    "declick": {"enabled": True, "threshold": 10.0, "iso_db": 3.0, "max_ms": 2.0,
                "max_events": 400, "lpc_order": 32, "fill_order": 160},
    # De-Hum 50/60 Hz + hài: chỉ khử vạch ĐỨNG YÊN suốt bài (≥80 % đoạn 16 s) và
    # nằm ĐÚNG k×f0 (±0.3 Hz) → không đụng nốt nhạc ngân dài (vd F4 349.2 Hz).
    "dehum": {"enabled": True, "bases": [50.0, 60.0], "harmonics": 8,
              "min_prom_db": 10.0, "harm_prom_db": 8.0, "steady": 0.8,
              "track_hz": 0.5, "exact_hz": 0.3, "max_cut_db": 20.0, "bandwidth_hz": 1.0},
    "ai_peaks": {"enabled": True, "min_freq_hz": 2500, "min_prominence_db": 8.0,
                 "max_width_hz": 8.0, "grid_hz": 200, "grid_tol_hz": 2.0,
                 "peer_tol_hz": 3.0, "min_peers": 2, "max_cut_db": 12.0,
                 "keep_db": 2.0, "max_notches": 24},
    "tone_match": {"enabled": True, "strength": 0.7, "max_cut_db": 4.0,
                   "max_boost_db": 2.0, "dead_zone_db": 1.0, "min_hz": 60,
                   "max_hz": 14000, "empty_band_db": 20.0},
    "dynamic_eq": {"enabled": True, "margin_db": 4.0, "ratio": 3.0, "max_cut_db": 6.0,
                   "attack_ms": 30, "release_ms": 300, "detect_ms": 400,
                   "bands": {"harsh": [2500, 5000], "fizz": [5000, 9000],
                             "shimmer": [9000, 16000]}},
    "dehiss": {"enabled": True, "from_hz": 7000, "quiet_percentile": 20,
               "min_flatness": 0.5, "max_cut_db": 4.0, "release_ms": 300},
    "lowpass": {"enabled": True, "start_hz": 18500, "stop_hz": 20000, "floor_db": -18.0},
    "muffled_hz": 7000,
}

ACTIVE_RANGE_DB = 30.0        # khung «có nhạc» = trong 30 dB của khung to nhất


def _active(tot_db: np.ndarray) -> np.ndarray:
    if not len(tot_db):
        return tot_db.astype(bool)
    return tot_db > (np.percentile(tot_db, 99) - ACTIVE_RANGE_DB)


# ── tiện ích ──────────────────────────────────────────────────────────────
def _detect_frames(pc: dict, sr: int) -> int:
    ms = float(pc["dynamic_eq"].get("detect_ms", 400))
    return max(1, int(round(ms / 1000.0 * sr / HOP)))


def merged_config(cfg: dict | None) -> dict:
    """premaster trong master_config + mặc định (khoá thiếu → mặc định)."""
    out = copy.deepcopy(DEFAULT_PREMASTER)

    def merge(base, extra):
        for k, v in (extra or {}).items():
            if isinstance(v, dict) and isinstance(base.get(k), dict):
                merge(base[k], v)
            else:
                base[k] = v
    merge(out, (cfg or {}).get("premaster") if isinstance(cfg, dict) else None)
    return out


def _pc(cfg: dict | None) -> dict:
    """Nhận master_config đầy đủ HOẶC khối premaster đã gộp."""
    if isinstance(cfg, dict) and "ai_peaks" in cfg and "tone_match" in cfg:
        return cfg
    return merged_config(cfg)


def config_signature(pcfg: dict) -> str:
    raw = json.dumps({"v": _VERSION, **pcfg}, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def _db(x):
    return 10.0 * np.log10(np.maximum(x, 1e-20))


def _third_octave_centers(sr: int) -> np.ndarray:
    k = np.arange(-20, 14)                 # ~10 Hz … ~20 kHz
    c = 1000.0 * 2.0 ** (k / 3.0)
    return c[(c >= 20) & (c < sr / 2 * 0.95)]


def _band_profile(freqs: np.ndarray, power: np.ndarray, centers: np.ndarray) -> np.ndarray:
    """Năng lượng 1/3 octave (dB) — chuẩn hoá theo tổng 60 Hz–14 kHz."""
    lo, hi = centers * 2 ** (-1 / 6), centers * 2 ** (1 / 6)
    out = np.array([power[(freqs >= a) & (freqs < b)].sum() for a, b in zip(lo, hi)])
    total = power[(freqs >= 60) & (freqs < 14000)].sum()
    return _db(out) - _db(total)


def _frames(x: np.ndarray, start: int, stop: int) -> np.ndarray:
    idx = (np.arange(start, stop) * HOP)[:, None] + np.arange(N_FFT)
    return x[idx]


def _n_frames(n: int) -> int:
    return 1 + max(0, (n + 2 * N_FFT - N_FFT)) // HOP


def _pad(x: np.ndarray) -> np.ndarray:
    n_frames = _n_frames(len(x))
    total = (n_frames - 1) * HOP + N_FFT
    return np.concatenate([np.zeros(N_FFT, x.dtype), x,
                           np.zeros(max(total - len(x) - N_FFT, 0), x.dtype)])


def _bin_freqs(sr: int) -> np.ndarray:
    return np.fft.rfftfreq(N_FFT, 1.0 / sr)


def _band_shape(freqs: np.ndarray, lo: float, hi: float, edge_oct: float = 1 / 6) -> np.ndarray:
    """Dải [lo,hi] = 1, mép cosine nâng (edge_oct octave) → 0."""
    lf = np.log2(np.maximum(freqs, 1.0))
    a, b = math.log2(lo), math.log2(hi)
    w = np.zeros_like(freqs)
    w[(lf >= a) & (lf <= b)] = 1.0
    lo_edge = (lf > a - edge_oct) & (lf < a)
    w[lo_edge] = 0.5 - 0.5 * np.cos(np.pi * (lf[lo_edge] - (a - edge_oct)) / edge_oct)
    hi_edge = (lf > b) & (lf < b + edge_oct)
    w[hi_edge] = 0.5 + 0.5 * np.cos(np.pi * (lf[hi_edge] - b) / edge_oct)
    return w


# ── phân tích ─────────────────────────────────────────────────────────────
def _narrow_peaks(mono: np.ndarray, sr: int, pc: dict) -> list[list[float]]:
    """Đỉnh phổ HẸP (độ phân giải 1 Hz, Welch) — ứng viên artifact AI."""
    from scipy import signal
    from scipy.ndimage import median_filter
    ap = pc["ai_peaks"]
    nper = int(sr)
    if len(mono) < nper * 4:
        return []
    fr, p = signal.welch(mono, sr, nperseg=nper, noverlap=nper // 2)
    pdb = _db(p)
    prom = pdb - median_filter(pdb, size=301, mode="nearest")
    pk, _ = signal.find_peaks(prom, height=float(ap["min_prominence_db"]), distance=3)
    if not len(pk):
        return []
    width = signal.peak_widths(prom, pk, rel_height=0.5)[0] * (fr[1] - fr[0])
    top = min(20000.0, sr / 2 - 500)
    out = [[round(float(fr[i]), 1), round(float(prom[i]), 1), round(float(w), 1)]
           for i, w in zip(pk, width)
           if float(ap["min_freq_hz"]) <= fr[i] <= top and w <= float(ap["max_width_hz"])]
    return out


def _hum_lines(mono: np.ndarray, sr: int, pc: dict) -> dict | None:
    """Dò tiếng ù điện 50/60 Hz (+ hài) — vạch hẹp, ĐỨNG YÊN suốt bài.

    Hạ mẫu về 2 kHz, Welch 0.25 Hz trên từng đoạn 16 s; một vạch k×f0 tính là
    ù khi nhô ≥ ngưỡng ở ≥80 % số đoạn và tần số lệch ≤ exact_hz so với k×f0
    (f0 đo thật, cho phép trôi ±track_hz như lưới điện)."""
    from scipy import signal
    from scipy.ndimage import median_filter
    dh = pc.get("dehum") or {}
    if not dh.get("enabled", True) or sr < 4000:
        return None
    fs = 2000
    x = signal.resample_poly(mono, fs, int(sr))
    seg = 16 * fs
    nseg = len(x) // seg
    if nseg < 2:
        return None
    nper = 4 * fs
    res = fs / nper
    track = float(dh["track_hz"])
    best = None
    for base in dh["bases"]:
        base = float(base)
        ks = [k for k in range(1, int(dh["harmonics"]) + 1) if k * base <= 900]
        prom = np.zeros((nseg, len(ks)))
        freq = np.zeros((nseg, len(ks)))
        for i in range(nseg):
            fr, p = signal.welch(x[i * seg:(i + 1) * seg], fs, nperseg=nper,
                                 noverlap=nper // 2)
            pdb = _db(p)
            pr = pdb - median_filter(pdb, size=int(20 / res) | 1, mode="nearest")
            for j, k in enumerate(ks):
                sel = np.where(np.abs(fr - k * base) <= track * (1 if k == 1 else k))[0]
                m = sel[np.argmax(pr[sel])]
                prom[i, j], freq[i, j] = pr[m], fr[m]
        steady = float(dh["steady"])
        on0 = prom[:, 0] >= float(dh["min_prom_db"])
        if on0.mean() < steady or np.median(prom[:, 0]) < float(dh["min_prom_db"]):
            continue
        f0 = float(np.median(freq[on0, 0]))
        if abs(f0 - base) > track or float(np.std(freq[on0, 0])) > float(dh["exact_hz"]):
            continue
        lines = []
        last_k = 0
        for j, k in enumerate(ks):
            if k - last_k > 2:
                break                       # ù điện = chuỗi hài LIỀN (hở ≤1 bậc); vạch lẻ
                                            # bậc cao (vd 7×50 = 350 Hz ≈ nốt F4) là nhạc
            on = prom[:, j] >= (float(dh["min_prom_db"]) if k == 1 else float(dh["harm_prom_db"]))
            if on.mean() < steady:
                continue
            fk = float(np.median(freq[on, j]))
            if abs(fk - k * f0) > float(dh["exact_hz"]):
                continue                    # lệch khỏi chuỗi hài → nốt nhạc, giữ nguyên
            lines.append([k, round(k * f0, 2), round(float(np.median(prom[on, j])), 1)])
            last_k = k
        if lines and (best is None or len(lines) > len(best["lines"])):
            best = {"base": base, "f0": round(f0, 2), "lines": lines}
    return best


def analyze(audio: np.ndarray, sr: int, cfg: dict | None = None) -> dict:
    """Đo 1 bài (float, shape (n,) hoặc (n, ch)). Trả số đo nhỏ gọn (lưu JSON được)
    + mảng theo khung (khoá «_frames», không lưu)."""
    pc = _pc(cfg)
    a = np.asarray(audio, dtype=np.float32)
    a = a[:, None] if a.ndim == 1 else a
    mono = a.mean(axis=1)
    dc = pc["declip"]
    clip = int((np.abs(a) >= float(dc["level"])).sum())

    freqs = _bin_freqs(sr)
    bands = {name: (float(lo), float(hi)) for name, (lo, hi) in pc["dynamic_eq"]["bands"].items()}
    masks = {name: (freqs >= lo) & (freqs < min(hi, sr / 2)) for name, (lo, hi) in bands.items()}
    hiss_mask = (freqs >= float(pc["dehiss"]["from_hz"])) & (freqs < min(16000.0, sr / 2))
    win = np.hanning(N_FFT + 1)[:-1].astype(np.float32)
    xp = _pad(mono)
    nf = _n_frames(len(mono))
    sum_p = np.zeros(len(freqs))
    tot_e = np.zeros(nf)
    band_e = {k: np.zeros(nf) for k in bands}
    flat = np.zeros(nf)
    step = 256
    for f0 in range(0, nf, step):
        f1 = min(nf, f0 + step)
        spec = np.fft.rfft(_frames(xp, f0, f1) * win, axis=1)
        pw = (spec.real ** 2 + spec.imag ** 2).astype(np.float64)
        sum_p += pw.sum(axis=0)
        tot_e[f0:f1] = pw.sum(axis=1)
        for k, m in masks.items():
            band_e[k][f0:f1] = pw[:, m].sum(axis=1) if m.any() else 0.0
        h = pw[:, hiss_mask] + 1e-20
        if h.shape[1]:
            flat[f0:f1] = np.exp(np.log(h).mean(axis=1)) / h.mean(axis=1)
    centers = _third_octave_centers(sr)
    profile = _band_profile(freqs, sum_p, centers)

    # Băng thông: tần số cao nhất còn nội dung (phổ làm mượt trong 70 dB của đỉnh).
    from scipy.ndimage import median_filter, uniform_filter1d
    sm = median_filter(_db(sum_p), size=9, mode="nearest")
    bw = float(freqs[np.where(sm > sm.max() - 70.0)[0].max()]) if len(sm) else 0.0

    tot_db = _db(tot_e)
    active = _active(tot_db)
    ratios = {}
    size = _detect_frames(pc, sr)
    tot_s = _db(uniform_filter1d(tot_e, size, mode="nearest"))
    for k in bands:
        r = _db(uniform_filter1d(band_e[k], size, mode="nearest")) - tot_s
        ratios[k] = round(float(np.median(r[active])), 2) if active.any() else None
    return {
        "sr": int(sr), "clip_samples": clip, "bandwidth_hz": round(bw),
        "centers": [round(float(c), 1) for c in centers],
        "profile": [round(float(v), 2) for v in profile],
        "ratios": ratios, "peaks": _narrow_peaks(mono.astype(np.float64), sr, pc),
        "hum": _hum_lines(mono.astype(np.float64), sr, pc),
        "_frames": {"tot_db": tot_db, "flat": flat,
                    "band_db": {k: _db(v) for k, v in band_e.items()}},
    }


def public(stats: dict) -> dict:
    """Bỏ mảng theo khung (không ghi JSON)."""
    return {k: v for k, v in (stats or {}).items() if not k.startswith("_")}


# ── kế hoạch theo project ─────────────────────────────────────────────────
def project_reference(stats: list[dict]) -> dict:
    """Tham chiếu chung = trung vị tone 1/3 octave + trung vị độ chói các bài."""
    stats = [s for s in stats if s and s.get("profile")]
    if not stats:
        return {}
    base = max(stats, key=lambda s: len(s["profile"]))
    n = len(base["profile"])
    rows = np.array([s["profile"][:n] + [np.nan] * (n - len(s["profile"])) for s in stats],
                    dtype=float)
    ref = np.nanmedian(rows, axis=0)
    ratios = {}
    for k in (base.get("ratios") or {}):
        vals = [s["ratios"].get(k) for s in stats if (s.get("ratios") or {}).get(k) is not None]
        ratios[k] = round(float(np.median(vals)), 2) if vals else None
    return {"centers": base["centers"], "profile": [round(float(v), 2) for v in ref],
            "ratios": ratios, "tracks": len(stats)}


def ai_notches(stats: dict, peers: list[dict], pc: dict) -> list[dict]:
    """Đỉnh hẹp nào là artifact AI: đúng lưới bội số 200 Hz, HOẶC lặp ở ≥2 bài khác
    cùng project. Âm nhạc thật hiếm khi tạo đỉnh rộng ≤8 Hz, nhô ≥8 dB, ≥2.5 kHz
    trùng đúng nhau giữa nhiều bài."""
    ap = pc["ai_peaks"]
    if not ap.get("enabled", True):
        return []
    grid, gtol = float(ap["grid_hz"]), float(ap["grid_tol_hz"])
    ptol, min_peers = float(ap["peer_tol_hz"]), int(ap["min_peers"])
    peer_freqs = [np.array([p[0] for p in (s.get("peaks") or [])]) for s in peers]
    out = []
    for f, prom, width in stats.get("peaks") or []:
        on_grid = grid > 0 and abs(f - round(f / grid) * grid) <= gtol
        n_peers = sum(1 for pf in peer_freqs if pf.size and np.min(np.abs(pf - f)) <= ptol)
        if not (on_grid or n_peers >= min_peers):
            continue
        cut = min(float(prom) - float(ap["keep_db"]), float(ap["max_cut_db"]))
        if cut < 1.0:
            continue
        q = float(f) / max(1.5 * float(width), 4.0)
        out.append({"freq_hz": f, "cut_db": round(cut, 1), "q": round(q, 1),
                    "why": "grid" if on_grid else f"{n_peers}_tracks"})
    out.sort(key=lambda d: -d["cut_db"])
    return out[: int(ap["max_notches"])]


def hum_notches(stats: dict, pc: dict) -> list[dict]:
    """Notch rất hẹp (băng thông ~1 Hz) cho từng vạch ù đã dò."""
    dh = pc.get("dehum") or {}
    hum = stats.get("hum") or {}
    if not dh.get("enabled", True) or not hum.get("lines"):
        return []
    bw = max(float(dh["bandwidth_hz"]), 0.25)
    out = []
    for k, f, prom in hum["lines"]:
        cut = min(float(prom) - 2.0, float(dh["max_cut_db"]))
        if cut >= 1.0:
            out.append({"freq_hz": float(f), "cut_db": round(cut, 1),
                        "q": round(float(f) / bw, 1), "why": "hum"})
    return out


def tone_curve(stats: dict, ref: dict, pc: dict) -> list[float]:
    """Hiệu chỉnh tone mỗi dải 1/3 octave (dB) về tham chiếu project."""
    tm = pc["tone_match"]
    if not tm.get("enabled", True) or not ref.get("profile") or ref.get("tracks", 0) < 2:
        return [0.0] * len(stats.get("profile") or [])
    own = np.array(stats["profile"], dtype=float)
    tgt = np.array(ref["profile"][: len(own)], dtype=float)
    if len(tgt) < len(own):
        tgt = np.concatenate([tgt, own[len(tgt):]])
    centers = np.array(stats["centers"], dtype=float)
    diff = tgt - own
    dz = float(tm["dead_zone_db"])
    diff = np.sign(diff) * np.maximum(np.abs(diff) - dz, 0.0) * float(tm["strength"])
    # Không boost dải TRỐNG (bài đục/không có nội dung) — chỉ đẩy noise lên.
    empty = own < tgt - float(tm["empty_band_db"])
    diff[(diff > 0) & empty] = 0.0
    diff = np.clip(diff, -float(tm["max_cut_db"]), float(tm["max_boost_db"]))
    diff[(centers < float(tm["min_hz"])) | (centers > float(tm["max_hz"]))] = 0.0
    if len(diff) >= 3:                     # làm mượt giữa các dải kề nhau
        diff = np.convolve(np.pad(diff, 1, mode="edge"), np.ones(3) / 3, mode="valid")
    return [round(float(v), 2) for v in diff]


def plan(stats: dict, ref: dict, peers: list[dict], cfg: dict | None = None) -> dict:
    pc = _pc(cfg)
    dc = pc["declip"]
    p = {
        "declip": bool(dc.get("enabled", True)
                       and stats.get("clip_samples", 0) >= int(dc["min_samples"])),
        "notches": ai_notches(stats, peers, pc) + hum_notches(stats, pc),
        "tone_db": tone_curve(stats, ref, pc),
        "dyn_thresholds": {},
        "muffled": bool(stats.get("bandwidth_hz", 99999) < float(pc["muffled_hz"])),
    }
    de = pc["dynamic_eq"]
    if de.get("enabled", True):
        # Ngưỡng theo CHÍNH bài (trung vị độ chói của bài + margin): chỉ bắt khoảnh
        # khắc chói/rít vọt lên. Lệch tone cố định so với project do tone_match lo.
        for k, v in (stats.get("ratios") or {}).items():
            if v is not None:
                p["dyn_thresholds"][k] = round(float(v) + float(de["margin_db"]), 2)
    return p


# ── de-click (LPC + nội suy AR) ───────────────────────────────────────────
_DC_BLOCK = 8192


def _lpc(x: np.ndarray, order: int) -> np.ndarray | None:
    from scipy.linalg import solve_toeplitz
    r = np.array([np.dot(x[:len(x) - k], x[k:]) for k in range(order + 1)])
    if r[0] <= 1e-12:
        return None
    r[0] *= 1.0001
    try:
        a = solve_toeplitz(r[:order], r[1:order + 1])
    except Exception:                                    # noqa: BLE001
        return None
    return np.concatenate([[1.0], -a]) if np.all(np.isfinite(a)) else None


def _lpc_residual(x: np.ndarray, order: int) -> np.ndarray:
    from scipy.signal import lfilter
    e = np.zeros_like(x)
    for s0 in range(0, len(x), _DC_BLOCK):
        seg = x[s0:s0 + _DC_BLOCK]
        ctx = x[max(0, s0 - _DC_BLOCK // 2): s0 + _DC_BLOCK + _DC_BLOCK // 2]
        a = _lpc(ctx * np.hanning(len(ctx)), order) if len(ctx) > order * 4 else None
        if a is None:
            continue
        full = lfilter(a, [1.0], x[max(0, s0 - order): s0 + len(seg)])
        e[s0:s0 + len(seg)] = full[-len(seg):]
    return e


def detect_clicks(x: np.ndarray, sr: int, dc: dict) -> list[tuple[int, int]]:
    """Click = phần dư LPC vọt > threshold × sigma cục bộ trong ≤ max_ms, mức
    tín hiệu 20 ms trước/sau lệch ≤ iso_db (onset nhạc làm mức sau tăng) và nổi
    hẳn so với phần dư xung quanh."""
    from scipy.ndimage import median_filter
    thr = float(dc["threshold"])
    e = _lpc_residual(x, int(dc["lpc_order"]))
    ae = np.abs(e)
    hop = max(1, int(sr * 0.001))
    w = int(sr * 0.010)
    med = median_filter(ae[::hop], size=2 * (w // hop) + 1, mode="nearest")
    sig = np.repeat(med, hop)[:len(ae)] * 1.4826 + 1e-9
    if len(sig) < len(ae):
        sig = np.pad(sig, (0, len(ae) - len(sig)), mode="edge")
    cand = np.where(ae > thr * sig)[0]
    if not len(cand):
        return []
    events = []
    s0 = prev = int(cand[0])
    gap = int(sr * 0.0005)
    for i in cand[1:]:
        if i - prev > gap:
            events.append((s0, prev + 1))
            s0 = int(i)
        prev = int(i)
    events.append((s0, prev + 1))
    out = []
    mx = int(sr * float(dc["max_ms"]) / 1000)
    g, W = int(sr * 0.002), int(sr * 0.020)
    for a_, b_ in events:
        if b_ - a_ > mx:
            continue
        pre, post = x[max(0, a_ - g - W): max(0, a_ - g)], x[b_ + g: b_ + g + W]
        if len(pre) < W // 2 or len(post) < W // 2:
            continue
        rp = math.sqrt(float(np.mean(pre ** 2))) + 1e-9
        ro = math.sqrt(float(np.mean(post ** 2))) + 1e-9
        if abs(20 * math.log10(ro / rp)) > float(dc["iso_db"]):
            continue
        ep, eo = ae[max(0, a_ - g - W): max(0, a_ - g)], ae[b_ + g: b_ + g + W]
        if ae[a_:b_].max() < thr * max(np.percentile(ep, 99), np.percentile(eo, 99)) / 3:
            continue
        out.append((a_, b_))
    return out


def _lsar_fill(x: np.ndarray, a_: int, b_: int, order: int, ctx: int = 4096) -> np.ndarray:
    """Nội suy AR bình phương tối thiểu (Janssen/Vaseghi) cho x[a_:b_]:
    R_aa·x_u = −A_uᵀ·e0 (e0 = sai số dự đoán khi chỗ hỏng = 0)."""
    from scipy.linalg import solve_toeplitz
    from scipy.signal import lfilter
    lo, hi = max(0, a_ - ctx), min(len(x), b_ + ctx)
    seg = x[lo:hi].astype(np.float64).copy()
    u0, u1 = a_ - lo, b_ - lo
    fit = np.concatenate([seg[:u0], seg[u1:]])
    order = min(order, max(len(fit) // 4, 1))
    a = _lpc(fit * np.hanning(len(fit)), order) if len(fit) > 8 else None
    if a is None:
        return x[a_:b_]
    seg[u0:u1] = 0.0
    e0 = lfilter(a, [1.0], seg)
    nu = u1 - u0
    rhs = np.array([np.dot(a[:len(e0) - (u0 + j)], e0[u0 + j:u0 + j + order + 1])
                    for j in range(nu)])
    raa = np.array([np.dot(a[:len(a) - k], a[k:]) if k <= order else 0.0 for k in range(nu)])
    try:
        xu = solve_toeplitz(raa, -rhs)
    except Exception:                                    # noqa: BLE001
        return x[a_:b_]
    return xu if np.all(np.isfinite(xu)) else x[a_:b_]


def declick(audio: np.ndarray, sr: int, cfg: dict | None = None
            ) -> tuple[np.ndarray, dict]:
    """Dò click từng kênh, hợp nhất, vá CẢ 2 kênh tại đó. Trả (audio, báo cáo)."""
    dc = _pc(cfg)["declick"]
    a = np.asarray(audio, dtype=np.float32)
    mono_in = a.ndim == 1
    a = a[:, None] if mono_in else a
    rep = {"clicks": 0}
    if not dc.get("enabled", True) or a.shape[0] < sr:
        return audio, rep
    events = []
    for ch in range(a.shape[1]):
        events += detect_clicks(a[:, ch].astype(np.float64), sr, dc)
    if not events:
        return audio, rep
    pre = max(1, int(sr * 0.000125))      # vùng dò bám sát đầu click nhưng hụt
    post = max(1, int(sr * 0.0005))       # đuôi → vá rộng thêm 0.5 ms phía sau
    merged: list[list[int]] = []
    for s0, s1 in sorted(events):
        s0, s1 = max(0, s0 - pre), min(a.shape[0], s1 + post)
        if merged and s0 <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], s1)
        else:
            merged.append([s0, s1])
    if len(merged) > int(dc["max_events"]):
        # Quá nhiều «click» → nhiều khả năng là chất liệu nhạc (vd tiếng lách tách
        # vinyl cố ý) → không vá, chỉ báo.
        rep.update(clicks=0, skipped=len(merged))
        return audio, rep
    out = np.array(a, dtype=np.float32, copy=True)
    for s0, s1 in merged:
        for ch in range(out.shape[1]):
            out[s0:s1, ch] = _lsar_fill(out[:, ch], s0, s1,
                                        int(dc["fill_order"])).astype(np.float32)
    rep["clicks"] = len(merged)
    return (out[:, 0] if mono_in else out), rep


# ── xử lý ─────────────────────────────────────────────────────────────────
def _peaking_sos(f: float, gain_db: float, q: float, sr: int) -> np.ndarray:
    """Biquad peaking (RBJ cookbook) dạng SOS."""
    a_ = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * f / sr
    alpha = math.sin(w0) / (2.0 * q)
    b0, b1, b2 = 1 + alpha * a_, -2 * math.cos(w0), 1 - alpha * a_
    a0, a1, a2 = 1 + alpha / a_, -2 * math.cos(w0), 1 - alpha / a_
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]])


def _smooth_cut(cut: np.ndarray, attack_ms: float, release_ms: float, sr: int) -> np.ndarray:
    """Làm mượt mức cắt (dB, ≥0) theo khung: attack nhanh, release chậm."""
    fs = sr / HOP
    ka = math.exp(-1.0 / max(attack_ms / 1000.0 * fs, 1e-6))
    kr = math.exp(-1.0 / max(release_ms / 1000.0 * fs, 1e-6))
    out = np.empty_like(cut)
    y = 0.0
    for i, c in enumerate(cut):
        k = ka if c > y else kr
        y = k * y + (1.0 - k) * c
        out[i] = y
    return out


def _frame_gains(stats: dict, p: dict, pc: dict, sr: int) -> tuple[dict, np.ndarray | None]:
    """Mức cắt theo khung: dynamic EQ từng dải + hiss đoạn lặng."""
    fr = stats["_frames"]
    de, dh = pc["dynamic_eq"], pc["dehiss"]
    dyn = {}
    active = _active(fr["tot_db"])
    # Độ chói đo trên cửa sổ ~0.4 s (không phải từng khung 21 ms): tiếng gõ/búa
    # đàn sáng tức thời là TỰ NHIÊN — chỉ cắt đoạn chói KÉO DÀI.
    from scipy.ndimage import uniform_filter1d
    size = _detect_frames(pc, sr)
    tot_s = _db(uniform_filter1d(10.0 ** (fr["tot_db"] / 10.0), size, mode="nearest"))
    for k, thr in (p.get("dyn_thresholds") or {}).items():
        band_s = _db(uniform_filter1d(10.0 ** (fr["band_db"][k] / 10.0), size, mode="nearest"))
        ratio = band_s - tot_s
        over = np.maximum(ratio - float(thr), 0.0)
        cut = np.minimum(over * (1.0 - 1.0 / float(de["ratio"])), float(de["max_cut_db"]))
        cut[~active] = 0.0
        cut = _smooth_cut(cut, float(de["attack_ms"]), float(de["release_ms"]), sr)
        if cut.max() >= 0.25:
            dyn[k] = cut
    hiss = None
    if dh.get("enabled", True) and active.any():
        quiet = fr["tot_db"] < np.percentile(fr["tot_db"][active], float(dh["quiet_percentile"]))
        noisy = np.clip((fr["flat"] - float(dh["min_flatness"])) / 0.3, 0.0, 1.0)
        cut = np.where(quiet & active, noisy * float(dh["max_cut_db"]), 0.0)
        cut = _smooth_cut(cut, 30.0, float(dh["release_ms"]), sr)
        if cut.max() >= 0.25:
            hiss = cut
    return dyn, hiss


def _static_curve(stats: dict, p: dict, pc: dict, sr: int) -> np.ndarray:
    """Đáp tần tĩnh theo bin (dB): khớp tone + low-pass mềm."""
    freqs = _bin_freqs(sr)
    out = np.zeros(len(freqs))
    tone = np.array(p.get("tone_db") or [], dtype=float)
    if tone.size and np.any(np.abs(tone) > 0.05):
        lc = np.log2(np.array(stats["centers"], dtype=float))
        out += np.interp(np.log2(np.maximum(freqs, 1.0)), lc, tone, left=0.0, right=0.0)
    lp = pc["lowpass"]
    if lp.get("enabled", True) and sr / 2 > float(lp["stop_hz"]):
        a, b, fl = float(lp["start_hz"]), float(lp["stop_hz"]), float(lp["floor_db"])
        t = np.clip((freqs - a) / (b - a), 0.0, 1.0)
        out += fl * (0.5 - 0.5 * np.cos(np.pi * t))
    return out


def process(audio: np.ndarray, sr: int, stats: dict, p: dict,
            cfg: dict | None = None) -> tuple[np.ndarray, dict]:
    """Áp kế hoạch lên audio (n, ch) float32. Trả (audio, báo cáo thao tác).
    De-clip làm TRƯỚC ở mastering_service (ffmpeg) — ở đây: notch + STFT."""
    from scipy import signal
    pc = _pc(cfg)
    a = np.asarray(audio, dtype=np.float32)
    mono_in = a.ndim == 1
    a = a[:, None] if mono_in else a
    out = np.array(a, dtype=np.float32, copy=True)
    notches = p.get("notches") or []
    hum = [n for n in notches if n.get("why") == "hum"]
    out, report = declick(out, sr, pc)
    out = np.asarray(out, dtype=np.float32)          # numpy 1 & 2 đều đúng
    report.update(notches=len(notches) - len(hum),
                  notch_freqs=[n["freq_hz"] for n in notches if n.get("why") != "hum"],
                  hum_freqs=[n["freq_hz"] for n in hum])

    if p.get("notches"):
        sos = np.vstack([_peaking_sos(n["freq_hz"], -abs(n["cut_db"]), n["q"], sr)
                         for n in p["notches"]])
        for ch in range(out.shape[1]):
            out[:, ch] = signal.sosfilt(sos, out[:, ch].astype(np.float64)).astype(np.float32)

    static_db = _static_curve(stats, p, pc, sr)
    dyn, hiss = _frame_gains(stats, p, pc, sr)
    report["tone_max_db"] = round(float(np.max(np.abs(p.get("tone_db") or [0.0]))), 2)
    report["dyn_max_cut_db"] = {k: round(float(v.max()), 1) for k, v in dyn.items()}
    report["dyn_mean_cut_db"] = {k: round(float(v.mean()), 2) for k, v in dyn.items()}
    report["dehiss_max_db"] = round(float(hiss.max()), 1) if hiss is not None else 0.0
    if not (np.any(np.abs(static_db) > 0.01) or dyn or hiss is not None):
        res = out[:, 0] if mono_in else out
        return res, report

    freqs = _bin_freqs(sr)
    de = pc["dynamic_eq"]
    shapes = {k: _band_shape(freqs, *de["bands"][k]) for k in dyn}
    hiss_shape = (_band_shape(freqs, float(pc["dehiss"]["from_hz"]), sr / 2, 1 / 3)
                  if hiss is not None else None)
    win = np.hanning(N_FFT + 1)[:-1].astype(np.float32)
    norm = float(np.sum(win ** 2) / HOP)    # hann² chồng 75 % → hằng số 1.5
    n = out.shape[0]
    nf = _n_frames(n)
    step = 256
    for ch in range(out.shape[1]):
        xp = _pad(out[:, ch])
        acc = np.zeros(len(xp), dtype=np.float64)
        for f0 in range(0, nf, step):
            f1 = min(nf, f0 + step)
            spec = np.fft.rfft(_frames(xp, f0, f1) * win, axis=1)
            g_db = np.broadcast_to(static_db, (f1 - f0, len(freqs))).copy()
            for k, cut in dyn.items():
                g_db -= cut[f0:f1, None] * shapes[k][None, :]
            if hiss is not None:
                g_db -= hiss[f0:f1, None] * hiss_shape[None, :]
            spec *= (10.0 ** (g_db / 20.0)).astype(np.float32)
            y = np.fft.irfft(spec, n=N_FFT, axis=1) * win
            for i in range(f1 - f0):
                s = (f0 + i) * HOP
                acc[s:s + N_FFT] += y[i]
        out[:, ch] = (acc[N_FFT:N_FFT + n] / norm).astype(np.float32)
    res = out[:, 0] if mono_in else out
    return res, report


# ── tham chiếu project (bộ đệm) ───────────────────────────────────────────
def load_reference(folder: Path, sig: str) -> dict:
    try:
        data = json.loads((Path(folder) / TONE_REF_NAME).read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("sig") == sig:
            return data
    except (OSError, ValueError):
        pass
    return {}


def save_reference(folder: Path, data: dict) -> None:
    try:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / (TONE_REF_NAME + ".tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(folder / TONE_REF_NAME)
    except OSError:
        pass
