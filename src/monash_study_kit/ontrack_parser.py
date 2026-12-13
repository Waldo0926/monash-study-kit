"""OnTrack / Doubtfire domain constants, errors, and payload parsers."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .paths import page_timezone

STATUS_META: dict[str, dict[str, Any]] = {
    "ready_for_feedback": {"label": "Ready for Feedback", "final": False, "submitted": True},
    "not_started": {"label": "Not Started", "final": False, "submitted": False},
    "working_on_it": {"label": "Working On It", "final": False, "submitted": False},
    "need_help": {"label": "Need Help", "final": False, "submitted": False},
    "redo": {"label": "Redo", "final": False, "submitted": False},
    "feedback_exceeded": {"label": "Feedback Exceeded", "final": True, "submitted": True},
    "fix_and_resubmit": {"label": "Resubmit", "final": False, "submitted": False},
    "discuss": {"label": "Discuss", "final": False, "submitted": True},
    "demonstrate": {"label": "Demonstrate", "final": False, "submitted": True},
    "complete": {"label": "Complete", "final": True, "submitted": True},
    "fail": {"label": "Fail", "final": True, "submitted": True},
    "time_exceeded": {"label": "Time Exceeded", "final": True, "submitted": True},
    "assess_in_portfolio": {"label": "Assess in Portfolio", "final": True, "submitted": True},
    "attention_required": {"label": "Attention Required", "final": False, "submitted": True},
    "rediscuss": {"label": "Rediscuss", "final": False, "submitted": True},
}

ACTION_REQUIRED_STATUSES = frozenset({
    "redo",
    "fix_and_resubmit",
    "discuss",
    "demonstrate",
    "attention_required",
    "rediscuss",
})

WRITABLE_TASK_STATES = ("not_started", "working_on_it", "need_help")
SUBMISSION_TYPES = ("ready_for_feedback", "need_help", "assess_in_portfolio")

GRADE_FALLBACK: dict[int, dict[str, Any]] = {
    -1: {"id": "legacy-f", "value": -1, "name": "Fail", "abbreviation": "F"},
    0: {"id": "legacy-p", "value": 0, "name": "Pass", "abbreviation": "P"},
    1: {"id": "legacy-c", "value": 1, "name": "Credit", "abbreviation": "C"},
    2: {"id": "legacy-d", "value": 2, "name": "Distinction", "abbreviation": "D"},
    3: {"id": "legacy-hd", "value": 3, "name": "High Distinction", "abbreviation": "HD"},
}

SECRET_KEYS = frozenset({
    "authentication_token",
    "auth_token",
    "access_token",
    "refresh_token",
    "authenticationToken",
    "authToken",
    "accessToken",
    "refreshToken",
})


class OnTrackError(RuntimeError):
    """OnTrack 网络、接口契约或服务端错误。"""

    def __init__(self, message: str, status_code: int | None = None, hint: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.hint = hint


class OnTrackAuthError(OnTrackError):
    """未登录、会话失效或被 OnTrack 拒绝（401/419）。"""


class OnTrackNotFoundError(LookupError):
    """找不到对应的课程、项目或任务。"""


def _redact(text: str, *secrets_to_hide: str | None) -> str:
    out = text
    for val in secrets_to_hide:
        if val:
            out = out.replace(val, "[redacted]")
    return out


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, list):
        return [_sanitize_value(v) for v in value]
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in SECRET_KEYS:
                continue
            safe = _sanitize_value(v)
            if isinstance(safe, dict) and not safe:
                continue
            out[k] = safe
        return out
    return value


def _parse_civil_date(value: Any) -> date | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise OnTrackError("OnTrack 日期字段必须是字符串")
    text = value.strip()
    if not text:
        return None
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", text)
    if not m:
        raise OnTrackError(f"无法解析 OnTrack 日期：{value}")
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError as e:
        raise OnTrackError(f"无效的 OnTrack 日期：{value}") from e


def _parse_instant(value: Any) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise OnTrackError("OnTrack 时间戳字段必须是字符串")
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as e:
        raise OnTrackError(f"无效的 OnTrack 时间戳：{value}") from e
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _iso_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _local_today(now: datetime | None = None) -> date:
    dt = now or _now_utc()
    return dt.astimezone(page_timezone()).date()


def _is_future(iso_text: str | None, ref: datetime) -> bool:
    if not iso_text:
        return False
    try:
        dt = _parse_instant(iso_text)
    except OnTrackError:
        return False
    return dt is not None and dt > ref


def status_label(key: str) -> str:
    meta = STATUS_META.get(key)
    return meta["label"] if meta else key


def is_final_status(key: str) -> bool:
    meta = STATUS_META.get(key)
    return bool(meta["final"]) if meta else False


def grade_label(value: int | None, definitions: list[dict[str, Any]]) -> str:
    if value is None:
        return "-"
    for d in definitions:
        if d.get("value") == value:
            return f"{d['abbreviation']} ({d['name']})"
    if not definitions and value in GRADE_FALLBACK:
        d = GRADE_FALLBACK[value]
        return f"{d['abbreviation']} ({d['name']})"
    return str(value)


def safe_user_view(raw: Any, fallback_username: str | None = None) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    return {
        "id": raw.get("id") if isinstance(raw.get("id"), int) else None,
        "username": raw.get("username") if isinstance(raw.get("username"), str) else fallback_username,
        "first_name": raw.get("first_name") or raw.get("firstName"),
        "last_name": raw.get("last_name") or raw.get("lastName"),
        "email": raw.get("email") if isinstance(raw.get("email"), str) else None,
        "nickname": raw.get("nickname") if isinstance(raw.get("nickname"), str) else None,
    }


def _req_int(v: Any, name: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
        raise OnTrackError(f"OnTrack 字段 {name} 必须是正整数")
    return v


def _opt_int(v: Any, name: str) -> int | None:
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise OnTrackError(f"OnTrack 字段 {name} 必须是数字")
    return int(v)


def _req_str(v: Any, name: str) -> str:
    if not isinstance(v, str):
        raise OnTrackError(f"OnTrack 字段 {name} 必须是字符串")
    return v


def _opt_str(v: Any, name: str) -> str | None:
    if v is None:
        return None
    if not isinstance(v, str):
        raise OnTrackError(f"OnTrack 字段 {name} 必须是字符串")
    return v


def _opt_bool(v: Any, name: str) -> bool | None:
    if v is None:
        return None
    if not isinstance(v, bool):
        raise OnTrackError(f"OnTrack 字段 {name} 必须是布尔值")
    return v


def parse_grade_definitions(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise OnTrackError("grade_definitions 必须是列表")
    out = []
    for item in value:
        if not isinstance(item, dict):
            raise OnTrackError("grade_definition 必须是对象")
        gid = _req_str(item.get("id"), "grade.id")
        val = _opt_int(item.get("value"), "grade.value")
        if val is None:
            raise OnTrackError("grade.value 缺失")
        name = item.get("name") or item.get("label") or (GRADE_FALLBACK.get(val) or {}).get("name")
        abbr = item.get("abbreviation")
        if not isinstance(name, str) or not isinstance(abbr, str):
            raise OnTrackError("grade.name 或 abbreviation 无效")
        out.append({"id": gid, "value": val, "name": name, "abbreviation": abbr})
    return out


def parse_unit_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise OnTrackError("unit 必须是对象")
    return {
        "id": _req_int(value.get("id"), "unit.id"),
        "code": _req_str(value.get("code"), "unit.code"),
        "name": _req_str(value.get("name"), "unit.name"),
        "my_role": _opt_str(value.get("my_role"), "unit.my_role"),
        "start_date": (d.isoformat() if (d := _parse_civil_date(value.get("start_date"))) else None),
        "end_date": (d.isoformat() if (d := _parse_civil_date(value.get("end_date"))) else None),
        "active": _opt_bool(value.get("active"), "unit.active"),
        "allow_flexible_dates": _opt_bool(value.get("allow_flexible_dates"), "unit.allow_flexible_dates"),
    }


def parse_upload_requirements(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise OnTrackError("upload_requirements 必须是列表")
    out = []
    for i, item in enumerate(value, 1):
        if not isinstance(item, dict):
            raise OnTrackError(f"upload_requirement #{i} 必须是对象")
        key = _req_str(item.get("key"), f"upload_requirement #{i}.key")
        if not re.fullmatch(r"file\d+", key):
            raise OnTrackError(f"upload_requirement #{i}.key 必须形如 file0")
        utype = _req_str(item.get("type"), f"upload_requirement #{i}.type")
        if utype not in {"code", "document", "image", "zip"}:
            raise OnTrackError(f"upload_requirement #{i}.type 不受支持：{utype}")
        out.append({
            "key": key,
            "name": _req_str(item.get("name"), f"upload_requirement #{i}.name"),
            "type": utype,
            "submission_history": bool(_opt_bool(item.get("submission_history"), "submission_history") or False),
        })
    return out


def parse_task_definition(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise OnTrackError("task_definition 必须是对象")
    grade_due: dict[str, str] = {}
    grade_start: dict[str, str] = {}
    raw_gdd = value.get("grade_due_dates")
    if raw_gdd is not None:
        if not isinstance(raw_gdd, list):
            raise OnTrackError("grade_due_dates 必须是列表")
        for entry in raw_gdd:
            if not isinstance(entry, dict):
                raise OnTrackError("grade_due_date 必须是对象")
            tg = _opt_int(entry.get("target_grade"), "grade_due_date.target_grade")
            if tg is None:
                continue
            due = _parse_civil_date(entry.get("target_due_date"))
            start = _parse_civil_date(entry.get("start_date"))
            if due:
                grade_due[str(tg)] = due.isoformat()
            if start:
                grade_start[str(tg)] = start.isoformat()
    return {
        "id": _req_int(value.get("id"), "task_definition.id"),
        "abbreviation": _req_str(value.get("abbreviation"), "task_definition.abbreviation"),
        "name": _req_str(value.get("name"), "task_definition.name"),
        "description": _opt_str(value.get("description"), "task_definition.description"),
        "target_grade": _opt_int(value.get("target_grade"), "task_definition.target_grade"),
        "start_date": (d.isoformat() if (d := _parse_civil_date(value.get("start_date"))) else None),
        "target_date": (d.isoformat() if (d := _parse_civil_date(value.get("target_date"))) else None),
        "due_date": (d.isoformat() if (d := _parse_civil_date(value.get("due_date"))) else None),
        "is_graded": _opt_bool(value.get("is_graded"), "task_definition.is_graded"),
        "max_quality_pts": _opt_int(value.get("max_quality_pts"), "task_definition.max_quality_pts"),
        "has_task_sheet": _opt_bool(value.get("has_task_sheet"), "task_definition.has_task_sheet"),
        "has_task_resources": _opt_bool(value.get("has_task_resources"), "task_definition.has_task_resources"),
        "upload_requirements": parse_upload_requirements(value.get("upload_requirements")),
        "grade_due_dates": grade_due,
        "grade_start_dates": grade_start,
    }


def parse_task(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise OnTrackError("task 必须是对象")
    num_new = value.get("num_new_comments", 0)
    if num_new is None:
        num_new = 0
    if isinstance(num_new, bool) or not isinstance(num_new, int) or num_new < 0:
        raise OnTrackError("task.num_new_comments 必须是非负整数")
    return {
        "id": _req_int(value.get("id"), "task.id"),
        "task_definition_id": _req_int(value.get("task_definition_id"), "task.task_definition_id"),
        "status": _req_str(value.get("status"), "task.status"),
        "due_date": (d.isoformat() if (d := _parse_civil_date(value.get("due_date"))) else None),
        "target_due_date": (d.isoformat() if (d := _parse_civil_date(value.get("target_due_date"))) else None),
        "target_start_date": (d.isoformat() if (d := _parse_civil_date(value.get("target_start_date"))) else None),
        "submission_date": (d.isoformat() if (d := _parse_civil_date(value.get("submission_date"))) else None),
        "completion_date": (d.isoformat() if (d := _parse_civil_date(value.get("completion_date"))) else None),
        "moved_to_discuss_at": _iso_utc(_parse_instant(value.get("moved_to_discuss_at"))),
        "discuss_timeout_expiry_at": _iso_utc(_parse_instant(value.get("discuss_timeout_expiry_at"))),
        "extensions": _opt_int(value.get("extensions"), "task.extensions"),
        "times_assessed": _opt_int(value.get("times_assessed"), "task.times_assessed"),
        "grade": _opt_int(value.get("grade"), "task.grade"),
        "quality_pts": _opt_int(value.get("quality_pts"), "task.quality_pts"),
        "include_in_portfolio": _opt_bool(value.get("include_in_portfolio"), "task.include_in_portfolio"),
        "num_new_comments": num_new,
    }


def parse_projects(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise OnTrackError("projects 必须是列表")
    out = []
    for item in value:
        if not isinstance(item, dict):
            raise OnTrackError("project summary 必须是对象")
        out.append({
            "id": _req_int(item.get("id"), "project.id"),
            "unit": parse_unit_summary(item.get("unit")),
            "target_grade": _opt_int(item.get("target_grade"), "project.target_grade"),
            "portfolio_available": _opt_bool(item.get("portfolio_available"), "project.portfolio_available"),
            "user_id": _opt_int(item.get("user_id"), "project.user_id"),
            "unit_id": _opt_int(item.get("unit_id"), "project.unit_id"),
        })
    return out


def parse_project(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise OnTrackError("project 必须是对象")
    unit = parse_unit_summary(value.get("unit"))
    raw_tasks = value.get("tasks")
    if not isinstance(raw_tasks, list):
        raise OnTrackError("project.tasks 必须是列表")
    return {
        "id": _req_int(value.get("id"), "project.id"),
        "unit": unit,
        "target_grade": _opt_int(value.get("target_grade"), "project.target_grade"),
        "submitted_grade": _opt_int(value.get("submitted_grade"), "project.submitted_grade"),
        "compile_portfolio": _opt_bool(value.get("compile_portfolio"), "project.compile_portfolio"),
        "portfolio_available": _opt_bool(value.get("portfolio_available"), "project.portfolio_available"),
        "uses_draft_learning_summary": _opt_bool(
            value.get("uses_draft_learning_summary"), "project.uses_draft_learning_summary"
        ),
        "flexible_dates": bool(unit.get("allow_flexible_dates") or False),
        "special_consideration_days": _opt_int(value.get("spec_con_days"), "project.spec_con_days") or 0,
        "tasks": [parse_task(t) for t in raw_tasks],
    }


def parse_unit(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise OnTrackError("unit 必须是对象")
    summary = parse_unit_summary(value)
    raw_defs = value.get("task_definitions")
    if not isinstance(raw_defs, list):
        raise OnTrackError("unit.task_definitions 必须是列表")
    return {
        **summary,
        "description": _opt_str(value.get("description"), "unit.description"),
        "grade_definitions": parse_grade_definitions(value.get("grade_definitions")),
        "task_definitions": [parse_task_definition(td) for td in raw_defs],
    }


def parse_task_comment(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise OnTrackError("task comment 必须是对象")
    created_at = _parse_instant(value.get("created_at"))
    if created_at is None:
        raise OnTrackError("task comment 缺少 created_at")
    read_at = _parse_instant(value.get("recipient_read_time"))

    def _party(obj: Any, label: str) -> dict[str, Any]:
        if not isinstance(obj, dict):
            raise OnTrackError(f"{label} 必须是对象")
        return {
            "id": _req_int(obj.get("id"), f"{label}.id"),
            "first_name": _req_str(obj.get("first_name"), f"{label}.first_name"),
            "last_name": _req_str(obj.get("last_name"), f"{label}.last_name"),
            "email": _req_str(obj.get("email"), f"{label}.email"),
        }

    reply_to = value.get("reply_to_id")
    out = {
        "id": _req_int(value.get("id"), "comment.id"),
        "comment": _req_str(value.get("comment"), "comment.comment"),
        "has_attachment": bool(value.get("has_attachment")),
        "type": _req_str(value.get("type"), "comment.type"),
        "is_new": bool(value.get("is_new")),
        "reply_to_id": None if reply_to is None else _req_int(reply_to, "comment.reply_to_id"),
        "author": _party(value.get("author"), "comment.author"),
        "recipient": _party(value.get("recipient"), "comment.recipient"),
        "created_at": _iso_utc(created_at),
        "recipient_read_time": _iso_utc(read_at),
    }
    if "status" in value and value["status"] is not None:
        out["status"] = _req_str(value["status"], "comment.status")
    return out


def parse_roles(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise OnTrackError("roles 必须是列表")
    out = []
    for item in value:
        if not isinstance(item, dict):
            raise OnTrackError("role 必须是对象")
        out.append({
            "id": _req_int(item.get("id"), "role.id"),
            "role": _req_str(item.get("role"), "role.role"),
            "unit": parse_unit_summary(item.get("unit")),
            "user": safe_user_view(item.get("user")),
        })
    return out


def _effective_due(project: dict[str, Any], task: dict[str, Any], definition: dict[str, Any] | None) -> date | None:
    if project.get("flexible_dates"):
        if task.get("target_due_date"):
            return _parse_civil_date(task["target_due_date"])
        tg = project.get("target_grade")
        if definition and tg is not None and str(tg) in definition.get("grade_due_dates", {}):
            return _parse_civil_date(definition["grade_due_dates"][str(tg)])
    return _parse_civil_date(task.get("due_date")) or (
        _parse_civil_date(definition.get("target_date")) if definition else None
    )


def _effective_start(project: dict[str, Any], task: dict[str, Any], definition: dict[str, Any] | None) -> date | None:
    if project.get("flexible_dates"):
        if task.get("target_start_date"):
            return _parse_civil_date(task["target_start_date"])
        tg = project.get("target_grade")
        if definition and tg is not None and str(tg) in definition.get("grade_start_dates", {}):
            return _parse_civil_date(definition["grade_start_dates"][str(tg)])
    base = _parse_civil_date(definition.get("start_date")) if definition else None
    ext = task.get("extensions")
    if base and ext is not None and ext < 0:
        return base + timedelta(days=ext * 7)
    return base


def build_project_snapshot(
    project: dict[str, Any],
    unit: dict[str, Any],
    *,
    today: date | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or _now_utc()
    ref_today = today or _local_today(ref_now)
    proj = dict(project)
    if unit.get("allow_flexible_dates") is not None:
        proj["flexible_dates"] = bool(unit["allow_flexible_dates"])
    spec_days = int(proj.get("special_consideration_days") or 0)
    defs = {td["id"]: td for td in unit.get("task_definitions", [])}
    grade_defs = unit.get("grade_definitions", [])

    scheduled: list[tuple[date | None, dict[str, Any]]] = []
    for t in proj.get("tasks", []):
        td = defs.get(t["task_definition_id"])
        due = _effective_due(proj, t, td)
        start = _effective_start(proj, t, td)
        deadline = (due + timedelta(days=spec_days)) if due else None
        discuss_exp = _parse_instant(t.get("discuss_timeout_expiry_at"))
        abbr = td["abbreviation"] if td else f"TD-{t['task_definition_id']}"
        row = {
            "id": t["id"],
            "task_definition_id": t["task_definition_id"],
            "abbreviation": abbr,
            "name": td["name"] if td else "Unknown task",
            "status": t["status"],
            "status_label": status_label(t["status"]),
            "target_grade": td["target_grade"] if td else None,
            "target_grade_label": grade_label(td["target_grade"] if td else None, grade_defs),
            "start_date": start.isoformat() if start else None,
            "target_date": td["target_date"] if td else None,
            "target_start_date": t["target_start_date"],
            "target_due_date": t["target_due_date"],
            "due_date": due.isoformat() if due else None,
            "deadline": deadline.isoformat() if deadline else None,
            "submission_date": t["submission_date"],
            "completion_date": t["completion_date"],
            "moved_to_discuss_at": t["moved_to_discuss_at"],
            "discuss_timeout_expiry_at": t["discuss_timeout_expiry_at"],
            "extensions": t["extensions"],
            "grade": t["grade"],
            "grade_label": grade_label(t["grade"], grade_defs),
            "quality_pts": t["quality_pts"],
            "include_in_portfolio": t["include_in_portfolio"],
            "unread_comments": int(t.get("num_new_comments") or 0),
            "is_overdue": bool(deadline and deadline < ref_today and not is_final_status(t["status"])),
            "is_discuss_overdue": bool(discuss_exp and discuss_exp < ref_now),
        }
        scheduled.append((due, row))

    scheduled.sort(key=lambda item: (item[0] is None, item[0] or date.max, item[1]["abbreviation"], item[1]["id"]))
    return {
        "project": proj,
        "unit": unit,
        "tasks": [row for _, row in scheduled],
    }
