"""High-level OnTrack query, task sheet download, sync, and todo orchestration."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import local_state
from .ontrack_http import _safe_filename, normalize_base_url
from .ontrack_parser import (
    ACTION_REQUIRED_STATUSES,
    OnTrackError,
    OnTrackNotFoundError,
    _iso_utc,
    _now_utc,
    _parse_civil_date,
    _sanitize_value,
    build_project_snapshot,
    grade_label,
    is_final_status,
    status_label,
)
from .paths import ensure_private_dir, save_settings

if TYPE_CHECKING:
    from .ontrack import OnTrackClient


def _matching_projects(projects: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    q = query.strip().lower()
    exact = [p for p in projects if p["unit"]["code"].lower() == q]
    if exact:
        return exact
    return [
        p for p in projects
        if q in p["unit"]["code"].lower() or q in p["unit"]["name"].lower()
    ]


def resolve_project_id(client: OnTrackClient, reference: str) -> int:
    ref = (reference or "").strip()
    if not ref:
        raise ValueError("请提供课程代码、名称或项目 ID（运行 monash ontrack courses 查看）")
    if ref.isdigit():
        val = int(ref)
        if val <= 0:
            raise ValueError("项目 ID 必须是正整数")
        return val
    active = _matching_projects(client.projects(include_inactive=False), ref)
    if len(active) == 1:
        return active[0]["id"]
    if len(active) > 1:
        ids = ", ".join(str(p["id"]) for p in sorted(active, key=lambda x: x["id"]))
        raise ValueError(f"课程 {ref} 匹配到多个项目：{ids}，请改用项目 ID")
    all_projects = client.projects(include_inactive=True)
    matched = _matching_projects(all_projects, ref)
    if len(matched) == 1:
        return matched[0]["id"]
    if len(matched) > 1:
        ids = ", ".join(str(p["id"]) for p in sorted(matched, key=lambda x: x["id"]))
        raise ValueError(f"课程 {ref} 匹配到多个项目：{ids}，请改用项目 ID")
    known = ", ".join(sorted({p["unit"]["code"] for p in all_projects})) or "无"
    raise OnTrackNotFoundError(f"找不到匹配 {ref} 的 OnTrack 课程（当前课程：{known}）")


def project_snapshot(client: OnTrackClient, project_ref: str | int) -> dict[str, Any]:
    pid = project_ref if isinstance(project_ref, int) else resolve_project_id(client, str(project_ref))
    proj = client.project(pid)
    unit = client.unit(proj["unit"]["id"])
    return build_project_snapshot(proj, unit)


def select_task(snapshot: dict[str, Any], task_ref: str) -> tuple[dict[str, Any], dict[str, Any]]:
    norm = (task_ref or "").strip().lower()
    if not norm:
        raise ValueError("请提供任务编号（如 1.1P）或 task_definition_id")
    row = next((t for t in snapshot["tasks"] if t["abbreviation"].lower() == norm), None)
    if row is None and norm.isdigit():
        tid = int(norm)
        row = next((t for t in snapshot["tasks"] if t["task_definition_id"] == tid), None)
    if row is None:
        raise OnTrackNotFoundError(
            f"项目 {snapshot['project']['id']} 中找不到任务 {task_ref}（运行 monash ontrack tasks 查看列表）"
        )
    td = next((d for d in snapshot["unit"]["task_definitions"] if d["id"] == row["task_definition_id"]), None)
    if td is None:
        raise OnTrackNotFoundError(f"找不到任务 {task_ref} 的定义")
    return row, td


def user_info(client: OnTrackClient) -> dict[str, Any]:
    method = client.auth_method()
    # 拉一次受保护接口，验证会话仍然有效
    client.projects(include_inactive=True)
    sess = client.session
    base = {"username": sess["username"], "base_url": client.base_url, "auth_method": method["method"]}
    if isinstance(sess.get("user"), dict):
        return _sanitize_value({**sess["user"], **base})
    return base


def auth_check(client: OnTrackClient) -> dict[str, Any]:
    method = client.auth_method()
    projects = client.projects(include_inactive=True)
    roles = client.roles(active_only=False)
    return _sanitize_value({
        "base_url": client.base_url,
        "username": client.session["username"],
        "auth_method": method["method"],
        "projects": len(projects),
        "unit_roles": len(roles),
        "cached_user": client.session.get("user"),
    })


def list_tasks(client: OnTrackClient, unit_ref: str, statuses: list[str] | None = None) -> list[dict[str, Any]]:
    snap = project_snapshot(client, unit_ref)
    rows = snap["tasks"]
    if statuses:
        wanted = {s.strip().lower() for s in statuses if s.strip()}
        rows = [t for t in rows if t["status"].lower() in wanted]
    return rows


def task_detail(client: OnTrackClient, unit_ref: str, task_ref: str) -> dict[str, Any]:
    snap = project_snapshot(client, unit_ref)
    row, td = select_task(snap, task_ref)
    return {
        **row,
        "project_id": snap["project"]["id"],
        "unit_code": snap["unit"]["code"],
        "unit_name": snap["unit"]["name"],
        "description": td.get("description"),
        "has_task_sheet": td.get("has_task_sheet"),
        "has_task_resources": td.get("has_task_resources"),
        "upload_requirements": td.get("upload_requirements", []),
    }


def list_chats(client: OnTrackClient, unit_ref: str) -> list[dict[str, Any]]:
    """只读列出某门课每个任务的未读导师消息数（不标已读）。"""
    snap = project_snapshot(client, unit_ref)
    return [
        {
            "task_definition_id": row["task_definition_id"],
            "task": row["abbreviation"],
            "name": row["name"],
            "status": row["status"],
            "status_label": row["status_label"],
            "unread_comments": row["unread_comments"],
        }
        for row in snap["tasks"]
    ]


def save_download(dest: Path, data: bytes, *, force: bool = False) -> Path:
    dest = dest.expanduser()
    if dest.exists() and not force:
        raise ValueError(f"目标文件已存在：{dest}（加 --force 覆盖）")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.{os.getpid()}.tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, dest)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return dest


def read_task_sheet_markdown(
    client: OnTrackClient,
    unit_ref: str,
    task_ref: str,
    *,
    cache_pdf: bool = True,
) -> dict[str, Any]:
    """下载（或读本地缓存的）任务书 PDF，并用 textextract（pypdf / pdftotext）提取为 Markdown。"""
    from . import ontrack as _facade

    snap = project_snapshot(client, unit_ref)
    row, td = select_task(snap, task_ref)
    if td.get("has_task_sheet") is False:
        raise OnTrackError(f"任务 {row['abbreviation']} 没有任务书 PDF")
    unit_code = snap["unit"]["code"]
    filename = f"{_safe_filename(unit_code)}-{_safe_filename(row['abbreviation'])}.pdf"
    dl = client.download_task_sheet(snap["unit"]["id"], td["id"])
    pdf_bytes = dl["bytes"]

    saved_path: Path | None = None
    if cache_pdf:
        target_dir = _facade.SHEETS_DIR / _safe_filename(unit_code)
        ensure_private_dir(target_dir)
        saved_path = _facade.save_download(target_dir / filename, pdf_bytes, force=True)
        pages = _facade.textextract.pdf_pages(saved_path)
    else:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tf.write(pdf_bytes)
            tmp_path = Path(tf.name)
        try:
            pages = _facade.textextract.pdf_pages(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

    parts = [f"# {unit_code} {row['abbreviation']}: {row['name']}\n"]
    if any(p.strip() for p in pages):
        for idx, text in enumerate(pages, 1):
            body = text.strip()
            if body:
                parts.append(f"## Page {idx}\n\n{body}")
    else:
        parts.append("（未能从该 PDF 提取文字，可能是扫描件图片；可用 `monash ontrack get` 下载原 PDF 查看。）")

    return {
        "project_id": snap["project"]["id"],
        "unit_id": snap["unit"]["id"],
        "unit_code": unit_code,
        "task_definition_id": td["id"],
        "task": row["abbreviation"],
        "name": row["name"],
        "filename": filename,
        "pages": len(pages),
        "cached_path": str(saved_path) if saved_path else None,
        "markdown": "\n\n".join(parts) + "\n",
    }


def load_cache() -> dict[str, Any] | None:
    from . import ontrack as _facade

    cache_file = _facade.CACHE_FILE
    if not cache_file.is_file():
        return None
    try:
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def sync(client: OnTrackClient | None = None, *, download_sheets: bool = False) -> dict[str, Any]:
    """同步当前活跃 OnTrack 课程和任务快照到本地缓存（DATA_DIR/ontrack/snapshot.json）。"""
    from . import ontrack as _facade

    cl = client or _facade.OnTrackClient()
    active_projects = cl.projects(include_inactive=False)
    snapshots = []
    sheets_downloaded = 0
    errors: list[str] = []

    for p in active_projects:
        try:
            snap = project_snapshot(cl, p["id"])
            snapshots.append({
                "project_id": snap["project"]["id"],
                "unit_id": snap["unit"]["id"],
                "unit_code": snap["unit"]["code"],
                "unit_name": snap["unit"]["name"],
                "target_grade": snap["project"].get("target_grade"),
                "target_grade_label": grade_label(
                    snap["project"].get("target_grade"), snap["unit"].get("grade_definitions", [])
                ),
                "tasks": snap["tasks"],
            })
            if download_sheets:
                for td in snap["unit"].get("task_definitions", []):
                    if td.get("has_task_sheet") is False:
                        continue
                    try:
                        dl = cl.download_task_sheet(snap["unit"]["id"], td["id"])
                        target_dir = _facade.SHEETS_DIR / _safe_filename(snap["unit"]["code"])
                        ensure_private_dir(target_dir)
                        fname = f"{_safe_filename(snap['unit']['code'])}-{_safe_filename(td['abbreviation'])}.pdf"
                        _facade.save_download(target_dir / fname, dl["bytes"], force=True)
                        sheets_downloaded += 1
                    except OnTrackError:
                        pass
        except OnTrackError as e:
            errors.append(f"{p['unit']['code']}: {e}")

    payload = {
        "synced_at": _iso_utc(_now_utc()),
        "base_url": cl.base_url,
        "username": cl.session["username"],
        "projects": snapshots,
        "errors": errors,
    }
    ensure_private_dir(_facade.CACHE_DIR)
    local_state.atomic_write(_facade.CACHE_FILE, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return {
        "synced_at": payload["synced_at"],
        "units": len(snapshots),
        "tasks": sum(len(s["tasks"]) for s in snapshots),
        "sheets_downloaded": sheets_downloaded,
        "errors": errors,
    }


def todo_summary(days: int = 7, *, today: date | None = None) -> dict[str, Any] | None:
    """读取本地 OnTrack 快照，整理接下来 N 天到期、已逾期/需跟进和有未读导师回复的任务。

    只在 ontrack_enabled=True 且本地有缓存时返回；不发网络请求，不影响离线速度。
    """
    from . import ontrack as _facade

    if not _facade.load_settings().get("ontrack_enabled"):
        return None
    cache = _facade.load_cache()
    if not cache:
        return {"synced_at": None, "due": [], "attention": [], "unread_chats": [], "missing_cache": True}

    ref_today = today or _facade._local_today()
    horizon = ref_today + timedelta(days=days)
    due: list[dict[str, Any]] = []
    attention: list[dict[str, Any]] = []
    unread_chats: list[dict[str, Any]] = []

    for proj in cache.get("projects", []):
        code = proj.get("unit_code") or "?"
        pid = proj.get("project_id")
        for t in proj.get("tasks", []):
            status = t.get("status") or ""
            final = is_final_status(status)
            deadline_str = t.get("deadline") or t.get("due_date")
            dl_date = _parse_civil_date(deadline_str) if deadline_str else None
            base_item = {
                "course": code,
                "project_id": pid,
                "task": t.get("abbreviation"),
                "name": t.get("name"),
                "status": status,
                "status_label": t.get("status_label") or status_label(status),
                "deadline": deadline_str,
                "source": "ontrack",
            }
            if not final and dl_date is not None:
                if ref_today <= dl_date <= horizon:
                    due.append(base_item)
                elif dl_date < ref_today:
                    attention.append({**base_item, "reason": "overdue"})
            if status in ACTION_REQUIRED_STATUSES:
                if not any(a["project_id"] == pid and a["task"] == base_item["task"] for a in attention):
                    attention.append({**base_item, "reason": status})
            unread = int(t.get("unread_comments") or 0)
            if unread > 0:
                unread_chats.append({**base_item, "unread_comments": unread})

    due.sort(key=lambda x: (x["deadline"] or "9999-99-99", x["course"], x["task"] or ""))
    attention.sort(key=lambda x: (x["deadline"] or "9999-99-99", x["course"], x["task"] or ""))
    unread_chats.sort(key=lambda x: (-x["unread_comments"], x["course"], x["task"] or ""))
    return {
        "synced_at": cache.get("synced_at"),
        "due": due,
        "attention": attention,
        "unread_chats": unread_chats,
        "missing_cache": False,
    }


def enable_after_login(base_url: str, *, allow_write: bool = False) -> None:
    updates: dict[str, Any] = {
        "ontrack_enabled": True,
        "ontrack_url": normalize_base_url(base_url),
    }
    if allow_write:
        updates["ontrack_write_enabled"] = True
    save_settings(updates)
