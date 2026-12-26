"""我的 Monash：课表、作业、考试和成绩放在一个面板里，样子和 MonashHub 网站、App 上的同名页面一样。

两个入口共用一份数据和同一个 ui/panel.html：
  * AI 里：get_my_monash 出总览；课表、成绩单、作业、截止、Moodle 分数这几个工具各出自己那一块。
  * 浏览器里：monash my 把数据写进页面再打开，给显示不了面板的 AI 软件用。

课表和成绩单读 campus 存在本机的那份，作业和分数当场问 Moodle。哪一块拿不到就写明是哪一块、接着做什么，别的照常显示。
"""
from __future__ import annotations

import json
import re
import urllib.error
from datetime import datetime, timedelta, timezone
from importlib.resources import files

from . import campus, features as F
from .moodlelib import MoodleAuthError, MoodleError
from .paths import page_timezone, write_secret
from .syncer import course_code

EXAM_RE = re.compile(r"\b(exam|test|quiz)\b", re.I)
SESSION_DAYS = 200      # 一个学期多一点，面板里可以翻后面几周
MAX_SESSIONS = 250
MAX_UNITS = 100


def zone_name() -> str:
    """给网页用的时区名。只设了 tz_offset 的话用 Etc/GMT，它的正负号和平时写的相反。"""
    zone = page_timezone()
    if key := getattr(zone, "key", None):
        return key
    offset = datetime.now(zone).utcoffset() or timedelta()
    return f"Etc/GMT{-round(offset.total_seconds() / 3600):+d}"


# ---------------------------------------------------------------- 作业和考试

def _same(text: str | None) -> str:
    return re.sub(r"[\W_]+", "", (text or "").casefold())


def _task(code, name, at, state, exam, url) -> dict:
    return {"code": code or "", "name": name or "", "at": at, "state": state, "exam": bool(exam), "url": url}


def from_due(rows: list[dict]) -> list[dict]:
    """日历事件不带交没交，state 留空。只是开放时间的不算要做的事。"""
    return [_task(d["course"], d.get("activity") or d["name"], d["due"], None,
                  EXAM_RE.search(d.get("activity") or d["name"]) or "/mod/quiz/" in (d.get("url") or ""), d.get("url"))
            for d in rows if d["due"] and d["kind"] != "opens"]


def from_assignments(rows: list[dict]) -> list[dict]:
    """纸笔测验也挂成作业，没有提交记录但有分，那就是做过了。"""
    return [_task(a["course"], a["name"], a["due"], "sent" if a["submitted"] else "graded" if a["grade"] else "open",
                  EXAM_RE.search(a["name"]), a["url"]) for a in rows if a["due"]]


def _module_id(url: str | None) -> str | None:
    m = re.search(r"/mod/\w+/view\.php\?(?:.*&)?id=(\d+)", url or "")
    return m.group(1) if m else None


def merge(due: list[dict], assigned: list[dict]) -> list[dict]:
    """同一份作业在日历和作业列表里各有一条，留作业列表那条，它知道交没交。"""
    ids = {i for t in assigned if (i := _module_id(t["url"]))}
    names = {(t["code"], _same(t["name"])) for t in assigned}
    rest = [t for t in due if _module_id(t["url"]) not in ids and (t["code"], _same(t["name"])) not in names]
    return sorted(assigned + rest, key=lambda t: datetime.fromisoformat(t["at"]))


# ---------------------------------------------------------------- 总览

NETWORK_ERRORS = (MoodleError, urllib.error.URLError, TimeoutError, ConnectionError)


PARTS = {"calendar": "日历里的测验和截止日期", "work": "作业", "marks": "分数"}
MOODLE_NOTES = {"signed_out": "还没登录 Moodle，请在终端运行 monash login", "expired": "Moodle 登录过期了，请在终端运行 monash login",
                "offline": "连不上 Moodle，检查网络后再试一次"}


def _moodle(client, courses: list[dict], state: str) -> dict:
    """state：ok、signed_out、expired、offline。哪门课的哪一项没读到记在 lost 里，老师没开放成绩的课不算。"""
    due: list[dict] = []
    assigned: list[dict] = []
    marks: list[dict] = []
    lost: list[dict] = []
    try:
        due = from_due(F.due(client, 60, include_overdue_days=0))
    except MoodleAuthError:
        pass        # 下面读作业时会发现
    except NETWORK_ERRORS:
        lost.append({"code": "", "parts": ["calendar"]})
    for c in courses if state == "ok" else []:
        code, parts = course_code(c), []
        try:
            try:
                assigned += from_assignments(F.assignments(client, c))
            except NETWORK_ERRORS as e:
                if not getattr(e, "hidden", False):
                    parts.append("work")
            try:
                items = [{"name": g["item"], "grade": g["grade"]} for g in F.grades(client, c["id"], graded_only=True)]
                if items:
                    marks.append({"code": code, "items": items})
            except NETWORK_ERRORS as e:
                if not getattr(e, "hidden", False):
                    parts.append("marks")
        except MoodleAuthError:
            state = "expired"
            break
        if parts:
            lost.append({"code": code, "parts": parts})
    return {"tasks": merge(due, assigned), "moodle_marks": marks, "moodle_state": state, "moodle_lost": lost}


