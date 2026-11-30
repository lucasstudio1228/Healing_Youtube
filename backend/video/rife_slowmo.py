"""
video/rife_slowmo.py — Slow motion NỘI SUY KHUNG bằng RIFE (rife-ncnn-vulkan, GPU).

Vì sao: clip 24fps chậm 0.7x chỉ còn ~17 khung thật/giây; minterpolate (mci) tạo
khung trung gian nhưng có nhịp "khựng" định kỳ và rất chậm (~10 phút/clip ở
120fps). RIFE v4.6 cho khung trung gian sạch, ~40–60s/clip 8s trên GPU.

Cách làm (mỗi clip, lần lượt — GPU chỉ chạy 1 clip một lúc):
  1. ffmpeg chuẩn hoá nguồn → CFR + scale/pad đúng khung (intermediate .mp4).
  2. Chia theo ĐOẠN khung (tránh vài GB PNG cho clip dài): mỗi đoạn tách PNG,
     RIFE `-n` nội suy, chỉ giữ khung thuộc đoạn đó, encode thành 1 segment.
  3. Nối segment (concat copy) → clip chậm phát ở 1.0x đúng `out_fps`.

Toán học: RIFE đặt khung ra thứ i ở vị trí nguồn i·M/n (M = số khung vào). Tỉ lệ
r = out_fps / (src_fps·speed) (khung ra trên mỗi khung nguồn) được làm tròn về
phân số p/q nhỏ. Đoạn bắt đầu tại khung chia hết cho q, số khung vào M là bội
của q (đệm bằng khung cuối) ⇒ n = M·r nguyên ⇒ bước thời gian ĐÚNG 1/r ở mọi
đoạn, ranh giới đoạn không lệch nhịp (không khựng). Đuôi vượt khung cuối (RIFE
nhân bản khung cuối) bị cắt bỏ.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import time
from fractions import Fraction
from pathlib import Path
from typing import Callable, Optional

from . import config

# Số khung nguồn mỗi đoạn (≈ 4s ở 24fps → ~700 PNG 1080p ≈ 1.7 GB tạm).
CHUNK_SOURCE_FRAMES = 96


class RifeError(RuntimeError):
    pass


def available() -> bool:
    exe = Path(config.RIFE_EXE)
    return exe.exists() and (Path(config.RIFE_DIR) / config.RIFE_MODEL).is_dir()


def _probe_fps(path: Path) -> Fraction:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=r_frame_rate,avg_frame_rate", "-of", "json", str(path)],
        capture_output=True, text=True)
    if r.returncode != 0:
        raise RifeError(f"ffprobe lỗi: {r.stderr.strip()[:200]}")
    st = json.loads(r.stdout)["streams"][0]
    for key in ("avg_frame_rate", "r_frame_rate"):
        try:
            f = Fraction(st.get(key) or "0")
        except (ValueError, ZeroDivisionError):
            continue
        if 1 <= f <= 1000:
            return f
    return Fraction(30)


def _count_frames(path: Path) -> int:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
         "-show_entries", "stream=nb_read_packets", "-of", "json", str(path)],
        capture_output=True, text=True)
    if r.returncode != 0:
        raise RifeError(f"ffprobe đếm khung lỗi: {r.stderr.strip()[:200]}")
    return int(json.loads(r.stdout)["streams"][0]["nb_read_packets"])


def frame_ratio(src_fps: Fraction, out_fps: int, speed: float) -> Fraction:
    """Số khung ra trên mỗi khung nguồn, làm tròn về phân số mẫu ≤ 64."""
    r = Fraction(out_fps) / (Fraction(src_fps) * Fraction(speed).limit_denominator(1000))
    return r.limit_denominator(64)


def plan_chunks(n_src: int, ratio: Fraction,
                chunk: int = CHUNK_SOURCE_FRAMES) -> list[dict]:
    """Kế hoạch đoạn: [{start, real, feed, n, keep}] — start = khung nguồn đầu,
    real = số khung thật đưa vào, feed = số khung vào (đệm khung cuối tới bội q),
    n = số khung RIFE xuất (= feed·ratio, nguyên), keep = số khung giữ lại."""
    if n_src < 2:
        raise RifeError("Clip quá ngắn để nội suy (cần ≥ 2 khung).")
    q = ratio.denominator
    stride = q * max(1, round(chunk / q))
    plans: list[dict] = []
    a = 0
    while a < n_src - 1:
        last = a + stride + q >= n_src     # đoạn cuối: lấy hết phần còn lại
        real = (n_src - a) if last else (stride + q)
        feed = q * max(1, math.ceil(max(real, 2) / q))
        n = int(feed * ratio)
        if last:
            keep = math.floor((real - 1) * ratio) + 1
        else:
            keep = int(stride * ratio)
        plans.append({"start": a, "real": real, "feed": feed, "n": n, "keep": keep})
        if last:
            break
        a += stride
    return plans


def _run(cmd: list[str], cancel_check: Optional[Callable[[], bool]],
         what: str) -> None:
    # stderr → file tạm (KHÔNG dùng PIPE: ffmpeg/RIFE ghi log liên tục, ống đầy
    # khi ta chỉ poll → tiến trình treo vĩnh viễn).
    import tempfile
    if cmd and Path(cmd[0]).stem.lower() == "ffmpeg":
        cmd = [cmd[0], "-nostdin", "-hide_banner", "-loglevel", "error", *cmd[1:]]
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as log:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=log)
        try:
            while p.poll() is None:
                if cancel_check and cancel_check():
                    p.kill()
                    p.wait()
                    from .job_manager import JobCancelled
                    raise JobCancelled("Đã huỷ khi đang làm slow motion.")
                time.sleep(0.25)
        except BaseException:
            if p.poll() is None:
                p.kill()
            raise
        log.seek(0)
        err = log.read()
    if p.returncode != 0:
        raise RifeError(f"{what} lỗi (mã {p.returncode}): {(err or '').strip()[-300:]}")


def slowmo_clip(src: Path, dst: Path, speed: float, out_fps: int,
                width: int, height: int, *, work_dir: Path,
                cancel_check: Optional[Callable[[], bool]] = None,
                encoder_crf: int = 16, framing: str = "fit") -> dict:
    """Làm chậm 1 clip bằng RIFE → `dst` (H.264, out_fps, không tiếng)."""
    if not available():
        raise RifeError(f"Không thấy RIFE ({config.RIFE_EXE}).")
    work = Path(work_dir)
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    try:
        src_fps = _probe_fps(src)
        # Nguồn có fps quá cao (r ≤ 1): không cần nội suy — để ffmpeg lấy mẫu.
        ratio = frame_ratio(src_fps, out_fps, speed)
        if ratio <= 1:
            raise RifeError("fps nguồn đủ cao — không cần nội suy RIFE.")
        inter = work / "src_cfr.mp4"
        fr = f"{src_fps.numerator}/{src_fps.denominator}"
        _run(["ffmpeg", "-y", "-i", str(src), "-an",
              "-vf", config.frame_chain(width, height, framing) + f",fps={fr}",
              "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", "-g", "12",
              "-pix_fmt", "yuv420p", str(inter)], cancel_check, "ffmpeg chuẩn hoá nguồn")
        n_src = _count_frames(inter)
        plans = plan_chunks(n_src, ratio, CHUNK_SOURCE_FRAMES)
        segs: list[Path] = []
        for k, pl in enumerate(plans):
            fin, fout = work / f"in{k:03d}", work / f"out{k:03d}"
            fin.mkdir()
            fout.mkdir()
            seek = [] if pl["start"] == 0 else [
                "-ss", f"{(pl['start'] - 0.5) / float(src_fps):.6f}"]
            _run(["ffmpeg", "-y", *seek, "-i", str(inter), "-frames:v", str(pl["real"]),
                  "-start_number", "1", str(fin / "%08d.png")], cancel_check,
                 "ffmpeg tách khung")
            got = sorted(fin.glob("*.png"))
            if len(got) < 2:
                raise RifeError(f"Tách khung đoạn {k} chỉ được {len(got)} khung.")
            for i in range(len(got) + 1, pl["feed"] + 1):     # đệm tới bội q
                shutil.copyfile(got[-1], fin / f"{i:08d}.png")
            _run([str(config.RIFE_EXE), "-i", str(fin), "-o", str(fout),
                  "-n", str(pl["n"]), "-m", str(Path(config.RIFE_DIR) / config.RIFE_MODEL),
                  "-j", config.RIFE_THREADS], cancel_check, "RIFE nội suy")
            made = len(list(fout.glob("*.png")))
            keep = min(pl["keep"], made)
            if keep < 1:
                raise RifeError(f"RIFE không xuất khung nào ở đoạn {k}.")
            seg = work / f"seg{k:03d}.mp4"
            _run(["ffmpeg", "-y", "-framerate", str(out_fps), "-start_number", "1",
                  "-i", str(fout / "%08d.png"), "-frames:v", str(keep),
                  "-c:v", "libx264", "-preset", "medium", "-crf", str(encoder_crf),
                  "-pix_fmt", "yuv420p", "-r", str(out_fps), str(seg)], cancel_check,
                 "ffmpeg encode đoạn")
            shutil.rmtree(fin, ignore_errors=True)
            shutil.rmtree(fout, ignore_errors=True)
            segs.append(seg)
        tmp = dst.with_name(dst.stem + ".part.mp4")
        if len(segs) == 1:
            shutil.move(str(segs[0]), str(tmp))
        else:
            lst = work / "segs.txt"
            lst.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs),
                           encoding="utf-8")
            _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                  "-c", "copy", str(tmp)], cancel_check, "ffmpeg nối đoạn")
        tmp.replace(dst)
        return {"src_fps": float(src_fps), "frames_in": n_src, "chunks": len(plans),
                "frames_out": sum(min(p["keep"], p["n"]) for p in plans)}
    finally:
        shutil.rmtree(work, ignore_errors=True)
