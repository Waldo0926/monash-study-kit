"""Allocate+（选课和课表）和 WES（成绩单）：只读，在专用登录窗口里读，结果存在本机。

为什么不存 cookie：
  * 两个网站都没有给学生用的接口，WES 的登录空闲一会儿就失效，存下来也用不久。
  * 所以每次更新都借专用窗口（和 monash login 同一个）读一次，读完关掉。平时查的是本机存的那份。

边界：
  * 登录页上不运行任何代码，到了登录后的页面才读，也只发 GET。
  * Allocate+ 返回的资料里有学校还没开放的分班，会变，留在页面里不带出来，只取已经分配给你的课。
  * WES 只开成绩单这一页。选课表单（/wes/enrolment_form/）能退课，这里不去碰。
  * 成绩是敏感资料：远程 MCP 不给这两个工具，命名 profile 和只导课程资料模式也用不了。
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .cdp import WebSocketClosed
from .paths import BROWSER_PROFILE, DATA_DIR, load_settings, page_timezone, save_settings, write_secret

ALLOCATE_HOST = "my-timetable.monash.edu"
WES_HOST = "my.monash.edu"
CACHE = DATA_DIR / "campus"
NAMES = {"allocate": "Allocate+", "wes": "WES"}

ALLOCATE_JS = r"""(async () => {
  const root = /^\/(odd|even)-student\//.exec(location.pathname)
  if (location.origin !== 'https://my-timetable.monash.edu' || !root) return null
  // 学号从网页自己发过的请求里看，不用另外填
  const hit = performance.getEntriesByType('resource').map(r => /\/rest\/student\/([^/?]+)\//.exec(r.name)).find(Boolean)
  if (!hit) return null
  const get = async path => {
    const res = await fetch(`/${root[1]}-student/rest/student/${hit[1]}/${path}`, { credentials: 'same-origin' })
    if (!res.ok) throw new Error('HTTP ' + res.status)
    return (await res.json()).data
  }
  const [enrolled, subjects] = await Promise.all([get('enrolments'), get('scheduler/dashboard')])
  const units = enrolled.data.map(x => ({ code: x.unitCode, semester: x.semester, year: x.year, campus: x.campus }))
  const classes = [], waiting = []
  for (const s of subjects) {
    for (const u of units) if (u.code === s.unitCode && u.semester === s.semester) u.name = s.description
    for (const g of s.actGroups) {
      const mine = g.activities.filter(a => a.allocated)
      if (!mine.length) waiting.push({ code: s.unitCode, type: g.activityGroupCode, open: g.status !== 'OFF' })
      for (const p of mine.flatMap(a => a.parts)) classes.push({
        code: p.unitCode, type: p.activityType, name: s.description, group: p.activityCode, dates: p.dates, start: p.startTime, minutes: p.duration, zone: p.timezone,
        places: (p.locations || []).map(x => ({ name: x.description, dates: x.dates })),
        staff: (p.staffs || []).map(x => ({ name: x.displayName, dates: x.dates }))
      })
    }
  }
  return { units, classes, waiting }
})()"""

WES_JS = r"""(async () => {
  if (location.origin !== 'https://my.monash.edu' || !location.pathname.startsWith('/wes/') || document.querySelector('input[type=password]')) return null
  const res = await fetch('/wes/exam/results/', { credentials: 'same-origin' })
  if (!res.ok || new URL(res.url).origin !== location.origin) throw new Error('HTTP ' + res.status)
  const doc = new DOMParser().parseFromString(new TextDecoder('windows-1252').decode(await res.arrayBuffer()), 'text/html')
  const text = el => el.textContent.replace(/\s+/g, ' ').trim()
  return { tables: [...doc.querySelectorAll('table')].map(t => [...t.rows].map(r => ({ head: r.cells[0]?.tagName === 'TH', cells: [...r.cells].map(text) }))) }
})()"""


class CampusError(RuntimeError):
    pass


# ---------------------------------------------------------------- 打开哪个网站

def allocate_home(today: datetime | None = None) -> str:
    """单数年和双数年是两个网站，根目录打不开。十二月起已经在排下一年的课。"""
    now = today or datetime.now(page_timezone())
    year = now.year + (1 if now.month == 12 else 0)
    return f"https://{ALLOCATE_HOST}/{'odd' if year % 2 else 'even'}-student/"


def home(system: str) -> str:
    return allocate_home() if system == "allocate" else f"https://{WES_HOST}/wes/exam/results/"


def ready(system: str, url: str, title: str) -> bool:
    """登录完了没有。WES 的登录页和成绩单可以是同一个网址，要看标题。"""
    try:
        p = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if p.scheme != "https":
        return False
    if system == "allocate":
        return p.hostname == ALLOCATE_HOST and bool(re.match(r"/(odd|even)-student/", p.path))
    return p.hostname == WES_HOST and p.path.startswith("/wes/") and title.strip() == "Web Enrolment System"


# ---------------------------------------------------------------- 整理读回来的东西

def _s(value, most: int = 200) -> str:
    return value.strip()[:most] if isinstance(value, str) else ""


def _list(value) -> list:
    return value if isinstance(value, list) else []


def _dicts(value) -> list[dict]:
    return [x for x in _list(value) if isinstance(x, dict)]


def _zone(name: str):
    try:
        return ZoneInfo(name) if name else page_timezone()
    except (ZoneInfoNotFoundError, ValueError):
        return page_timezone()


def _on(items, day: str) -> list[str]:
    """换教室、换老师是按日期写的，一节一节对。"""
    names = [_s(x.get("name")) for x in _dicts(items) if not x.get("dates") or day in _list(x.get("dates"))]
    return list(dict.fromkeys(n for n in names if n))


def parse_allocate(raw: dict) -> dict:
    sessions = []
    for c in _dicts(raw.get("classes")):
        for day in _list(c.get("dates")):
            try:
                start = datetime.strptime(f"{day} {_s(c.get('start'))}", "%d/%m/%Y %H:%M").replace(tzinfo=_zone(_s(c.get("zone"))))
            except ValueError:
                continue
            minutes = c.get("minutes")
            end = start + timedelta(minutes=minutes if isinstance(minutes, (int, float)) and minutes > 0 else 60)
            sessions.append({"code": _s(c.get("code")), "type": _s(c.get("type")), "name": _s(c.get("name")), "group": _s(c.get("group")),
                             "start": start.isoformat(timespec="minutes"), "end": end.isoformat(timespec="minutes"),
                             "place": _on(c.get("places"), day), "staff": _on(c.get("staff"), day)})
    sessions.sort(key=lambda x: datetime.fromisoformat(str(x["start"])))
    return {"units": [{k: _s(u.get(k)) for k in ("code", "name", "semester", "year", "campus")} for u in _dicts(raw.get("units"))],
            "waiting": [{"code": _s(w.get("code")), "type": _s(w.get("type")), "open": w.get("open") is True} for w in _dicts(raw.get("waiting"))],
            "sessions": sessions}


def _number(text: str) -> int | float | None:
    return (float(text) if "." in text else int(text)) if re.fullmatch(r"\d+(\.\d+)?", text) else None


def parse_wes(raw: dict) -> dict:
    """成绩单每行：年份、代码、课名、学期、学分、分数、等级。还没出分和免修的，后两格合成一格。"""
    units, averages, found = [], [], False
    for rows in _list(raw.get("tables")):
        kind = ""
        for row in _dicts(rows):
            cells = [_s(c) for c in _list(row.get("cells"))]
            if row.get("head"):
                second = cells[1] if len(cells) > 1 else ""
                kind = {"Unit code": "unit", "GPA": "average"}.get(second, "")
                found = found or kind == "unit"
            elif kind == "unit" and len(cells) >= 6 and re.fullmatch(r"[A-Z]{3}\d{4}", cells[1]):
                word = cells[5].upper() if len(cells) == 6 else ""
                grade = cells[6].upper() if len(cells) > 6 else ""
                state = "exempted" if word == "EXEMPTED" else "in_progress" if word or not (cells[5] or grade) else "final"
                units.append({"year": cells[0], "code": cells[1], "title": cells[2], "period": cells[3], "credit_points": _number(cells[4]),
                              "mark": None if word else _number(cells[5]), "grade": grade or None, "state": state})
            elif kind == "average" and len(cells) == 3 and any(ch.isdigit() for ch in cells[1] + cells[2]):
                averages.append({"course": cells[0], "gpa": _number(cells[1]), "wam": _number(cells[2])})
    if not found:
        raise CampusError("成绩单页面和预期的不一样，可能改版了或者正在维护")
    return {"units": units, "averages": averages}


# ---------------------------------------------------------------- 用专用窗口读

def _evaluate(browser, target: str, script: str):
    session = browser.cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
    try:
        got = browser.cdp.call("Runtime.evaluate", {"expression": script, "awaitPromise": True, "returnByValue": True},
                               timeout=40, session_id=session)
    finally:
        try:
            browser.cdp.call("Target.detachFromTarget", {"sessionId": session})
        except (RuntimeError, TimeoutError, OSError):
            pass
    if "exceptionDetails" in got:
        raise CampusError("页面没有读成")
    return (got.get("result") or {}).get("value")


def _read(system: str, interactive: bool, timeout: float, log) -> dict:
    from .browser_login import Browser, LoginFailed
    script = ALLOCATE_JS if system == "allocate" else WES_JS
    browser = Browser(home(system), headless=not interactive)
    if interactive:
        log(f"已打开登录窗口：在里面登录 {NAMES[system]}，读完窗口会自己关闭。")
    started, failed = time.monotonic(), 0
    try:
        while time.monotonic() - started < timeout:
            time.sleep(1.5)
            try:
                infos = browser.cdp.call("Target.getTargets").get("targetInfos", [])
                pages = [t for t in infos if t.get("type") == "page"]
                if interactive and not pages:
                    raise LoginFailed("登录窗口被关掉了，没有读到")
                for t in pages:
                    if ready(system, t.get("url", ""), t.get("title", "")):
                        raw = _evaluate(browser, t["targetId"], script)
                        if isinstance(raw, dict):
                            return raw
            except LoginFailed:
                raise
            except WebSocketClosed:
                raise LoginFailed("登录窗口被关掉了，没有读到") from None
            except (CampusError, RuntimeError, TimeoutError):
                # 页面正在跳转时也会失败，多试几次才算
                failed += 1
                if failed >= 4:
                    raise CampusError(f"{NAMES[system]} 登录了但是没读成，可能正在维护，过一会儿再试") from None
        raise LoginFailed("等了太久还没登录成功" if interactive else "要重新登录")
    finally:
        browser.close()


def sync(system: str, log=print, allow_window: bool = True, timeout: float = 300) -> dict:
    """先在后台试一次，登录还在就不用弹窗；不行再开窗口让人登录。"""
    from .browser_login import LoginFailed
    if load_settings().get("materials_only"):
        raise CampusError("只导课程资料模式不读课表和成绩单")
    raw = None
    if (BROWSER_PROFILE / "Default").exists():
        try:
            raw = _read(system, False, 25, log)
        except LoginFailed as e:
            if not allow_window:
                raise
            log(f"{e}，打开登录窗口")
    if raw is None:
        if not allow_window:
            raise LoginFailed("还没在登录窗口里登录过")
        raw = _read(system, True, timeout, log)
    data = (parse_allocate if system == "allocate" else parse_wes)(raw)
    data["synced_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_secret(_file(system), json.dumps(data, ensure_ascii=False))
    save_settings({f"{system}_enabled": True})
    return data


# ---------------------------------------------------------------- 查本机存的

def _file(system: str) -> Path:
    return CACHE / f"{system}.json"


def cached(system: str) -> dict:
    try:
        return json.loads(_file(system).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise CampusError(f"还没读过 {NAMES[system]}，请在终端运行 monash {system} sync") from None


def page_file() -> Path:
    """monash my 写出来的页面，里面有课表和成绩。"""
    return CACHE / "my-monash.html"


def forget(system: str) -> None:
    _file(system).unlink(missing_ok=True)
    page_file().unlink(missing_ok=True)
    save_settings({f"{system}_enabled": False})


def timetable(days: int = 7, course: str | None = None, now: datetime | None = None) -> dict:
    data = cached("allocate")
    now = now or datetime.now(timezone.utc)
    until = now + timedelta(days=max(1, min(int(days), 200)))
    want = (course or "").strip().upper()
    sessions = [s for s in data["sessions"] if datetime.fromisoformat(s["end"]) > now and (not want or s["code"] == want)]
    return {"synced_at": data["synced_at"],
            "units": [u for u in data["units"] if not want or u["code"] == want],
            "not_allocated": [w for w in data["waiting"] if not want or w["code"] == want],
            "sessions": [s for s in sessions if datetime.fromisoformat(s["start"]) < until],
            "next": sessions[0] if sessions else None}


# 等级对应的绩点，和 MonashHub 网站的计算器同一张表，出处是学校的 GPA 说明页。
# WES 只给 GPA（澳洲算法），马来西亚校区另外要看 CGPA。
GRADE_POINTS = {"HD": (4.0, 4.0), "D": (3.0, 3.67), "C": (2.0, 2.85), "P": (1.0, 2.15),
                "NP": (0.7, 1.7), "N": (0.3, 1.15), "NH": (0.3, 1.15), "WN": (0.0, 0.0)}
GRADE_BANDS = ((80, "HD"), (70, "D"), (60, "C"), (50, "P"), (45, "NP"), (0, "N"))


def cgpa(data: dict) -> dict | None:
    """按学分平均。重修的课只算最后一次；MPU 不算，学校把它和学位的课分开列。

    exact：同样这些课算出来的 GPA 和 WES 上的对得上。对不上就是有课没列出来，或者学校没算某一门，CGPA 只能当大概。
    """
    if str(page_timezone()).startswith("Australia/"):
        return None
    last = {u["code"]: u for u in data["units"] if u["state"] == "final" and not u["code"].startswith("MPU")}
    gpa = total = credits = 0.0
    for u in last.values():
        grade = u["grade"]
        if not grade and u["mark"] is not None:
            grade = next(g for floor, g in GRADE_BANDS if int(u["mark"] + 0.5) >= floor)
        if grade in GRADE_POINTS and u["credit_points"]:
            gpa += GRADE_POINTS[grade][0] * u["credit_points"]
            total += GRADE_POINTS[grade][1] * u["credit_points"]
            credits += u["credit_points"]
    if not credits:
        return None
    return {"value": round(total / credits, 3),
            "exact": any(a["gpa"] is not None and abs(a["gpa"] - gpa / credits) < 0.0015 for a in data["averages"])}


def record() -> dict:
    data = cached("wes")
    return {**data, "cgpa": cgpa(data), "note": "来自 WES 的非正式成绩单，正式成绩以学校发的为准"}


# 只在本机的 MCP 里注册。名字要进 student_tools.NAMES，远程才会整组拒绝。
TOOLS: dict[str, dict[str, tuple[Callable[[dict], object], str, dict[str, tuple[str, bool]]]]] = {
    "allocate": {"get_class_timetable": (
        lambda a: timetable(a.get("days", 7), a.get("course")),
        "查 Allocate+ 的选课和课表：接下来几天每节课的时间、教室、老师，还没分到班的课。读本机存的那份，synced_at 是上次更新时间；"
        "要更新请用户在终端运行 monash allocate sync。",
        {"days": ("integer", False), "course": ("string", False)})},
    "wes": {"get_academic_record": (
        lambda a: record(),
        "查 WES 成绩单：历年每门课的分数和等级、WAM、GPA、马来西亚校区的 CGPA（按等级算出来的，WES 上没有）、还没出分和免修的课。作业的分用 get_moodle_grades。"
        "读本机存的那份；要更新请用户在终端运行 monash wes sync。",
        {})},
}
TOOL_NAMES = tuple(name for group in TOOLS.values() for name in group)
