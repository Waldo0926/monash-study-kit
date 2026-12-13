"""Moodle CLI query, search, download, and local file subcommand handlers."""
from __future__ import annotations

import sys
import webbrowser
from pathlib import Path

from .output import emit_json, local_time, table, want_json
from .syncer import course_code


def cmd_m_overview(args):
    from . import cli
    client, con = cli.MoodleClient(), cli.db_connect()
    left = client.time_remaining()
    due = cli.F.due(client, 14)
    alerts = cli.F.alerts(client, 5)
    courses = cli._courses_for(client, con, None)
    news, missing = [], []
    for c in courses:
        news += cli.F.news(client, c, 2)
        try:
            missing += [a for a in cli.F.assignments(client, c) if a["missing"]]
        except Exception as e:  # noqa: BLE001
            print(f"! {course_code(c)} 作业汇总没拿到：{e}", file=sys.stderr)
    news = sorted(news, key=lambda x: -(x.get("time_ts") or 0))[:5]
    if want_json(args):
        return emit_json({"session_time_remaining": left, "due": due, "alerts": alerts, "news": news,
                          "possibly_missing": missing})
    print(f"会话还剩 {cli._fmt_secs(left)}\n\n== 近 14 天截止 ==")
    cli._print_due(due)
    print(f"\n== 通知 == 未读通知 {alerts['unread_notifications']}，未读消息 {alerts['unread_messages']}")
    if missing:
        print("\n== 可能漏交（已过截止、没交、没分）==")
        for a in missing:
            print(f"{local_time(a['due'])}  [{a['course']}] {a['name']}")
    print("\n== 最新公告 ==")
    for n in news:
        print(f"{local_time(n['time'])}  [{n['course']}] {n['title']}")


def cmd_m_calendar(args):
    from . import cli
    url = cli.F.calendar_url(cli.MoodleClient(), refresh=args.refresh) \
        if args.refresh or not cli.F.load_calendar_url() \
        else cli.F.load_calendar_url()
    shown = url if args.show else cli.F.mask_calendar_url(url)
    if want_json(args):
        return emit_json({"url": shown})
    print(shown)
    if not args.show:
        print("（--show 显示完整链接。它等于一把只读日历钥匙，别发到公开的地方）")
    print("订阅：苹果日历 → 文件 → 新建日历订阅；Google 日历 → 其他日历 → 通过网址添加。")


def cmd_m_submission(args):
    from . import cli, submissions
    submissions._check_access()
    data = submissions.public(submissions.details(cli.MoodleClient(), args.assignment_id))
    if want_json(args):
        return emit_json(data)
    print(data["name"])
    print(data["submission"])
    print("\n" + data["feedback"])
    for file in data["files"]:
        print(f"{file['kind']}: {file['name']} → {file['path']}")


def cmd_m_assignments(args):
    from . import cli
    client, con = cli.MoodleClient(), cli.db_connect()
    items = []
    for c in cli._courses_for(client, con, [args.course] if args.course else None):
        items += cli.F.assignments(client, c)
    if args.missing:
        items = [i for i in items if i["missing"]]
    if want_json(args):
        return emit_json(items)
    rows = [{**i, "when": local_time(i["due"]), "flag": "⚠ 可能漏交" if i["missing"] else ""} for i in items]
    table(rows, [("course", "课程", 8), ("when", "截止", 16), ("status", "提交", 22), ("grade", "成绩", 8),
                 ("flag", "", 10), ("name", "作业", 60)])
    if any(i["missing"] for i in items):
        print("\n⚠ = 已过截止、没交、也没分。面试、现场展示之类本来就不用在线交，自己核对一下。")


def cmd_m_grades(args):
    from . import cli
    client, con = cli.MoodleClient(), cli.db_connect()
    if not args.course:
        data = cli.F.grades_overview(client)
        return emit_json(data) if want_json(args) else table(data, [("grade", "总分", 10), ("course", "课程", 70)])
    course = cli.F.find_course(cli.jobs.load_courses(client, con), args.course)
    data = cli.F.grades(client, course["id"], args.graded_only)
    if want_json(args):
        return emit_json(data)
    table(data, [("item", "项目", 40), ("grade", "得分", 10), ("range", "满分", 10), ("percentage", "百分比", 8),
                 ("feedback", "反馈", 60)])


def cmd_m_news(args):
    from . import cli
    client, con = cli.MoodleClient(), cli.db_connect()
    out = []
    for c in cli._courses_for(client, con, [args.course] if args.course else None):
        out += cli.F.news(client, c, args.limit)
    out.sort(key=lambda x: -(x.get("time_ts") or 0))
    if want_json(args):
        return emit_json(out)
    for n in out:
        print(f"\n■ [{n['course']}] {n['title']}  · {n['author']} · {local_time(n['time'])}")
        text = n["text"] if args.full else n["text"][:400] + ("…" if len(n["text"]) > 400 else "")
        print("  " + text.replace("\n", "\n  "))
        print(f"  {n['url']}")


