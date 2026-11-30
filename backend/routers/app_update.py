"""Cập nhật phần mềm từ GitHub — xem/kiểm tra phiên bản, cập nhật ngay, bật/tắt
tự cập nhật lúc mở app (logic ở updater.py gốc repo, dùng chung với launcher)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

import updater
from backend.database import get_session

router = APIRouter(prefix="/api/app", tags=["app"])


@router.get("/version")
def version(fetch: bool = False):
    """fetch=1 → hỏi GitHub (git fetch, chỉ đọc); mặc định chỉ đọc cục bộ."""
    return updater.status(updater.ROOT, do_fetch=fetch)


class AutoBody(BaseModel):
    enabled: bool


@router.post("/auto-update")
def set_auto(body: AutoBody):
    updater.save_settings(updater.ROOT, auto=body.enabled)
    return updater.status(updater.ROOT)


@router.post("/update")
def update_now(db: Session = Depends(get_session)):
    """Cập nhật ngay khi KHÔNG có tác vụ chạy. pip (nếu requirements đổi) để
    lần mở app sau — thư viện đang nạp bị Windows khoá."""
    from backend.routers.tasks import active_tasks
    running = active_tasks(db).get("tasks") or []
    if running:
        raise HTTPException(409, f"Đang có {len(running)} tác vụ chạy — chờ xong rồi "
                                 "cập nhật (hoặc đóng app, lần mở sau tự cập nhật).")
    logs: list[str] = []
    res = updater.apply_update(updater.ROOT, log=logs.append, run_post=False)
    res["log"] = logs
    res["restart_required"] = bool(res.get("updated"))
    return res
