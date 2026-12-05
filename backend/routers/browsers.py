"""
browsers.py — Hiện/Ẩn cửa sổ trình duyệt automation + popup «cần bạn xử lý»
(2026-12-05). Chỉ thao tác CỬA SỔ (Win32), không đụng trang/đăng nhập.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.video import browser_windows as bw

router = APIRouter(prefix="/api/browsers", tags=["browsers"])


class AutoHideBody(BaseModel):
    hide: bool


@router.get("")
def browsers_state():
    """Trình duyệt đang mở (ẩn/hiện) + popup chưa đóng + cài đặt «tự ẩn»."""
    bw.prune()
    return {"auto_hide": bw.auto_hide(), "supported": bw._win(),
            "browsers": bw.list_browsers(),
            "alerts": bw.list_alerts()}


@router.put("/auto-hide")
def browsers_auto_hide(body: AutoHideBody):
    return {"auto_hide": bw.set_auto_hide(body.hide)}


@router.post("/{browser_id}/show")
def browser_show(browser_id: str):
    if not bw.show(browser_id):
        raise HTTPException(404, "Trình duyệt này đã đóng.")
    return {"ok": True}


@router.post("/{browser_id}/hide")
def browser_hide(browser_id: str):
    if not bw.hide(browser_id):
        raise HTTPException(404, "Trình duyệt này đã đóng.")
    return {"ok": True}


@router.post("/show-all")
def browsers_show_all():
    return {"count": bw.set_all(False)}


@router.post("/hide-all")
def browsers_hide_all():
    return {"count": bw.set_all(True)}


@router.post("/alerts/{alert_id}/dismiss")
def alert_dismiss(alert_id: str):
    return {"ok": bw.dismiss_alert(alert_id)}