def cmd_m_search(args):
    from . import cli
    client, con = cli.MoodleClient(), cli.db_connect()
    cid = cli.F.find_course(cli.jobs.load_courses(client, con), args.course)["id"] if args.course else 1
    data = cli.F.forum_search(client, args.query, cid, args.limit)
    if want_json(args):
        return emit_json(data)
    for p in data:
        print(f"\n■ {p['subject']}  · {p['author']} · {local_time(p['time'])}")
        print("  " + (p["text"][:300] + ("…" if len(p["text"]) > 300 else "")).replace("\n", "\n  "))
        print(f"  {p['url']}")
    if not data:
        print("没有搜到。Monash 大部分课的讨论在 Ed 上（monash ed search …）。")


def cmd_m_find(args):
    from . import cli
    client, con = cli.MoodleClient(), cli.db_connect()
    data = cli.F.find(client, args.query, cli._courses_for(client, con, [args.course] if args.course else None),
                      limit=args.limit)
    if want_json(args):
        return emit_json(data)
    table(data, [("course", "课程", 8), ("type", "类型", 9), ("id", "id", 8), ("name", "名称", 45),
                 ("where", "位置", 60)])
    print("\n下载：monash moodle get <id>    打开：monash moodle open <id>")


def cmd_m_get(args):
    from . import cli
    client, con = cli.MoodleClient(), cli.db_connect()
    receipts = cli.F.get(client, args.ref, Path(args.to).expanduser(), args.force, cli.jobs.load_courses(client, con))
    if want_json(args):
        return emit_json(receipts)
    for r in receipts:
        print(f"↓ {r['path']}  ({(r['bytes'] or 0) / 1e6:.2f} MB, {r['content_type']})" if r.get("path")
              else f"↗ {r['url']}（{r['note']}）")


def cmd_m_open(args):
    from . import cli
    from .moodlelib import BASE_URL
    ref = args.ref
    if ref.startswith("http"):
        url = ref
    elif ref.isdigit() and len(ref) > 5 and not args.week:
        url = f"{BASE_URL}/mod/resource/view.php?id={ref}"
    else:
        client, con = cli.MoodleClient(), cli.db_connect()
        course = cli.F.find_course(cli.jobs.load_courses(client, con), ref)
        url = f"{BASE_URL}/course/view.php?id={course['id']}"
        if args.week:
            hits = cli.F.find(client, f"week {args.week}", [course], types={"section"})
            url = hits[0]["url"] if hits else url
    print(url)
    webbrowser.open(url)


def cmd_m_alerts(args):
    from . import cli
    data = cli.F.alerts(cli.MoodleClient(), args.limit)
    if want_json(args):
        return emit_json(data)
    print(f"未读通知 {data['unread_notifications']}，未读消息 {data['unread_messages']}")
    for n in data["notifications"]:
        print(f"{'  ' if n['read'] else '● '}{local_time(n['time'])}  {n['subject']}")


def cmd_m_messages(args):
    from . import cli
    client = cli.MoodleClient()
    if args.conversation:
        data = cli.F.conversation_messages(client, args.conversation, args.limit)
        if want_json(args):
            return emit_json(data)
        for m in data["messages"]:
            print(f"{local_time(m['time'])}  {m['from']}：{m['text']}")
        return
    data = cli.F.conversations(client, args.limit)
    if want_json(args):
        return emit_json(data)
    rows = [{**c, "flag": f"● {c['unread']}" if c["unread"] else "",
             "when": local_time((c["last"] or {}).get("time")),
             "preview": (f"{c['last']['from']}：{c['last']['text']}" if c["last"] else "").replace("\n", " ")}
            for c in data]
    table(rows, [("id", "id", 8), ("flag", "未读", 5), ("name", "对话", 24), ("when", "最后一条", 16),
                 ("preview", "内容", 60)])


def cmd_m_ls(args):
    from . import cli
    con = cli.db_connect()
    course_id = next((r["id"] for r in con.execute("SELECT id, code FROM courses ORDER BY id DESC")
                      if (r["code"] or "") == args.course.upper() or str(r["id"]) == args.course), None)
    if course_id is None:
        raise LookupError(f"本地没有课程 {args.course}（先 monash sync）")
    q, params = "SELECT path, size FROM files WHERE course_id=? AND removed_at IS NULL", [course_id]
    if args.week:
        q += " AND path LIKE ?"
        params.append(f"%/Week {int(args.week):02d}%")
    rows = con.execute(q + " ORDER BY path", params).fetchall()
    for r in rows:
        print(f"{(r['size'] or 0) / 1e6:7.1f} MB  {r['path'].split('/', 1)[1]}")
    print(f"\n{len(rows)} 个文件，在 {cli.FILES_DIR}")
