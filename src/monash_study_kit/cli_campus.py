"""monash allocate 和 monash wes：课表、选课和成绩单，只读。"""
from __future__ import annotations

from . import campus
from .output import emit_json, local_time, table, want_json

STATES = {"final": "", "in_progress": "还没出分", "exempted": "免修"}


def _synced(data: dict) -> str:
    return local_time(data["synced_at"], "%Y-%m-%d %H:%M")


def print_timetable(data: dict) -> None:
    rows = [{**s, "when": f"{local_time(s['start'])} 到 {local_time(s['end'], '%H:%M')}", "what": f"{s['code']} {s['type']} {s['group']}",
             "place": "，".join(s["place"]), "staff": "，".join(s["staff"])} for s in data["sessions"]]
    if rows:
        table(rows, [("when", "时间", 26), ("what", "课", 30), ("place", "教室", 30), ("staff", "老师", 60)])
    else:
        after = data["next"]
        print("这几天没有课" + (f"，下一节是 {local_time(after['start'])} 的 {after['code']} {after['type']}" if after else ""))
    if data["units"]:
        print("\n选了的课：")
        table(data["units"], [("code", "代码", 9), ("semester", "学期", 8), ("year", "年份", 5), ("campus", "校区", 12), ("name", "课名", 60)])
    for w in data["not_allocated"]:
        print(f"{w['code']} {w['type']}：" + ("还没分到班" if w["open"] else "还没开放选班"))
    if data.get("note"):
        print(f"\n{data['note']}")
    print(f"\n更新时间 {_synced(data)}")


def print_record(data: dict) -> None:
    rows = [{**u, "mark": STATES[u["state"]] or ("" if u["mark"] is None else u["mark"]), "grade": u["grade"] or ""} for u in data["units"]]
    table(rows, [("year", "年份", 5), ("period", "学期", 8), ("code", "代码", 9), ("mark", "分数", 9), ("grade", "等级", 5), ("title", "课名", 60)])
    for a in data["averages"]:
        print(f"\n{a['course']}：WAM {a['wam'] if a['wam'] is not None else '还没有'}，GPA {a['gpa'] if a['gpa'] is not None else '还没有'}")
    if data["cgpa"]:
        print(f"CGPA {'' if data['cgpa']['exact'] else '大约 '}{data['cgpa']['value']}（马来西亚校区，按每门课的等级算的，WES 上没有）")
    print(f"\n{data['note']}。更新时间 {_synced(data)}")


def run(args):
    from .browser_login import LoginFailed
    system, action = args.cmd, args.campus_cmd
    if action == "forget":
        campus.forget(system)
        print(f"本机存的 {campus.NAMES[system]} 资料删掉了")
        return None
    try:
        if action == "sync":
            campus.sync(system, log=lambda m: print(m, flush=True), timeout=args.timeout)
            print(f"{campus.NAMES[system]} 读好了，存在本机")
            return None
        data = campus.timetable(args.days, args.course) if system == "allocate" else campus.record()
    except (campus.CampusError, LoginFailed) as e:
        raise SystemExit(f"错误：{e}") from None
    if want_json(args):
        return emit_json(data)
    return print_timetable(data) if system == "allocate" else print_record(data)


def add_commands(sub, system: str) -> None:
    def command(name, help_text):
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(fn=run)
        return p

    what = "选课和课表" if system == "allocate" else "成绩单"
    p = command("sync", f"读一次{what}，登录过期时会打开窗口让你登录")
    p.add_argument("--timeout", type=int, default=300, help="等你登录完的最长秒数")
    p = command("show", f"看本机存的{what}（不联网）")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--json", action="store_true", help="输出 JSON（管道里默认就是）")
    g.add_argument("--text", action="store_true", help="输出文本（终端里默认就是）")
    if system == "allocate":
        p.add_argument("course", nargs="?", help="只看这门课，如 FIT2102")
        p.add_argument("--days", type=int, default=7, help="往后看几天")
    command("forget", f"删掉本机存的{what}")
