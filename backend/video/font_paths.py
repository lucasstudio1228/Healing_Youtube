"""font_paths.py — font chữ thumbnail/Short trên macOS (và Linux).

Danh mục font trong thumbnail.py/shorts.py ghi theo đường dẫn Windows
(C:/Windows/Fonts/…). Trên Windows giữ NGUYÊN. Trên macOS mỗi file được đổi sang
font tương đương có sẵn trong máy (Arial, Palatino, Papyrus, Copperplate…);
không có bản tương đương → giữ đường dẫn cũ (không tồn tại) và code sẵn có tự
bỏ qua, rơi về font dự phòng có đủ dấu tiếng Việt.
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

_MAC_DIRS = (
    Path("/System/Library/Fonts/Supplemental"),
    Path("/System/Library/Fonts"),
    Path("/Library/Fonts"),
    Path.home() / "Library/Fonts",
)
_LINUX_DIRS = (Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
               Path.home() / ".local/share/fonts", Path.home() / ".fonts")

# Tên file Windows (viết thường) → các file macOS tương đương, ưu tiên trước.
_MAC_EQUIV: dict[str, tuple[str, ...]] = {
    # Không chân — đủ dấu tiếng Việt
    "segoeuib.ttf": ("Arial Bold.ttf", "Helvetica.ttc"),
    "seguibl.ttf": ("Arial Black.ttf", "Arial Bold.ttf"),
    "seguisb.ttf": ("Arial Bold.ttf", "Helvetica.ttc"),
    "segoeui.ttf": ("Arial.ttf", "Helvetica.ttc"),
    "arialbd.ttf": ("Arial Bold.ttf",),
    "arial.ttf": ("Arial.ttf",),
    "ariblk.ttf": ("Arial Black.ttf", "Arial Bold.ttf"),
    "impact.ttf": ("Impact.ttf",),
    "tahomabd.ttf": ("Tahoma Bold.ttf",),
    "verdanab.ttf": ("Verdana Bold.ttf",),
    "trebucbd.ttf": ("Trebuchet MS Bold.ttf",),
    "georgiab.ttf": ("Georgia Bold.ttf",),
    "timesbd.ttf": ("Times New Roman Bold.ttf",),
    "gilsanub.ttf": ("GillSans.ttc",),
    "gilc____.ttf": ("GillSans.ttc",),
    "tcceb.ttf": ("Futura.ttc",),
    "fradmcn.ttf": ("Futura.ttc",),
    "brlnsdb.ttf": ("Futura.ttc",),
    "erasbd.ttf": ("Futura.ttc",),
    "bauhs93.ttf": ("Futura.ttc",),
    # Serif
    "palab.ttf": ("Palatino.ttc", "Georgia Bold.ttf"),
    "bod_b.ttf": ("Bodoni 72.ttc", "Didot.ttc"),
    "bellb.ttf": ("Baskerville.ttc", "Georgia Bold.ttf"),
    "htowert.ttf": ("Baskerville.ttc",),
    "rock.ttf": ("Rockwell.ttc", "American Typewriter.ttc"),
    "pertibd.ttf": ("Trajan Pro.ttf", "Copperplate.ttc"),
    "castelar.ttf": ("Copperplate.ttc",),
    "engr.ttf": ("Copperplate.ttc",),
    "felixti.ttf": ("Copperplate.ttc",),
    "coprgtb.ttf": ("Copperplate.ttc",),
    "harngton.ttf": ("Herculanum.ttf", "Baskerville.ttc"),
    "oldengl.ttf": ("Luminari.ttf",),
    "coopbl.ttf": ("Cooper Black.ttf", "Chalkboard.ttc"),
    # Thư pháp / viết tay
    "segoescb.ttf": ("SnellRoundhand.ttc", "Apple Chancery.ttf"),
    "mtcorsva.ttf": ("Apple Chancery.ttf",),
    "lcallig.ttf": ("Apple Chancery.ttf",),
    "brushsci.ttf": ("Brush Script.ttf",),
    "vivaldii.ttf": ("SnellRoundhand.ttc",),
    "itcedscr.ttf": ("SnellRoundhand.ttc",),
    "kunstler.ttf": ("SnellRoundhand.ttc",),
    "pristina.ttf": ("Apple Chancery.ttf",),
    "freescpt.ttf": ("Brush Script.ttf",),
    "rage.ttf": ("Brush Script.ttf",),
    "papyrus.ttf": ("Papyrus.ttc",),
    "segoeprb.ttf": ("MarkerFelt.ttc", "Chalkboard.ttc"),
    "inkfree.ttf": ("Chalkboard.ttc", "MarkerFelt.ttc"),
    "bradhitc.ttf": ("Bradley Hand Bold.ttf", "Chalkboard.ttc"),
    "lhandw.ttf": ("Bradley Hand Bold.ttf", "Noteworthy.ttc"),
    "snap____.ttf": ("Chalkduster.ttf",),
    "showg.ttf": ("Chalkduster.ttf",),
    # Dòng phụ (SUB_FONTS)
    "gabriola.ttf": ("Apple Chancery.ttf",),
    "pala.ttf": ("Palatino.ttc",),
    "segoepr.ttf": ("MarkerFelt.ttc", "Noteworthy.ttc"),
    "brlnsr.ttf": ("Futura.ttc",),
    "coprgtl.ttf": ("Copperplate.ttc",),
    "gil_____.ttf": ("GillSans.ttc",),
    "bell.ttf": ("Baskerville.ttc",),
    "goudos.ttf": ("Baskerville.ttc",),
    "tcm_____.ttf": ("Futura.ttc",),
    "gara.ttf": ("Baskerville.ttc", "Georgia.ttf"),
    "century.ttf": ("Georgia.ttf",),
    "bkant.ttf": ("Palatino.ttc",),
    "lsans.ttf": ("LucidaGrande.ttc", "Helvetica.ttc"),
    "lbrite.ttf": ("Baskerville.ttc",),
    "candara.ttf": ("Optima.ttc", "Avenir.ttc"),
    "corbel.ttf": ("Avenir Next.ttc", "Avenir.ttc"),
    "constan.ttf": ("Georgia.ttf",),
    "georgia.ttf": ("Georgia.ttf",),
    "trebuc.ttf": ("Trebuchet MS.ttf",),
    "verdana.ttf": ("Verdana.ttf",),
    # Chữ Hán (con dấu ink_seal)
    "msyhbd.ttc": ("STHeiti Medium.ttc", "PingFang.ttc", "Hiragino Sans GB.ttc"),
    "msyh.ttc": ("STHeiti Light.ttc", "PingFang.ttc", "Hiragino Sans GB.ttc"),
    "simsun.ttc": ("Songti.ttc", "STHeiti Light.ttc"),
}


@lru_cache(maxsize=1)
def _font_index() -> dict[str, str]:
    """tên file viết thường → đường dẫn, quét các thư mục font của máy."""
    dirs = _MAC_DIRS if sys.platform == "darwin" else _LINUX_DIRS
    idx: dict[str, str] = {}
    for d in dirs:
        try:
            if not d.is_dir():
                continue
            for p in d.rglob("*"):
                if p.suffix.lower() in (".ttf", ".ttc", ".otf"):
                    idx.setdefault(p.name.lower(), str(p))
        except OSError:
            continue
    return idx


def resolve(path: str) -> str:
    """Windows: trả nguyên. Nơi khác: file cùng tên → bản tương đương → nguyên."""
    if sys.platform == "win32" or not path:
        return path
    if Path(path).exists():
        return path
    name = Path(path.replace("\\", "/")).name.lower()
    idx = _font_index()
    if name in idx:
        return idx[name]
    for alt in _MAC_EQUIV.get(name, ()):
        hit = idx.get(alt.lower())
        if hit:
            return hit
    return path


def resolve_all(paths: list[str]) -> list[str]:
    out: list[str] = []
    for p in paths:
        r = resolve(p)
        if r not in out:
            out.append(r)
    return out


__all__ = ["resolve", "resolve_all"]
