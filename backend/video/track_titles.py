"""Đặt tên bài TRƯỚC khi Create trên Suno (2026-12-09) + file txt để upload YouTube.

Nguyên tắc (docs/production-principles.md):
- Mỗi bài trong mix là 1 bài LẺ MỚI → 1 tên riêng, không trùng trong project và
  không trùng các tên đã dùng ở project trước (sổ data/track_titles_used.json).
- Tên lên kế hoạch ngay khi lập batch Suno (trước lượt Create đầu tiên), ghi vào
  <thư mục project>/tracklist_youtube.txt để người dùng dán vào YouTube.
- Bài import nhận tên theo thứ tự → suno_tracks/track_titles.json (tên file WAV
  → tên bài). Mix dùng đúng tên đó cho mốc thời gian, rồi ghi lại txt kèm mốc.
- Mô tả YouTube vẫn KHÔNG chèn tracklist (quyết định 2026-10-07) — txt chỉ để
  người dùng tự dán khi cần.
Prompt gửi model 100% tiếng Anh.
"""
from __future__ import annotations

import json
import random
import re
import threading
from pathlib import Path
from typing import Iterable, Optional

from backend.video import config as vconfig

LEDGER = vconfig._ROOT / "data" / "track_titles_used.json"
PLAN_TXT = "tracklist_youtube.txt"
SIDECAR = "track_titles.json"
_AVOID_IN_PROMPT = 250
_lock = threading.Lock()

_ADJ = ["Amber", "Velvet", "Silver", "Hushed", "Golden", "Misty", "Lantern-lit",
        "Rain-kissed", "Moonlit", "Sunlit", "Drifting", "Quiet", "Tender", "Gentle",
        "Faded", "Slow", "Soft", "Warm", "Pale", "Distant", "Little", "Sleepy",
        "Wandering", "Linen", "Honeyed", "Frosted", "Willow", "Cedar", "Copper",
        "Lavender", "Cobalt", "Ivory", "Morning", "Evening", "Midnight", "Spring",
        "Autumn", "Winter", "Summer", "Harbor", "Garden", "Window", "Paper"]
_NOUN = ["Letters", "Footsteps", "Lanterns", "Petals", "Ripples", "Embers", "Echoes",
         "Pages", "Streets", "Rooftops", "Meadows", "Tides", "Clouds", "Steps",
         "Bridges", "Windows", "Teacups", "Postcards", "Fireflies", "Sparrows",
         "Orchards", "Harbors", "Hallways", "Gardens", "Rivers", "Daydreams",
         "Memories", "Reveries", "Whispers", "Breezes", "Shadows", "Puddles",
         "Candles", "Blossoms", "Corners", "Balconies", "Horizons", "Notebooks"]
_PLACE = ["the Old Café", "the Quiet Shore", "the Window Seat", "the Rainy Square",
          "the Garden Gate", "the Harbor Lights", "the Sleeping Town", "the Hilltop",
          "the Bookshop", "the Last Train", "the River Bend", "the Lantern Path",
          "the Orchard", "the Courtyard", "the Morning Market", "the Willow Lane"]


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def load_used() -> list[str]:
    try:
        data = json.loads(Path(LEDGER).read_text(encoding="utf-8"))
        return [str(x) for x in data if isinstance(x, str)]
    except Exception:
        return []


def _save_used(names: list[str]) -> None:
    p = Path(LEDGER)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(names, ensure_ascii=False, indent=1) + "\n",
                 encoding="utf-8", newline="\n")


def _clean(name: str) -> str:
    name = re.sub(r"^\s*\d+[\.\)\-:]\s*", "", str(name)).strip().strip("\"'“”")
    return re.sub(r"\s+", " ", name)[:60]


def _fallback(count: int, taken: set[str], rng: random.Random) -> list[str]:
    out: list[str] = []
    patterns = (
        lambda: f"{rng.choice(_ADJ)} {rng.choice(_NOUN)}",
        lambda: f"{rng.choice(_NOUN)} of {rng.choice(_PLACE)}",
        lambda: f"{rng.choice(_ADJ)} {rng.choice(_NOUN)} at {rng.choice(_PLACE)}",
    )
    tries = 0
    while len(out) < count and tries < count * 200:
        tries += 1
        n = rng.choice(patterns)()
        k = _norm(n)
        if k and k not in taken:
            taken.add(k)
            out.append(n)
    i = 1
    while len(out) < count:              # cạn tổ hợp (rất hiếm)
        n = f"{rng.choice(_ADJ)} {rng.choice(_NOUN)} {i}"
        i += 1
        if _norm(n) not in taken:
            taken.add(_norm(n))
            out.append(n)
    return out