def overview(client, courses: list[dict], state: str = "ok") -> dict:
    notes: list[str] = []
    out: dict = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    for key, read in (("classes", campus.timetable), ("results", campus.record)):
        try:
            out[key] = read()
        except campus.CampusError as e:
            out[key] = None
            notes.append(str(e))
    out |= _moodle(client, courses, state)
    if note := MOODLE_NOTES.get(out["moodle_state"]):
        notes.append(f"{note}。现在不知道作业交没交，也没有分数")
    if out["moodle_lost"]:
        notes.append("，".join(f"{x['code']} 的{'和'.join(PARTS[p] for p in x['parts'])}".removeprefix(" 的") for x in out["moodle_lost"]) + "没有读到，等一下再试")
    out["notes"] = notes
    return out


# 格式和 campus.TOOLS 里的一样。接了 Allocate+ 或 WES 才注册，只给本机。
def _run(_arguments):
    from . import mcp_server as M
    client = M._client_or_none()
    courses: list[dict] = []
    state = "ok" if client is not None else "signed_out"
    if client is not None:
        try:
            courses = M._tracked_or_current()
        except MoodleAuthError:
            client, state = None, "expired"
        except NETWORK_ERRORS:
            client, state = None, "offline"
    return overview(client, courses, state)


TOOL_NAME = "get_my_monash"
TOOL: tuple = (_run,
        "“我的 Monash”总览：下一节课、最近要交、考试、WAM/GPA/CGPA、课表、作业和分数放在一起，支持面板的软件会直接显示出来。"
        "用户想一次看全时用；只问其中一样就用对应的工具。成绩已经在面板里，用户没问就不用复述。", {})


# ---------------------------------------------------------------- 给面板的数据

def _timetable_view() -> dict:
    data = campus.cached("allocate")
    now = datetime.now(timezone.utc)
    lo, hi = now - timedelta(days=7), now + timedelta(days=SESSION_DAYS)
    sessions = [{k: s[k] for k in ("code", "type", "name", "start", "end", "place", "staff")}
                for s in data["sessions"] if lo < datetime.fromisoformat(s["end"]) and datetime.fromisoformat(s["start"]) < hi]
    return {"sessions": sessions[:MAX_SESSIONS], "waiting": data["waiting"], "allocate_at": data["synced_at"],
            "missed_years": [{"year": y, "kept": str(y) in data["years"]} for y in data.get("missing", [])],
            "one_year_only": "years" not in data}       # 1.24 存的文件只读过一个网站


def _results_view(data: dict) -> dict:
    return {"units": data["units"][-MAX_UNITS:], "averages": data["averages"], "cgpa": data["cgpa"], "wes_at": data["synced_at"]}


def view(name: str, arguments: dict, data) -> dict | None:
    """每个工具对应面板上的哪几块。没有的块不放进来，面板就不画。"""
    base = {"kind": "school", "zone": zone_name()}
    course = str(arguments.get("course") or "").strip().upper()
    if name == TOOL_NAME:
        return {**base, "overview": True, "moodle_at": data["generated_at"] if data["moodle_state"] == "ok" else None,
                "moodle_state": data["moodle_state"], "moodle_lost": data["moodle_lost"],
                **(_timetable_view() if data["classes"] else {}), **(_results_view(data["results"]) if data["results"] else {}),
                "tasks": data["tasks"], "tasks_read": data["moodle_state"] == "ok", "marks": data["moodle_marks"]}
    if name == "get_class_timetable":
        part = _timetable_view()
        if course:
            part = {**part, "sessions": [s for s in part["sessions"] if s["code"] == course],
                    "waiting": [w for w in part["waiting"] if w["code"] == course]}
        return {**base, **part}
    if name == "get_academic_record":
        return {**base, **_results_view(data)}
    if not isinstance(data, list):
        return None
    if name == "list_moodle_due":
        return {**base, "tasks": from_due(data), "tasks_read": False}
    if name == "list_moodle_assignments":
        return {**base, "tasks": merge([], from_assignments(data)), "tasks_read": True, "all_tasks": bool(arguments.get("missing_only"))}
    if name == "get_moodle_grades":
        if course:
            items = [{"name": g["item"], "grade": g["grade"]} for g in data if g["grade"] not in ("", "-")]
            return {**base, "marks": [{"code": course, "items": items}] if items else []}
        return {**base, "marks": [{"code": "", "items": [{"name": g["course"], "grade": g["grade"]} for g in data]}]}
    return None


VIEW_TOOLS = {TOOL_NAME, "get_class_timetable", "get_academic_record", "list_moodle_due", "list_moodle_assignments", "get_moodle_grades"}


# ---------------------------------------------------------------- 浏览器里看

def write_page(data: dict) -> str:
    """面板页面加上数据，写成一个本机文件。里面有成绩，权限和放的位置跟成绩单一样，monash wes forget 会一起删。"""
    # 课名、作业名是外面来的文字，把 < 换掉就没法提前结束 script
    blob = json.dumps(view(TOOL_NAME, {}, data), ensure_ascii=False).replace("<", "\\u003c")
    html = files("monash_study_kit").joinpath("ui/panel.html").read_text(encoding="utf-8")
    tag = f'<script type="application/json" id="view-data">{blob}</script>\n'
    write_secret(campus.page_file(), html.replace('<div id="root">', tag + '<div id="root">', 1))
    return campus.page_file().as_uri()


def command(args):
    from .output import emit_json
    data = _run({})
    if args.json:
        return emit_json(data)
    url = write_page(data)
    for note in data["notes"]:
        print(note)
    print(f"页面在这里：{url}")
    if not args.no_open:
        import webbrowser
        webbrowser.open(url)
    return None