def _ask_model(count: int, context: dict, avoid: list[str], api_config) -> list[str]:
    from openai import OpenAI
    model = api_config.model
    if not model or model.lower().startswith("claude"):
        model = "gpt-4o-mini"
    title = context.get("title") or ""
    instrument = context.get("instrument") or ""
    mood = context.get("mood") or ""
    prompt = (
        f"Create exactly {count} distinct English titles for instrumental tracks in "
        f"one YouTube music compilation.\n"
        f"Compilation title: {title}\nLead instrument: {instrument}\nMood/genre: {mood}\n"
        "Rules:\n"
        "- Each title 2-5 words, evocative and specific (small scenes, places, "
        "moments, weather, objects), fitting the mood.\n"
        "- Vary the structure: some 'X of Y', some 'Adjective Noun', some short "
        "phrases; do not start more than two titles with the same word.\n"
        "- No numbering, no quotes, no emojis, no artist names, no instrument name "
        "in every title, no generic words like 'Track' or 'Song'.\n"
        "- Every title must be different from each other and from the AVOID list.\n"
        "- Return ONLY a JSON array of strings.\n"
        f"AVOID: {json.dumps(avoid[-_AVOID_IN_PROMPT:], ensure_ascii=False)}"
    )
    client = OpenAI(**api_config.to_client_kwargs())
    resp = client.chat.completions.create(
        model=model, max_tokens=max(800, count * 30),
        messages=[{"role": "user", "content": prompt}])
    text = (resp.choices[0].message.content or "").strip()
    text = text.replace("```json", "").replace("```", "").strip()
    m = re.search(r"\[.*\]", text, re.S)
    data = json.loads(m.group(0) if m else text)
    return [_clean(x) for x in data if isinstance(x, str) and _clean(x)]


def plan_titles(count: int, context: Optional[dict] = None, api_config=None,
                rng: Optional[random.Random] = None) -> tuple[list[str], str]:
    """Trả `count` tên mới (không trùng nhau, không trùng sổ) + nguồn; GHI sổ."""
    if count <= 0:
        return [], "none"
    rng = rng or random.Random()
    with _lock:
        used = load_used()
        taken = {_norm(n) for n in used}
        names: list[str] = []
        source = "rule-based"
        if api_config is not None and getattr(api_config, "is_configured", lambda: False)():
            try:
                for n in _ask_model(count, context or {}, used, api_config):
                    k = _norm(n)
                    if k and k not in taken:
                        taken.add(k)
                        names.append(n)
                    if len(names) >= count:
                        break
                if names:
                    source = "AI"
            except Exception as e:          # noqa: BLE001 — đặt tên không được chặn Suno
                print(f"  ⚠️  Đặt tên bằng AI lỗi ({e}) — dùng tên ghép sẵn.")
        if len(names) < count:
            names += _fallback(count - len(names), taken, rng)
            if source == "AI":
                source = "AI + rule-based"
        _save_used(used + names)
    return names, source


def ensure_more(existing: list[str], count: int, context: Optional[dict] = None,
                api_config=None) -> list[str]:
    """Bổ sung tên khi batch cần thêm bài (Create bù) — vẫn không trùng."""
    if len(existing) >= count:
        return list(existing)
    more, _ = plan_titles(count - len(existing), context, api_config)
    return list(existing) + more


def write_plan_txt(project_dir: Path, project_name: str, names: list[str]) -> Path:
    """tracklist_youtube.txt khi CHƯA có mix (chỉ tên, chưa có mốc thời gian)."""
    project_dir = Path(project_dir)
    project_dir.mkdir(parents=True, exist_ok=True)
    lines = [f"{project_name} — Tracklist", "",
             "(Tên dự kiến, lập trước khi tạo nhạc trên Suno. Mốc thời gian sẽ được "
             "ghi lại sau khi Mix xong.)", ""]
    lines += [f"{i}. {n}" for i, n in enumerate(names, 1)]
    p = project_dir / PLAN_TXT
    p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return p


def assign(folder: Path, mapping: dict[str, str]) -> Path:
    """Ghi/ghép suno_tracks/track_titles.json: {tên file WAV: tên bài}."""
    folder = Path(folder)
    p = folder / SIDECAR
    cur = read_sidecar(folder)
    cur.update({k: v for k, v in mapping.items() if v})
    folder.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cur, ensure_ascii=False, indent=1) + "\n",
                 encoding="utf-8", newline="\n")
    return p


def read_sidecar(folder: Path) -> dict[str, str]:
    try:
        data = json.loads((Path(folder) / SIDECAR).read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except Exception:
        return {}


def titles_for_paths(paths: Iterable[str]) -> dict[str, str]:
    """{đường dẫn track: tên đã lên kế hoạch} cho các track có sidecar."""
    out: dict[str, str] = {}
    cache: dict[Path, dict[str, str]] = {}
    for p in paths:
        pp = Path(p)
        side = cache.setdefault(pp.parent, read_sidecar(pp.parent))
        if pp.name in side:
            out[p] = side[pp.name]
    return out


def _clock(sec: float) -> str:
    sec = int(round(sec))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def write_timestamped_txt(project_dir: Path, project_name: str,
                          timestamps: list[dict]) -> Path:
    """Sau Mix: tracklist_youtube.txt = «mm:ss Tên bài» theo đúng thứ tự mix."""
    lines = [f"{project_name} — Tracklist", ""]
    for ts in timestamps:
        start = float(ts.get("start_seconds", ts.get("start", 0)) or 0)
        lines.append(f"{_clock(start)} {ts.get('name') or ''}".rstrip())
    p = Path(project_dir) / PLAN_TXT
    p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return p
