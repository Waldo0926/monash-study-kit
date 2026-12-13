"""monash：Monash 学习助手命令行。

    monash setup                 # 第一次用：登录 Ed 和 Moodle、选课、接进 Claude
    monash login                 # Moodle 登录过期了：打开专用登录窗口
    monash login ed              # 换 Ed 令牌
    monash status                # 登录状态、上次同步
    monash doctor                # 出问题时：一项项检查并告诉你怎么修
    monash help                  # 能做的事，每条附示例问法
    monash sync                  # 立刻同步 Ed + Moodle（Claude 开着时每小时自动一次）
    monash courses               # 选要跟踪的课

    monash todo                  # 本周待办：Moodle 截止/漏交 + Ed 没做完的 lesson、公告、未读回复
    monash semester --days 7     # 本地周视图，另加 --ics 可保存私有日历
    monash due [FIT2102]         # 截止日期
    monash grep "monad" [FIT2102]  # 全文搜课件、字幕稿，带页码/时间戳
    monash moodle …              # 更多 Moodle 查询：grades、news、assignments、find、get、messages…
    monash ed …                  # Ed 查询：new、threads、search、show、following、lessons、quiz、export

    monash gmail …               # 可选：学校邮箱同步、邮件待办、离线搜索（要装 [gmail]）
    monash attendance …          # 可选：考勤 login、status、sync、overview、codes、probe（要装 [attendance]）

    monash media                 # 录播：取 YouTube 字幕、下载 Zoom 录像并转写（要装 [media]）
    monash open [ed]             # 打开课件文件夹（ed：Ed Lessons 的，按 课号/周/lesson 分好）
    monash library --open        # 在浏览器里翻已同步的课件（只在本机）
    monash config                # 看/改设置
    monash update                # 更新到最新版
    monash keepalive install     # AI 软件关着时也在后台保持 Moodle 登录（macOS、Windows）
    monash connect cursor        # 接进别的 AI 软件：codex、cursor、vscode、windsurf、gemini、hermes
    monash remote serve          # 可选：自己托管远程 MCP（要自己的 HTTPS 地址），配对用 monash remote pair
    monash uninstall             # 从 Claude 和其他 AI 软件里移除（可选删除数据）

大部分查询加 --json 输出 JSON（输出被管道接走时自动是 JSON，--text 强制文本）。
退出码：0 成功，1 参数不对，2 需要登录，3 连不上 Moodle/Ed 或对方出错，4 找不到课程/帖子，130 被中断。
"""
from __future__ import annotations

import argparse
import getpass
import os
import subprocess
import sys
import urllib.error
import webbrowser
from pathlib import Path

from . import __version__, edlib, jobs
from .gmail import GmailAuthError, GmailError
from . import features as F
from .edlib import EdAuthError
from .moodlelib import FILES_DIR, MoodleAuthError, MoodleClient, MoodleError, db_connect
from .output import emit_json, local_time, relative, table, want_json
from .paths import HOME, ensure_private_dir, load_settings, save_settings
from .syncer import course_code, course_folder, write_links_md


def _fmt_secs(s: int | None) -> str:
    if s is None:
        return "未知"
    return f"{s // 3600} 小时 {s % 3600 // 60} 分" if s >= 3600 else f"{s // 60} 分"


def _yes(prompt: str, default: bool = True) -> bool:
    ans = input(prompt + (" [Y/n] " if default else " [y/N] ")).strip().lower()
    return default if not ans else ans in ("y", "yes", "是")


# ---------------------------------------------------------------- 登录

def login_moodle(interactive_only: bool = False) -> bool:
    from .browser_login import LoginFailed, ensure_login, login_moodle as window_login
    try:
        r = window_login(interactive=True) if interactive_only else ensure_login()
    except LoginFailed as e:
        print(f"Moodle 没登录成功：{e}")
        return False
    print(f"✓ Moodle 已登录（会话还剩 {_fmt_secs(r['time_remaining'])}；Claude 开着时会自动续期）")
    return True


def login_ed() -> bool:
    print("Ed 用“API 令牌”登录（不会过期，随时可以在 Ed 设置页删掉作废）：")
    print(f"  1. 在浏览器里打开 {edlib.TOKEN_PAGE}（正在帮你打开）")
    print("  2. 点 Create Token，名字随便写（比如 claude），复制生成的令牌")
    print("  3. 粘贴到下面（不会显示出来），回车")
    webbrowser.open(edlib.TOKEN_PAGE)
    for _ in range(3):
        token = getpass.getpass("Ed 令牌：").strip()
        if not token:
            print("没有输入，跳过 Ed。之后可以运行 monash login ed")
            return False
        if any(c.isspace() for c in token):
            print("令牌里不应该有空格或换行，再粘贴一次")
            continue
        try:
            user = edlib.EdClient(token=token).me().get("user", {})
        except Exception as e:  # noqa: BLE001  格式不对 Ed 回 400，删掉的回 401
            print(f"Ed 不认这个令牌（{getattr(e, 'code', e)}），再试一次")
            continue
        edlib.save_token(token)
        save_settings({"use_ed": True})
        print(f"✓ Ed 已登录：{user.get('name')} <{user.get('email')}>")
        return True
    return False


def cmd_login(args):
    if args.what == "ed":
        return 0 if login_ed() else 1
    return 0 if login_moodle(interactive_only=args.window) else 2


# ---------------------------------------------------------------- 选课

def _pick(items: list[str], chosen: set[int], title: str) -> set[int] | None:
    print(f"\n{title}")
    for i, label in enumerate(items, 1):
        print(f"  {'[x]' if i - 1 in chosen else '[ ]'} {i:>2}. {label}")
    ans = input("输入要跟踪的编号（空格分隔，如 1 3 4；直接回车保持不变）：").strip()
    if not ans:
        return None
    out = set()
    for tok in ans.replace(",", " ").split():
        if "-" in tok and tok.replace("-", "").isdigit():
            a, b = tok.split("-", 1)
            out.update(range(int(a) - 1, int(b)))
        elif tok.isdigit():
            out.add(int(tok) - 1)
    return {i for i in out if 0 <= i < len(items)}


def choose_courses(interactive: bool = True) -> None:
    """Moodle 默认跟踪本学期的课，Ed 按已跟踪的 Moodle 课号匹配；interactive 时让人改。"""
    try:
        client, con = MoodleClient(), db_connect()
        courses = sorted(jobs.load_courses(client, con), key=lambda c: -(c.get("startdate") or 0))
        tracked = {c["id"] for c in jobs.tracked_courses(con, courses)}
        if interactive:
            picked = _pick([course_folder(c) for c in courses],
                           {i for i, c in enumerate(courses) if c["id"] in tracked}, "Moodle 课程（★ 同步课件）：")
            if picked is not None:
                con.execute("UPDATE courses SET tracked=0")
                con.executemany("UPDATE courses SET tracked=1 WHERE id=?", [(courses[i]["id"],) for i in picked])
                con.commit()
                tracked = {courses[i]["id"] for i in picked}
        print("Moodle 跟踪：" + ("、".join(course_code(c) or course_folder(c) for c in courses if c["id"] in tracked) or "无"))
    except MoodleAuthError:
        print("（Moodle 没登录，先跳过 Moodle 选课）")
    if not jobs.have_ed_token():
        return
    from . import edsync
    try:
        ed = edlib.EdClient()
        conn = edlib.db_connect()
        ecs = ed.courses()
        edsync.upsert_courses(conn, ecs)
        edsync.auto_track(conn, ecs)
        rows = [dict(r) for r in conn.execute("SELECT id, code, name, status, tracked FROM courses "
                                              "ORDER BY status != 'active', id DESC")]
        if interactive:
            picked = _pick([f"{edsync.short_code(r['code'])}  {r['name']}  ({r['status']})" for r in rows],
                           {i for i, r in enumerate(rows) if r["tracked"]}, "Ed 课程（★ 同步帖子和 Lessons）：")
            if picked is not None:
                conn.execute("UPDATE courses SET tracked=0")
                conn.executemany("UPDATE courses SET tracked=1 WHERE id=?", [(rows[i]["id"],) for i in picked])
                conn.commit()
        names = [edsync.short_code(r["code"]) for r in conn.execute("SELECT code FROM courses WHERE tracked=1")]
        print("Ed 跟踪：" + ("、".join(names) or "无"))
    except EdAuthError as e:
        print(f"（Ed：{e}）")


def cmd_courses(args):
    choose_courses(interactive=True)


# ---------------------------------------------------------------- setup / status / sync

def _skip_ed() -> None:
    save_settings({"use_ed": False})
    print("好的，不用 Ed，只接 Moodle。以后要用的话运行 monash login ed")


def cmd_setup(args):
    from . import claude_setup
    if args.what == "claude":
        desktop = claude_setup.install_desktop()
        code = claude_setup.install_code()
        return 0 if desktop or code else 1
    from . import location
    from .paths import is_default_profile
    materials = load_settings().get("materials_only", False)
    if is_default_profile() and location.first_run():
        print(f"Monash 学习助手 {__version__}\n")
        choice = location.ask()
        if choice is not None:
            ensure_private_dir(choice)
            location.write_pointer(choice)
            print(f"好的，数据放在 {choice}。\n")
            location.restart_setup()
        print()
    print(f"Monash 学习助手 {__version__}\n数据都放在：{HOME}\n")
    print("== 1/4 Ed ==")
    if jobs.have_ed_token():
        print("✓ 已经有 Ed 令牌（要换就运行 monash login ed）")
    elif getattr(args, "no_ed", False) or not _yes(
            "你的课用 Ed 吗？IT、工程的课一般用，商科、传媒等很多课不用（不确定就看 Moodle 里有没有 Ed Discussion 的链接）",
            default=True):
        _skip_ed()
    elif not login_ed() and _yes("没设置 Ed 令牌。你的课是不是不用 Ed？选是的话以后不再提醒 Ed", default=False):
        _skip_ed()
    print("\n== 2/4 Moodle ==")
    from .browser_login import session_ok
    if session_ok():
        print("✓ Moodle 已经是登录状态")
    else:
        print("接下来会打开一个单独的浏览器窗口，在里面正常登录 Monash（Okta + MFA）。")
        print("这个窗口用自己的配置目录，和你平时用的浏览器互不影响。")
        input("准备好了按回车…")
        login_moodle()
    print("\n== 3/4 选课 ==")
    choose_courses(interactive=_yes("默认跟踪本学期的课。要自己挑吗？", default=False))
    if materials:
        print("\n完成！已登录并选课。只导课程资料模式下，请运行 monash sync，再用 monash export <课号> 导出。")
        return 0
    print("\n== 4/4 接进 Claude ==")
    claude_setup.install_code()
    claude_setup.install_desktop()
    _offer_keepalive()
    print()
    if _yes("现在先同步一次吗？（第一次要几分钟；不同步的话，Claude 开着时也会在后台自己同步）"):
        cmd_sync(argparse.Namespace(dry_run=False, courses=[]))
    print("\n完成！在 Claude 里问问看：“这周我有什么要交的？”")
    return 0


def _offer_keepalive() -> None:
    from . import keepalive_service as K
    if not K.supported() or K._refuse():
        return
    try:
        if K.installed():
            K.install()     # 更新成当前的程序路径（重装过的话路径可能变了）
            return
        print()
        if _yes("AI 软件关着时也在后台保持 Moodle 登录吗？（每 20 分钟续一次期，电脑开着就不会掉线）", default=True):
            r = K.install()
            print(f"✓ 已打开后台续期（{r['where']}）")
    except (OSError, ValueError) as e:
        print(f"后台续期没装上：{e}（以后可以运行 monash keepalive install）")


def cmd_status(args):
    st = jobs.read_status()
    out = {"home": str(HOME), "files": str(FILES_DIR), "last_sync": jobs.last_sync_at(st),
           "errors": st.get("errors") or {}}
    try:
        out["moodle_session_left"] = MoodleClient().time_remaining()
    except MoodleAuthError as e:
        out["moodle_problem"] = str(e)
    out["ed_token"] = jobs.have_ed_token()
    out["calendar_fallback"] = bool(F.load_calendar_url())
    st = jobs.read_status()
    out.update(sync_state=st.get("sync_state"), last_complete_sync=st.get("last_complete_sync"),
               session_recovery=st.get("session"))
    out.update(_optional_status())
    if want_json(args):
        return emit_json(out)
    print(f"数据目录：{out['home']}")
    if "moodle_session_left" in out:
        print(f"Moodle：已登录，会话还剩 {_fmt_secs(out['moodle_session_left'])}")
    else:
        print(f"Moodle：未登录（{out['moodle_problem']}）→ monash login"
              + ("；截止日期暂时用日历订阅链接" if out["calendar_fallback"] else ""))
    print(f"Ed：{'已设置令牌' if out['ed_token'] else '没有令牌 → monash login ed'}")
    print(f"上次同步：{local_time(out['last_sync'], '%Y-%m-%d %H:%M') if out['last_sync'] else '还没同步过'}")
    st = jobs.read_status()
    if st.get("sync_state") == "partial":
        print("! 上次为部分同步成功；上次完整成功：" + str(st.get("last_complete_sync") or "尚无"))
    if st.get("session", {}).get("state") in {"needs_login", "recovering", "network_error"}:
        print("会话恢复：" + st["session"]["state"])
    for k, v in out["errors"].items():
        print(f"  ! {k}：{v}")
    if "gmail" in out:
        g = out["gmail"]
        print(f"学校邮箱：本地 {g['cached_messages']} 封，上次同步 "
              f"{local_time(g['last_success'], '%Y-%m-%d %H:%M') if g['last_success'] else '还没有'}"
              + ("" if g["configured"] else "（还没授权 → monash gmail login）"))
    if "attendance" in out:
        a = out["attendance"]
        print(f"考勤：已保存 {a['cached_records']} 个班次，上次读取 "
              f"{local_time(a['last_success'], '%Y-%m-%d %H:%M') if a['last_success'] else '还没有'}"
              + ("" if a["configured"] else "（还没登录 → monash attendance login）"))
    if "ontrack" in out:
        ot = out["ontrack"]
        print(f"OnTrack：{ot['cached_units']} 门课、{ot['cached_tasks']} 个任务，上次同步 "
              f"{local_time(ot['last_sync'], '%Y-%m-%d %H:%M') if ot['last_sync'] else '还没有'}"
              + ("" if ot["configured"] else "（还没登录 → monash ontrack login）"))


def _optional_status() -> dict:
    """开了的可选功能各给一行；坏了也不影响 Moodle 和 Ed 的状态。"""
    settings, out = load_settings(), {}
    if settings.get("materials_only"):
        return out
    try:
        if settings.get("gmail_enabled"):
            from . import gmail
            store = gmail.Store()
            try:
                out["gmail"] = store.status()
            finally:
                store.close()
        if settings.get("attendance_enabled"):
            from . import attendance
            out["attendance"] = attendance.status()
        if settings.get("ontrack_enabled"):
            from . import ontrack
            out["ontrack"] = ontrack.local_status()
    except Exception as e:  # noqa: BLE001
        out["optional_problem"] = f"{type(e).__name__}: {e}"
    return out


def cmd_doctor(args):
    from . import doctor
    report = doctor.run(deep=args.deep)
    if want_json(args):
        return emit_json(report)
    print(doctor.render(report))


def cmd_help(args):
    from . import help_menu
    print(help_menu.render(cli=True))


def cmd_changes(args):
    from . import changes
    from datetime import datetime, timedelta, timezone
    since = args.since
    if args.days is not None:
        since = (datetime.now(timezone.utc) - timedelta(days=args.days)).isoformat()
    data = changes.recent(since, args.limit)
    if want_json(args):
        return emit_json(data)
    if not data:
        print("没有记录到变更；首次同步建立基线，之后才比较变化。")
    for item in data:
        print(f"{item['at']} [{item['course']}] {item['kind']}：{item['title']}")
        if item["before"] or item["after"]:
            print(f"  {item['before'] or '新增'} → {item['after']}")
        if item["url"]:
            print(f"  {item['url']}")


def _sync_overrides(args) -> None:
    """--videos / --max-mb / --skip-types 只管这一次同步：用环境变量盖掉设置，不写进 settings.json。"""
    videos = getattr(args, "videos", None)
    if videos is not None:
        os.environ["MONASH_KIT_DOWNLOAD_VIDEOS"] = "true" if videos else "false"
    if getattr(args, "max_mb", None) is not None:
        if args.max_mb < 0:
            raise ValueError("--max-mb 要填 0 或正数，0 = 不限")
        os.environ["MONASH_KIT_MAX_FILE_MB"] = str(args.max_mb)
    if getattr(args, "skip_types", None) is not None:
        from .syncer import parse_skip_types
        os.environ["MONASH_KIT_SKIP_TYPES"] = ",".join(sorted(parse_skip_types(args.skip_types)))


SKIP_SHOW = 8


def _print_held_back(m: dict) -> None:
    """同步完提醒：这一轮新跳过了哪些（太大、排除的类型），怎么补下。录像默认就不下，不在这里刷屏。"""
    parts = []
    if m.get("too_large"):
        parts.append(f"{m['too_large']} 个文件太大")
    if m.get("skipped_types"):
        parts.append(f"{m['skipped_types']} 个按 skip_types 排除")
    if not parts:
        return
    print(f"  按设置没下载：{'，'.join(parts)}")
    new = m.get("new_skips") or []
    if new:
        from .syncer import _mb
        print("  这次新跳过的：")
        for item in new[:SKIP_SHOW]:
            size = f"，{_mb(item['size'])}" if item.get("size") else ""
            why = "太大" if item["reason"] == "size" else "排除的类型"
            print(f"    {item['folder']}/{item['name']}（{why}{size}）")
        if len(new) > SKIP_SHOW:
            print(f"    …还有 {len(new) - SKIP_SHOW} 个")
    print("  monash skipped 看全部和编号；monash skipped --get 编号 只补想要的；"
          "monash sync --max-mb 1000 一次补齐太大的（已经下好的不会重下）")


def cmd_skipped(args):
    from . import skipped as SK
    con = db_connect()
    try:
        cid = None
        if args.course:
            row = con.execute("SELECT id FROM courses WHERE code=? COLLATE NOCASE OR fullname LIKE ?",
                              (args.course, f"%{args.course}%")).fetchone()
            if not row:
                print(f"本机没有 {args.course} 这门课（先 monash sync）", file=sys.stderr)
                return 4
            cid = row["id"]
        rows = SK.list_skipped(con, cid, include_videos=args.videos or bool(args.get))
        if args.get:
            picked = SK.pick(rows, args.get)
            SK.check_space(picked)
            if not want_json(args):
                size = SK.total_bytes(picked)
                print(f"补下 {len(picked)} 个文件" + (f"，一共约 {SK._mb(size)}" if size else "")
                      + "，不受大小上限和类型设置限制：")
            with jobs.sync_lock():
                res = SK.fetch(MoodleClient(), con, picked, log=lambda line: None)
            if want_json(args):
                emit_json(res)
                return 0 if not res["failed"] else 3
            for d in res["downloaded"]:
                print(f"  ↓ {d['path']}（{d['bytes'] / 1e6:.1f} MB）")
            for f in res["failed"]:
                print(f"  ! {f['path']}：{f['error']}")
            return 0 if not res["failed"] else 3
        if want_json(args):
            return emit_json(rows)
        settings = load_settings()
        limit = settings.get("max_file_mb") or 0
        print(f"大小上限：{f'{limit} MB' if limit else '不限'}；排除的类型：{settings.get('skip_types') or '无'}；"
              f"录像：{'下载' if settings.get('download_videos') else '不下载'}\n")
        if not rows:
            hidden = "" if args.videos else "（录像没列出来，加 --videos 看）"
            print("没有按设置跳过的文件" + hidden)
            return 0
        course = None
        for r in rows:
            if r["course"] != course:
                course = r["course"]
                print(course)
            extra = "，".join(x for x in (r["why"], r["size"]) if x)
            print(f"  [{r['id']}] {r['path']}（{extra}）")
        total = SK.total_bytes(rows)
        if total:
            print(f"\n知道大小的一共约 {SK._mb(total)}")
        videos = 0 if args.videos else sum(r["reason"] == "video" for r in SK.list_skipped(con, cid))
        if videos:
            print(f"\n另外有 {videos} 个录像没下载，加 --videos 一起列出来")
        print("\n只要其中几个：monash skipped --get 3 7（也可以写文件名的一部分，all 是全部）")
        print("想一次补齐太大的：monash sync --max-mb 1000，或者 monash config max_file_mb 0 不限（已经下好的不会重下）")
        return 0
    finally:
        con.close()


def cmd_sync(args):
    _sync_overrides(args)
    if getattr(args, "retry_failed", False) and (args.courses or args.dry_run or getattr(args, "refresh_google", False)):
        raise ValueError("--retry-failed 不能与指定课程、--dry-run 或 --refresh-google 同用")
    if args.courses or args.dry_run:
        client, con = MoodleClient(), db_connect()
        courses = jobs.load_courses(client, con)
        only = [F.find_course(courses, r) for r in args.courses] if args.courses else None
        con.close()
        if args.dry_run:
            st = jobs.sync_moodle(only=only, dry_run=True, refresh_google=getattr(args, "refresh_google", False))
        else:
            with jobs.sync_lock():
                st = jobs.sync_moodle(only=only, refresh_google=getattr(args, "refresh_google", False))
        print(f"新下载 {st['downloaded']} 个文件，{st['bytes'] / 1e6:.1f} MB")
        _print_held_back(st)
        return
    options = {}
    if getattr(args, "refresh_google", False):
        options["refresh_google"] = True
    if getattr(args, "retry_failed", False):
        options["retry_failed"] = True
    st = jobs.sync_all(**options)
    m, e, idx = st.get("moodle") or {}, st.get("ed") or {}, st.get("index") or {}
    print("\n同步完成：" + "，".join(x for x in [
        f"Ed 新帖 {e.get('new_threads', 0)}、新回复 {e.get('new_replies', 0)}" if "ed" not in st["errors"] else "",
        f"Moodle 新文件 {m.get('downloaded', 0)} 个（{m.get('bytes', 0) / 1e6:.1f} MB）"
        + (f"、下架 {m['removed']} 个" if m.get("removed") else "") if "moodle" not in st["errors"] else "",
        f"索引了 {idx.get('indexed', 0)} 个文件" if idx else ""] if x))
    _print_held_back(m)
    if st.get("sync_state") == "partial":
        print("  ! 部分同步成功；上次完整成功：" + str(st.get("last_complete_sync") or "尚无"))
        for name in ("ed", "moodle", "index"):
            result = st.get(name) or {}
            if result.get("failed") or result.get("errors"):
                print(f"  ! {name}：失败 {result.get('failed') or result.get('errors')} 项，下次同步会重试")
    for k, v in (st.get("errors") or {}).items():
        print(f"  ! {k}：{v}")


def reveal(path: str, select: bool = True) -> None:
    """在访达/资源管理器里打开文件夹；给的是文件就打开它所在的文件夹并选中。"""
    is_file = os.path.isfile(path)
    if sys.platform == "darwin":
        subprocess.run(["open", "-R", path] if is_file and select else ["open", path])
    elif os.name == "nt":
        if is_file and select:
            subprocess.run(["explorer", "/select,", path])
        else:
            os.startfile(path)  # noqa: S606
    else:
        subprocess.run(["xdg-open", os.path.dirname(path) if is_file else path])


def cmd_open(args):
    from .paths import ED_FILES_DIR
    folder = ED_FILES_DIR if getattr(args, "what", None) == "ed" else FILES_DIR
    folder.mkdir(parents=True, exist_ok=True)
    reveal(str(folder))
    print(folder)


def parse_setting(key: str, raw: str, current):
    """按默认值的类型解析。数字一律先当小数读：阿德莱德是 UTC+9.5，auto_sync_hours 也可以写 0.5。"""
    if key == "timezone" and raw:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(raw)
        except ZoneInfoNotFoundError:
            raise ValueError("timezone 要填 IANA 时区，如 Australia/Melbourne（Windows 需要 tzdata）") from None
    if key == "export_format" and raw not in {"pdf", "both", "md"}:
        raise ValueError("export_format 只能是 pdf、both 或 md")
    if key == "google_docs_format" and raw not in {"pdf", "docx"}:
        raise ValueError("google_docs_format 只能是 pdf 或 docx")
    if key == "skip_types":
        from .syncer import parse_skip_types
        return ",".join(sorted(parse_skip_types(raw)))
    if key == "max_file_mb":
        try:
            if float(raw) < 0:
                raise ValueError
        except ValueError:
            raise ValueError("max_file_mb 要填 0 或正数，0 = 不限") from None
    if isinstance(current, bool):
        if raw.lower() in ("true", "yes", "1", "on"):
            return True
        if raw.lower() in ("false", "no", "0", "off"):
            return False
        raise ValueError(f"{key} 只能是 true 或 false")
    if isinstance(current, (int, float)):
        try:
            num = float(raw)
        except ValueError:
            raise ValueError(f"{key} 要填数字，比如 monash config {key} {current}") from None
        return int(num) if num.is_integer() else num
    return raw


def cmd_move(args):
    """把整个数据目录（课件、数据库、登录状态、设置）搬到别的位置，比如 C 盘满了换到 D 盘。"""
    from . import location
    if os.environ.get("MONASH_KIT_HOME"):
        print("现在用的是环境变量 MONASH_KIT_HOME 指定的位置，先去掉这个环境变量再搬。", file=sys.stderr)
        return 1
    target = Path(args.target).expanduser()
    print(f"从 {HOME}\n搬到 {target}")
    print("搬之前先关掉 Claude 等用着 monash 的 AI 软件（它们开着会占着数据库）。")
    if not jobs._lock():
        print("现在有同步正在跑，等它跑完再搬。", file=sys.stderr)
        return 1
    try:
        if not args.yes and not _yes("开始搬吗？", default=True):
            return 1
        d = location.move(HOME, target)
    except location.MoveError as e:
        print(e, file=sys.stderr)
        return 1
    finally:
        # 锁文件可能已经跟着搬走了，两处都清
        jobs.LOCK_FILE.unlink(missing_ok=True)
        (target / jobs.LOCK_FILE.name).unlink(missing_ok=True)
    print(f"搬好了：{d['entries']} 项，{d['bytes'] / 1e9:.1f} GB。以后数据都在 {d['to']}。")
    print("重新打开 Claude 就行，不用重新登录。")
    return 0


def cmd_config(args):
    if not args.key:
        for k, v in load_settings().items():
            print(f"{k} = {v}")
        print("\n改：monash config download_videos true")
        print("    monash config max_file_mb 100        （单个文件超过就不下，0 = 不限）")
        print("    monash config skip_types audio,images （可选 pdf,slides,docs,sheets,archives,images,audio,code）")
        return
    cur = load_settings()
    if args.key not in cur:
        raise ValueError(f"没有这个设置：{args.key}（可用：{', '.join(cur)}）")
    if args.value is None:
        print(cur[args.key])
        return
    val = parse_setting(args.key, args.value, cur[args.key])
    save_settings({args.key: val})
    print(f"{args.key} = {val}（Claude Desktop 要重启一下才会用上新设置）")


CONNECT_TARGETS = ["claude", "claude-desktop", "claude-code", "codex", "cursor", "vscode", "windsurf", "gemini", "hermes"]


def cmd_connect(args):
    from . import claude_setup, clients
    if not args.client:
        print("可以接进这些 AI 软件（monash connect <名字>）：\n")
        rows = [["claude", "Claude Desktop + Claude Code", "运行 monash setup claude 也一样"]]
        for c in clients.CLIENTS.values():
            state = "已接入" if clients.is_connected(c.key) else ("检测到" if clients.detected(c) else "")
            rows.append([c.key, c.name, state])
        for key, name, state in rows:
            print(f"  {key:<10} {name:<30} {state}")
        print("\n--print 只打印要加的配置，不改文件；--remove 移除。")
        return 0
    if args.client.startswith("claude"):
        if args.print or args.remove:
            print("Claude 用 monash setup claude 接入、monash uninstall 移除", file=sys.stderr)
            return EXIT_USAGE
        desktop = args.client != "claude-code" and claude_setup.install_desktop()
        code = args.client != "claude-desktop" and claude_setup.install_code()
        if args.client == "claude-code" and not code:
            print("没找到 claude 命令。先装好 Claude Code 再运行一次")
        return 0 if desktop or code else 1
    client = clients.CLIENTS[args.client]
    if args.print:
        print(f"# {client.path()}")
        print(clients.snippet(client, claude_setup.server_command()))
        return 0
    if args.remove:
        print(f"已从 {client.name} 移除 monash" if clients.disconnect(args.client) else f"{client.name} 里本来就没有 monash")
        return 0
    return 0 if clients.connect(args.client) else 1


def cmd_keepalive(args):
    from . import keepalive_service as K
    if args.kcmd == "run":
        r = K.run_once(log=print if sys.stdout and sys.stdout.isatty() else None)
        K.check_update()
        return EXIT_OK if r["result"] in ("renewed", "relogged", "skipped", "busy") else 1
    if args.kcmd == "install":
        r = K.install(args.minutes)
        print(f"已打开后台续期：每 {r['minutes']} 分钟给 Moodle 续一次期，AI 软件关着也会续")
        print(f"位置：{r['where']}")
        print("电脑睡眠时不会运行，醒来后会补一次；关掉：monash keepalive uninstall")
        return EXIT_OK
    if args.kcmd == "uninstall":
        print("已关掉后台续期" if K.uninstall() else "本来就没开后台续期")
        return EXIT_OK
    st = K.status()
    if want_json(args):
        return emit_json(st)
    if not st["supported"]:
        print("这个系统还不能自动装后台续期（只支持 macOS 和 Windows）")
    elif not st["installed"]:
        print("后台续期：没开。AI 软件关着超过 4 小时 Moodle 会过期 → monash keepalive install")
    else:
        print(f"后台续期：已开，每 {st['minutes']} 分钟一次")
    if st["last_run"]:
        print(f"上次运行：{local_time(st['last_run'], '%m-%d %H:%M')}，结果 {st['last_result']}")
    return EXIT_OK


def cmd_uninstall(args):
    from . import claude_setup, clients
    path = claude_setup.desktop_config_path()
    if path and path.exists():
        if claude_setup.desktop_running():
            print("先完全退出 Claude Desktop 再运行（开着改配置会被覆盖）")
            return 1
        try:
            if claude_setup.remove_from_desktop_config(path):
                print("已从 Claude Desktop 移除 monash")
        except (ValueError, OSError) as e:
            print(f"没能自动改 Claude Desktop 的配置，请手动删掉 mcpServers 里的 monash 一项：{e}")
    import shutil
    if shutil.which("claude"):
        subprocess.run(["claude", "mcp", "remove", "-s", "user", "monash"], capture_output=True)
        print("已从 Claude Code 移除 monash")
    for key, c in clients.CLIENTS.items():
        try:
            if clients.disconnect(key):
                print(f"已从 {c.name} 移除 monash")
        except OSError:
            pass
    from . import keepalive_service
    try:
        if keepalive_service.uninstall():
            print("已关掉后台续期")
    except OSError:
        pass
    if _yes(f"要删除所有数据吗（课件、登录状态、登录窗口的配置）？{HOME}", default=False):
        from .paths import SECRETS_DIR
        if not delete_all_data(HOME, SECRETS_DIR):
            return 3
    print("最后运行 uv tool uninstall monash-study-kit 卸载程序本身")


def delete_all_data(home: Path, secrets: Path) -> bool:
    """删数据前先向 Google 吊销 Drive 和 Gmail 授权（默认账号和每个命名 profile）。
    只删本机文件的话，授权在 Google 那边还留着。吊销失败就什么都不删，方便联网后重试。"""
    import shutil
    from . import cli_profile, google_export
    folders = [secrets] + sorted(d / "secrets" for d in (home / "profiles").glob("*") if d.is_dir())
    try:
        for folder in folders:
            for token in cli_profile.TOKENS:
                google_export.revoke_token(folder / token)
    except google_export.GoogleError as e:
        print(f"{e}\n数据没有删除。联网后再运行一次，或者先到 https://myaccount.google.com/permissions 撤销授权")
        return False
    shutil.rmtree(home, ignore_errors=True)
    print("已删除")
    print(cli_profile.ED_HINT)
    return True


# 从 PyPI 装。PyPI 上暂时装不到（刚合进 main、还没发版那几分钟，或者 PyPI 抽风）时退回 main 的 zip
PACKAGE = "monash-study-kit"
SOURCE = "https://github.com/Waldo0926/monash-study-kit/archive/refs/heads/main.zip"


# 可选依赖和用来判断装没装的模块。更新时要原样带上，不然 --reinstall 会把它们卸掉
OPTIONAL_EXTRAS = {"gmail": "google_auth_oauthlib", "attendance": "playwright", "media": "faster_whisper"}


def installed_extras() -> list[str]:
    import importlib.util
    return [extra for extra, module in OPTIONAL_EXTRAS.items() if importlib.util.find_spec(module) is not None]


def update_commands(media: bool = False, extras=()) -> list[list[str]]:
    names = sorted(set(extras) | ({"media"} if media else set()))
    extra = f"[{','.join(names)}]" if names else ""
    base = ["uv", "tool", "install", "--reinstall", "--refresh"]
    return [base + [PACKAGE + extra], base + [f"{PACKAGE}{extra} @ {SOURCE}" if extra else SOURCE]]


def cmd_update(args):
    import shutil
    # 先加载好：uv 换了 Python 时会把整个环境删掉重建，装完再 import 这个进程就找不到它了
    from . import update_check
    cmds = update_commands(extras=installed_extras())
    if os.name == "nt" or not shutil.which("uv"):
        # Windows 上正在运行的 monash.exe（包括 Claude 开着的那个）不能被覆盖，要先退出 Claude 再在新窗口里跑
        print("先完全退出 Claude Desktop（托盘图标 → Quit），然后在新的 PowerShell 窗口里运行：\n")
        print("  " + " ".join(f'"{c}"' if " " in c else c for c in cmds[0]))
        return 0
    r = subprocess.run(cmds[0])
    if r.returncode != 0:
        print("\nPyPI 上没装成，改从 GitHub 装：")
        r = subprocess.run(cmds[1])
    if r.returncode == 0:
        update_check.clear()
        print("\n已更新。重启 Claude Desktop 后生效。")
    return r.returncode


def cmd_mcp(args):
    from . import mcp_server
    mcp_server.main()


def cmd_library(args):
    from . import library
    return library.command(args)


def cmd_remote(args):
    from . import remote
    return remote.command(args)


def cmd_media(args):
    from . import recordings, transcribe
    client, con = MoodleClient(), db_connect()
    jobs.load_courses(client, con)
    st = recordings.sync_recordings(client, con)
    print(f"Ed 录播：Zoom 录像 {st['zoom']} 个，YouTube 字幕 {st['youtube']} 份，已有 {st['skipped']}"
          + (f"，{len(st['errors'])} 个错误" if st["errors"] else ""))
    transcribe.run(con, limit=args.limit, match=args.match, dry_run=args.dry_run,
                   **({"model_name": args.model} if args.model else {}))
    from . import content_index
    content_index.index(con)


# ---------------------------------------------------------------- Moodle 查询

def _courses_for(client, con, refs: list[str] | None) -> list[dict]:
    courses = jobs.load_courses(client, con)
    if refs:
        return [F.find_course(courses, r) for r in refs]
    return jobs.tracked_courses(con, courses)


def cmd_semester(args):
    """A single private week view; optional .ics file never leaves this device."""
    from . import semester, todo
    try:
        client = MoodleClient()
        courses = _courses_for(client, db_connect(), None)
    except MoodleAuthError:
        client, courses = None, []
    data = todo.build(client, courses, args.days)
    attendance_data = None
    if load_settings().get("attendance_enabled"):
        try:
            from . import attendance
            attendance_data = attendance.overview(days=args.days)
        except (OSError, ValueError, RuntimeError):
            data["notes"].append("考勤本地缓存暂时无法读取")
    view = semester.semester_data(data, attendance_data)
    if args.ics is not None:
        target = semester.write_calendar(view, args.ics or None)
        view["calendar_export"] = str(target)
    if want_json(args):
        return emit_json(view)
    print(semester.render(view))
    if args.ics is not None:
        print(f"\n日历已写入本机：{view['calendar_export']}")
    print("重要：日历是本地快照，不会自动更新；请核对原始Moodle截止日期。")


def cmd_todo(args):
    from . import todo
    try:
        client = MoodleClient()
        courses = _courses_for(client, db_connect(), None)
    except MoodleAuthError:
        client, courses = None, []
    data = todo.build(client, courses, args.days)
    if want_json(args):
        return emit_json(data)
    for n in data["notes"]:
        print(f"! {n}")
    print(f"== Moodle 截止（{data['days']} 天内）==")
    _print_due(data["due"]) if data["due"] else print("（没有）")
    if data["possibly_missing"]:
        print("\n== 可能漏交（已过截止、没交、没分）==")
        for a in data["possibly_missing"]:
            print(f"{local_time(a['due'])}  [{a['course']}] {a['name']}")
    if data["ed_lessons"]:
        todo_ls = [x for x in data["ed_lessons"] if x["status"] != "attempted"]
        half = [x for x in data["ed_lessons"] if x["status"] == "attempted"]
        print("\n== Ed 还没开始的 lesson（到目前进度的下一周）==")
        for x in todo_ls:
            print(f"○ [{x['course']}] {x['title']}")
        if half:
            print(f"另外 {len(half)} 个做了一半：monash ed lessons 课号 --status attempted")
    if data.get("new_files"):
        print(f"\n== 最近 {data['days']} 天新上的课件 ==")
        for f in data["new_files"]:
            print(f"{local_time(f['synced_at'])}  [{f['course']}] {f['path'].split('/', 1)[-1]}")
    if data["announcements"]:
        print(f"\n== 最近 {data['days']} 天的公告 ==")
        for n in data["announcements"]:
            print(f"{local_time(n['time'])}  [{n['course']}] {n['title']}  ({n['ref'] or 'Moodle'})")
    if data["ed_unread_replies"]:
        print("\n== Ed 上有未读新回复 ==")
        for t in data["ed_unread_replies"]:
            print(f"{t['ref']:<13} +{t['new']}  {t['title']}{'  ★我发的/关注的' if t['mine_or_watched'] else ''}")
    ot = data.get("ontrack")
    if ot and (ot.get("due") or ot.get("attention") or ot.get("unread_chats")):
        print(f"\n== OnTrack 任务与评论（{data['days']} 天内 / 需跟进）==")
        for t in ot.get("due", []):
            print(f"{t.get('deadline') or '-':<12}  [{t['course']}] {t['task']} {t['name']}  ({t['status_label']})")
        for t in ot.get("attention", []):
            print(f"! {t.get('deadline') or '-':<10}  [{t['course']}] {t['task']} {t['name']}  ({t['status_label']})")
        for t in ot.get("unread_chats", []):
            print(f"● [{t['course']}] {t['task']} +{t['unread_comments']} 条未读导师/学生评论")


KIND_ZH = {"due": "截止", "due date": "截止", "closes": "关闭", "is due": "截止", "opens": "开放",
           "cut-off date": "最终截止", "grading due": "批改截止", "expected": "预计完成", "event": "事件",
           "course": "课程事件", "user": "个人", "site": "全站"}


def _print_due(items):
    rows = [{**i, "when": local_time(i["due"]), "left": relative(i["due"]),
             "what": i["activity"] or i["name"], "kind": KIND_ZH.get(i["kind"], i["kind"])} for i in items]
    if items and all(i.get("source") == "ical" for i in items):
        print("（Moodle 没登录，以下来自日历订阅链接，没有提交状态；monash login 后恢复）")
    table(rows, [("when", "时间", 16), ("left", "剩余", 8), ("course", "课程", 8), ("kind", "类型", 6),
                 ("what", "内容", 60)])


def _client_or_none():
    try:
        return MoodleClient()
    except MoodleAuthError:
        return None


def cmd_due(args):
    client = _client_or_none()
    course = None
    if args.course:
        # 没登录时只能按课号过滤日历订阅链接里的事件
        course = F.find_course(jobs.load_courses(client, db_connect()), args.course) if client \
            else {"id": None, "shortname": args.course.upper(), "fullname": args.course.upper()}
    items = F.due(client, args.days, course)
    return emit_json(items) if want_json(args) else _print_due(items)


def sync_export_course(ref: str, log=print, refresh_google: bool = False) -> None:
    """先同步指定 Moodle 课，再同步对应 Ed 课，最后补导 Ed 的 Google 链接。"""
    with jobs.sync_lock():
        _sync_export_course(ref, log, refresh_google)


def _sync_export_course(ref: str, log=print, refresh_google: bool = False) -> None:
    from . import google_export
    client, con = MoodleClient(), db_connect()
    try:
        courses = jobs.load_courses(client, con)
        course = F.find_course(courses, ref)
        jobs.sync_moodle(only=[course], log=log, refresh_google=refresh_google)
        if jobs.have_ed_token():
            # 导出只要课程资料：只同步 Lessons，不抓论坛帖子
            jobs.sync_ed(log=log, course_code=course_code(course), lessons_only=True)
            econ = edlib.db_connect()
            try:
                # 重新导出已在上面 Moodle 那一轮做过，这里只补 Ed 新出现的链接
                google_export.sync_course(con, course, ed_conn=econ, log=log)
                write_links_md(con, course["id"], course_folder(course))
            finally:
                econ.close()
        elif load_settings().get("use_ed", True):
            log("还没设置 Ed 令牌（monash login ed；不用 Ed 就 monash config use_ed false）")
    finally:
        con.close()


def is_terminal() -> bool:
    """有人在终端前面（不是被 Claude、脚本或管道调用）。"""
    return sys.stdin.isatty() and sys.stdout.isatty()


def export_destination(args) -> Path | None:
    """导出前先定保存位置：终端里直接运行时弹窗选（默认上次选的，没有就“下载”），选了就记住。
    返回 None 表示用户点了取消。"""
    from . import edexport, folderpick
    if args.to:
        return Path(args.to).expanduser()
    saved = Path(load_settings().get("export_dir") or "").expanduser()
    initial = saved if str(saved) not in {"", "."} and saved.is_dir() else edexport.default_dir()
    interactive = is_terminal() and not getattr(args, "json", False)
    if args.no_ask or not interactive:
        return initial
    print("请在弹出的窗口里选择导出到哪个文件夹…", file=sys.stderr, flush=True)
    try:
        chosen = folderpick.choose_folder("选择课程资料导出到哪个文件夹", initial)
    except folderpick.Unavailable:
        print(f"弹不出选择窗口，导出到：{initial}（换位置用 --to）", file=sys.stderr)
        return initial
    if chosen is None:
        return None
    save_settings({"export_dir": str(chosen)})
    return chosen


def cmd_export(args):
    """一门课的 Moodle 课件 + Ed Lessons 合成一份课程资料（zip 或文件夹），附索引。只用本机已同步的数据。"""
    from . import export as X, moodlelib
    dest = export_destination(args)
    if dest is None:
        print("已取消导出", file=sys.stderr)
        return 1
    try:
        log = lambda text: print(text, file=sys.stderr, flush=True)  # noqa: E731
        refresh_google = getattr(args, "refresh_google", False)
        if getattr(args, "sync", False) or refresh_google:
            sync_export_course(args.course, log=log, refresh_google=refresh_google)
        mcon, econ = moodlelib.db_connect(), edlib.db_connect()
        try:
            d = X.export(args.course, dest, as_dir=args.dir, moodle_con=mcon, ed_conn=econ,
                         export_format=getattr(args, "format", None), log=log)
        finally:
            mcon.close()
            econ.close()
    except (LookupError, ValueError, OSError, RuntimeError, TimeoutError) as e:
        print(e, file=sys.stderr)
        return 1
    if want_json(args):
        if d.get("pdf", {}).get("skipped_reason"):
            print(d["pdf"]["skipped_reason"], file=sys.stderr)
        return emit_json(d)
    print(f"已导出 {d['course']}（{d['bytes'] / 1e6:.1f} MB）：{d['path']}")
    if d["moodle"]:
        print(f"  Moodle：{d['moodle']['files']} 个文件，{d['moodle']['links']} 条链接")
    if d["ed"]:
        print(f"  Ed Lessons：{d['ed']['lessons']} 节 lesson，{d['ed']['files']} 个文件")
    for n in d["notes"]:
        print(f"  ! {n}")
    if d["missing"]:
        print(f"  有 {d['missing']} 项没导出，原因写在 README 索引的“没导出的内容”里")
    if args.open:
        reveal(d["path"])
    return 0


def cmd_grep(args):
    from . import content_index as CI
    hits = CI.search(db_connect(), args.query, args.course.upper() if args.course else None, args.limit)
    if want_json(args):
        return emit_json(hits)
    if not hits:
        print("没搜到。还没同步过的话先 monash sync。")
    for h in hits:
        where = f"{h['loc']}" + (f"（视频 {h['video']}）" if h["video"] else "")
        print(f"[{h['course'] or '?'}] {h['title']}  @ {where}\n    {h['snippet']}\n")


def cmd_pack(args):
    from . import context_pack
    pack = context_pack.build_context_pack(
        args.course,
        args.query,
        token_budget=args.budget,
        assignment_id=args.assignment,
    )
    if want_json(args):
        return emit_json(pack)
    print(pack["pack"])
    print(
        f"\n# tokens={pack['token_estimate']}/{pack['safe_budget']} "
        f"(budget={pack['budget']}, included={len(pack['included'])}, omitted={len(pack['omitted'])})"
    )


def cmd_m_overview(args):
    client, con = MoodleClient(), db_connect()
    left = client.time_remaining()
    due = F.due(client, 14)
    alerts = F.alerts(client, 5)
    courses = _courses_for(client, con, None)
    news, missing = [], []
    for c in courses:
        news += F.news(client, c, 2)
        try:
            missing += [a for a in F.assignments(client, c) if a["missing"]]
        except Exception as e:  # noqa: BLE001
            print(f"! {course_code(c)} 作业汇总没拿到：{e}", file=sys.stderr)
    news = sorted(news, key=lambda x: -(x.get("time_ts") or 0))[:5]
    if want_json(args):
        return emit_json({"session_time_remaining": left, "due": due, "alerts": alerts, "news": news,
                          "possibly_missing": missing})
    print(f"会话还剩 {_fmt_secs(left)}\n\n== 近 14 天截止 ==")
    _print_due(due)
    print(f"\n== 通知 == 未读通知 {alerts['unread_notifications']}，未读消息 {alerts['unread_messages']}")
    if missing:
        print("\n== 可能漏交（已过截止、没交、没分）==")
        for a in missing:
            print(f"{local_time(a['due'])}  [{a['course']}] {a['name']}")
    print("\n== 最新公告 ==")
    for n in news:
        print(f"{local_time(n['time'])}  [{n['course']}] {n['title']}")


def cmd_m_calendar(args):
    url = F.calendar_url(MoodleClient(), refresh=args.refresh) if args.refresh or not F.load_calendar_url() \
        else F.load_calendar_url()
    shown = url if args.show else F.mask_calendar_url(url)
    if want_json(args):
        return emit_json({"url": shown})
    print(shown)
    if not args.show:
        print("（--show 显示完整链接。它等于一把只读日历钥匙，别发到公开的地方）")
    print("订阅：苹果日历 → 文件 → 新建日历订阅；Google 日历 → 其他日历 → 通过网址添加。")


def cmd_m_submission(args):
    from . import submissions
    submissions._check_access()
    data = submissions.public(submissions.details(MoodleClient(), args.assignment_id))
    if want_json(args):
        return emit_json(data)
    print(data["name"])
    print(data["submission"])
    print("\n" + data["feedback"])
    for file in data["files"]:
        print(f"{file['kind']}: {file['name']} → {file['path']}")


def cmd_m_assignments(args):
    client, con = MoodleClient(), db_connect()
    items = []
    for c in _courses_for(client, con, [args.course] if args.course else None):
        items += F.assignments(client, c)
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
    client, con = MoodleClient(), db_connect()
    if not args.course:
        data = F.grades_overview(client)
        return emit_json(data) if want_json(args) else table(data, [("grade", "总分", 10), ("course", "课程", 70)])
    course = F.find_course(jobs.load_courses(client, con), args.course)
    data = F.grades(client, course["id"], args.graded_only)
    if want_json(args):
        return emit_json(data)
    table(data, [("item", "项目", 40), ("grade", "得分", 10), ("range", "满分", 10), ("percentage", "百分比", 8),
                 ("feedback", "反馈", 60)])


def cmd_m_news(args):
    client, con = MoodleClient(), db_connect()
    out = []
    for c in _courses_for(client, con, [args.course] if args.course else None):
        out += F.news(client, c, args.limit)
    out.sort(key=lambda x: -(x.get("time_ts") or 0))
    if want_json(args):
        return emit_json(out)
    for n in out:
        print(f"\n■ [{n['course']}] {n['title']}  · {n['author']} · {local_time(n['time'])}")
        text = n["text"] if args.full else n["text"][:400] + ("…" if len(n["text"]) > 400 else "")
        print("  " + text.replace("\n", "\n  "))
        print(f"  {n['url']}")


def cmd_m_search(args):
    client, con = MoodleClient(), db_connect()
    cid = F.find_course(jobs.load_courses(client, con), args.course)["id"] if args.course else 1
    data = F.forum_search(client, args.query, cid, args.limit)
    if want_json(args):
        return emit_json(data)
    for p in data:
        print(f"\n■ {p['subject']}  · {p['author']} · {local_time(p['time'])}")
        print("  " + (p["text"][:300] + ("…" if len(p["text"]) > 300 else "")).replace("\n", "\n  "))
        print(f"  {p['url']}")
    if not data:
        print("没有搜到。Monash 大部分课的讨论在 Ed 上（monash ed search …）。")


def cmd_m_find(args):
    client, con = MoodleClient(), db_connect()
    data = F.find(client, args.query, _courses_for(client, con, [args.course] if args.course else None),
                  limit=args.limit)
    if want_json(args):
        return emit_json(data)
    table(data, [("course", "课程", 8), ("type", "类型", 9), ("id", "id", 8), ("name", "名称", 45),
                 ("where", "位置", 60)])
    print("\n下载：monash moodle get <id>    打开：monash moodle open <id>")


def cmd_m_get(args):
    from pathlib import Path
    client, con = MoodleClient(), db_connect()
    receipts = F.get(client, args.ref, Path(args.to).expanduser(), args.force, jobs.load_courses(client, con))
    if want_json(args):
        return emit_json(receipts)
    for r in receipts:
        print(f"↓ {r['path']}  ({(r['bytes'] or 0) / 1e6:.2f} MB, {r['content_type']})" if r.get("path")
              else f"↗ {r['url']}（{r['note']}）")


def cmd_m_open(args):
    from .moodlelib import BASE_URL
    ref = args.ref
    if ref.startswith("http"):
        url = ref
    elif ref.isdigit() and len(ref) > 5 and not args.week:
        url = f"{BASE_URL}/mod/resource/view.php?id={ref}"
    else:
        client, con = MoodleClient(), db_connect()
        course = F.find_course(jobs.load_courses(client, con), ref)
        url = f"{BASE_URL}/course/view.php?id={course['id']}"
        if args.week:
            hits = F.find(client, f"week {args.week}", [course], types={"section"})
            url = hits[0]["url"] if hits else url
    print(url)
    webbrowser.open(url)


def cmd_m_alerts(args):
    data = F.alerts(MoodleClient(), args.limit)
    if want_json(args):
        return emit_json(data)
    print(f"未读通知 {data['unread_notifications']}，未读消息 {data['unread_messages']}")
    for n in data["notifications"]:
        print(f"{'  ' if n['read'] else '● '}{local_time(n['time'])}  {n['subject']}")


def cmd_m_messages(args):
    client = MoodleClient()
    if args.conversation:
        data = F.conversation_messages(client, args.conversation, args.limit)
        if want_json(args):
            return emit_json(data)
        for m in data["messages"]:
            print(f"{local_time(m['time'])}  {m['from']}：{m['text']}")
        return
    data = F.conversations(client, args.limit)
    if want_json(args):
        return emit_json(data)
    rows = [{**c, "flag": f"● {c['unread']}" if c["unread"] else "",
             "when": local_time((c["last"] or {}).get("time")),
             "preview": (f"{c['last']['from']}：{c['last']['text']}" if c["last"] else "").replace("\n", " ")}
            for c in data]
    table(rows, [("id", "id", 8), ("flag", "未读", 5), ("name", "对话", 24), ("when", "最后一条", 16),
                 ("preview", "内容", 60)])


def cmd_m_ls(args):
    con = db_connect()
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
    print(f"\n{len(rows)} 个文件，在 {FILES_DIR}")


# ---------------------------------------------------------------- 参数

# 退出码。argparse 默认参数错误退 2，会和"需要登录"撞车，所以 _Parser 改成退 1。
EXIT_OK, EXIT_USAGE, EXIT_AUTH, EXIT_NETWORK, EXIT_NOT_FOUND, EXIT_INTERRUPTED = 0, 1, 2, 3, 4, 130
EXIT_CODES = {
    EXIT_OK: "成功",
    EXIT_USAGE: "参数不对（看 stderr 的提示）",
    EXIT_AUTH: "需要登录：monash login（Moodle）或 monash login ed",
    EXIT_NETWORK: "连不上 Moodle/Ed，或对方返回了错误（稍后再试）",
    EXIT_NOT_FOUND: "找不到课程或帖子",
    EXIT_INTERRUPTED: "被 Ctrl-C 中断",
}


class _Parser(argparse.ArgumentParser):
    """参数错误退 EXIT_USAGE（argparse 默认退 2）。子命令的解析器也会用这个类。"""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: 错误: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    from . import cli_attendance, cli_ed, cli_gmail, cli_google, cli_ontrack, cli_profile
    ap = _Parser(prog="monash", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"monash-study-kit {__version__}")
    sub = ap.add_subparsers(dest="cmd")

    def cmd(parent, name, fn, json_flag=False, **kw):
        p = parent.add_parser(name, **kw)
        if json_flag:
            g = p.add_mutually_exclusive_group()
            g.add_argument("--json", action="store_true", help="输出 JSON（管道里默认就是）")
            g.add_argument("--text", action="store_true", help="输出文本（终端里默认就是）")
        p.set_defaults(fn=fn)
        return p

    p = cmd(sub, "setup", cmd_setup, help="第一次用：登录、选课、接进 Claude")
    p.add_argument("what", nargs="?", choices=["claude"], help="claude：只做“接进 Claude”这一步")
    p.add_argument("--no-ed", action="store_true", help="课不用 Ed（商科、传媒等）：跳过 Ed，只接 Moodle")
    p = cmd(sub, "login", cmd_login, help="登录 Moodle（默认）或设置 Ed 令牌")
    p.add_argument("what", nargs="?", choices=["moodle", "ed"], default="moodle")
    p.add_argument("--window", action="store_true", help="直接开窗口，不先试后台自动登录")
    cmd(sub, "status", cmd_status, json_flag=True, help="登录状态、上次同步")
    cmd(sub, "help", cmd_help, help="能做的事和示例问法（Claude 里怎么问、对应哪条命令）")
    p = cmd(sub, "doctor", cmd_doctor, json_flag=True, help="体检：一项项查哪里不对，告诉你怎么修")
    p.add_argument("--deep", action="store_true",
                   help="再去 Moodle 和 Ed 拉一遍，和日历订阅、课程结构、本地文件对照（要一两分钟）")
    p = cmd(sub, "sync", cmd_sync, help="同步 Ed + Moodle + 全文索引")
    p.add_argument("--retry-failed", action="store_true", help="只重试上次失败的活动、帖子、Lesson 和索引")
    p.add_argument("courses", nargs="*", help="只同步这几门 Moodle 课")
    p.add_argument("--dry-run", action="store_true", help="只列出 Moodle 会下载什么")
    p.add_argument("--refresh-google", action="store_true", help="强制重新导出 Google 文件")
    vg = p.add_mutually_exclusive_group()
    vg.add_argument("--videos", dest="videos", action="store_true", default=None, help="这次也下载录像")
    vg.add_argument("--no-videos", dest="videos", action="store_false", help="这次不下载录像")
    p.add_argument("--max-mb", type=float, metavar="N", help="这次单个文件超过 N MB 就不下（0 = 不限）")
    p.add_argument("--skip-types", metavar="TYPES", help="这次不下哪几类，逗号隔开，如 audio,images")
    cmd(sub, "courses", cmd_courses, help="选要跟踪的课")
    p = cmd(sub, "todo", cmd_todo, json_flag=True, help="本周待办")
    p.add_argument("--days", type=int, default=7)
    p = cmd(sub, "semester", cmd_semester, json_flag=True, help="本周视图：Moodle、Ed及本地考勤；可导出私有日历")
    p.add_argument("--days", type=int, default=7, choices=range(1, 32))
    p.add_argument("--ics", nargs="?", const="", metavar="PATH", help="导出本机ICS文件（默认保存到Study Kit数据目录）")
    p = cmd(sub, "skipped", cmd_skipped, json_flag=True, help="按设置没下载的文件，可以挑几个补下")
    p.add_argument("course", nargs="?", help="只看这门课")
    p.add_argument("--get", nargs="+", metavar="编号", help="补下这几个：编号、文件名的一部分，或 all")
    p.add_argument("--videos", action="store_true", help="录像也列出来")
    p = cmd(sub, "changes", cmd_changes, json_flag=True, help="本机记录的课程变更，默认最近一轮同步")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--since", help="带时区的 ISO 时间")
    group.add_argument("--days", type=int, choices=range(1, 91))
    p.add_argument("--limit", type=int, default=30, choices=range(1, 101))
    p = cmd(sub, "due", cmd_due, json_flag=True, help="截止日期")
    p.add_argument("course", nargs="?"); p.add_argument("--days", type=int, default=14)
    p = cmd(sub, "grep", cmd_grep, json_flag=True, help="全文搜课件和字幕稿")
    p.add_argument("query"); p.add_argument("course", nargs="?"); p.add_argument("--limit", type=int, default=15)
    p = cmd(sub, "pack", cmd_pack, json_flag=True, help="按 Token 预算组装课程上下文包")
    p.add_argument("course", help="课程号，如 FIT2102")
    p.add_argument("query", help="问题或任务关键词")
    p.add_argument("--budget", type=int, default=2000, help="Token 预算（400–32000，默认2000）")
    p.add_argument("--assignment", type=int, help="可选作业活动 cmid")
    p = cmd(sub, "export", cmd_export, json_flag=True, help="导出一门课的课程资料（Moodle + Ed Lessons，附索引）")
    p.add_argument("course", help="课号，如 FIT1043")
    p.add_argument("--to", help="保存到哪个文件夹（不写就弹窗选，默认上次选的或“下载”）")
    p.add_argument("--no-ask", action="store_true", help="不弹窗，直接存到上次选的文件夹或“下载”")
    p.add_argument("--dir", action="store_true", help="写成文件夹，不打 zip")
    p.add_argument("--open", action="store_true", help="导出后在文件管理器里显示")
    p.add_argument("--sync", action="store_true", help="导出前同步这门 Moodle 和 Ed 课程")
    p.add_argument("--refresh-google", action="store_true", help="同步时重新导出 Google 文件（隐含 --sync）")
    p.add_argument("--format", choices=["pdf", "both", "md"], help="正文格式（默认读取 export_format，初始为 pdf）")
    p = cmd(sub, "media", cmd_media, help="录播：YouTube 字幕、Zoom 录像下载和转写（要装 [media]）")
    p.add_argument("--limit", type=int, default=0, help="这次最多转写几个视频")
    p.add_argument("--match", help="只转写路径里含这段文字的视频")
    p.add_argument("--model", help="whisper 模型（默认 small.en；慢的电脑可以用 base.en）")
    p.add_argument("--dry-run", action="store_true")
    p = cmd(sub, "open", cmd_open, help="打开课件文件夹（monash open ed：Ed Lessons 的课件）")
    p.add_argument("what", nargs="?", choices=["ed"], help="ed=Ed Lessons 的课件文件夹")
    p = cmd(sub, "move", cmd_move, help="把数据（课件、数据库、登录状态）整个搬到别的位置，比如 C 盘满了换到 D 盘")
    p.add_argument("target", help="新位置的完整路径，如 D:\\MonashStudyKit")
    p.add_argument("--yes", action="store_true", help="不再确认")
    p = cmd(sub, "config", cmd_config, help="看/改设置")
    p.add_argument("key", nargs="?"); p.add_argument("value", nargs="?")
    p = cmd(sub, "connect", cmd_connect, help="接进别的 AI 软件：Codex、Cursor、VS Code、Windsurf、Gemini CLI、Hermes")
    p.add_argument("client", nargs="?", choices=CONNECT_TARGETS, help="不写就列出所有软件和接入状态")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--print", action="store_true", help="只打印要加进配置文件的那段，不改文件")
    g.add_argument("--remove", action="store_true", help="从这个软件里移除 monash")
    cmd(sub, "uninstall", cmd_uninstall, help="从 Claude 和其他 AI 软件移除，可选删除数据")
    k = sub.add_parser("keepalive", help="后台续期：AI 软件关着时也保持 Moodle 登录（macOS、Windows）")
    k = k.add_subparsers(dest="kcmd", required=True)
    p = cmd(k, "install", cmd_keepalive, help="装进系统定时任务（launchd / 任务计划程序）")
    p.add_argument("--minutes", type=int, help="多久续一次，默认用 keepalive_minutes（20）")
    cmd(k, "uninstall", cmd_keepalive, help="从系统定时任务里删掉")
    cmd(k, "status", cmd_keepalive, json_flag=True, help="开没开、上次运行的结果")
    cmd(k, "run", cmd_keepalive, help="马上续期一次（定时任务调用的就是它）")
    cmd(sub, "update", cmd_update, help="更新到最新版")
    cmd(sub, "mcp", cmd_mcp, help="MCP 服务器（Claude 启动它，不用手动跑）")
    p = cmd(sub, "library", cmd_library, help="本机课件浏览页（只读，不联网同步）")
    p.add_argument("--port", type=int, default=8766)
    p.add_argument("--open", action="store_true", help="同时打开浏览器")
    r = sub.add_parser("remote", help="可选的单用户自托管远程 MCP").add_subparsers(dest="action", required=True)
    p = cmd(r, "serve", cmd_remote, help="只监听本机，需自行配置 HTTPS 反向代理")
    p.add_argument("--public-url", help="HTTPS origin，如 https://study.example.org")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-background", action="store_true", help="不运行后台同步和续期")
    p.add_argument("--redirect-uri", action="append", default=[], help="可选：额外允许的完整 OAuth 回调地址，不支持通配符")
    cmd(r, "pair", cmd_remote, help="产生有效10分钟的一次性配对码")
    cmd(r, "clients", cmd_remote, help="列出已注册客户端")
    p = cmd(r, "revoke", cmd_remote, help="撤销远程授权")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true")
    g.add_argument("--client", help="撤销指定客户端")

    m = sub.add_parser("moodle", help="Moodle 查询").add_subparsers(dest="mcmd", required=True)
    cmd(m, "overview", cmd_m_overview, json_flag=True, help="近期截止、通知、公告、可能漏交")
    p = cmd(m, "due", cmd_due, json_flag=True); p.add_argument("course", nargs="?")
    p.add_argument("--days", type=int, default=14)
    p = cmd(m, "calendar", cmd_m_calendar, json_flag=True, help="iCal 订阅链接")
    p.add_argument("--refresh", action="store_true"); p.add_argument("--show", action="store_true")
    p = cmd(m, "assignments", cmd_m_assignments, json_flag=True, help="作业汇总")
    p.add_argument("course", nargs="?"); p.add_argument("--missing", action="store_true", help="只看可能漏交的")
    p = cmd(m, "submission", cmd_m_submission, json_flag=True, help="读取本人/小组已交文件清单和完整评分反馈")
    p.add_argument("assignment_id", type=int, help="作业活动 cmid")
    p = cmd(m, "grades", cmd_m_grades, json_flag=True); p.add_argument("course", nargs="?")
    p.add_argument("--graded-only", action="store_true")
    p = cmd(m, "news", cmd_m_news, json_flag=True); p.add_argument("course", nargs="?")
    p.add_argument("--limit", type=int, default=5); p.add_argument("--full", action="store_true")
    p = cmd(m, "search", cmd_m_search, json_flag=True, help="搜 Moodle 论坛"); p.add_argument("query")
    p.add_argument("course", nargs="?"); p.add_argument("--limit", type=int, default=30)
    p = cmd(m, "find", cmd_m_find, json_flag=True, help="找章节和活动"); p.add_argument("query")
    p.add_argument("course", nargs="?"); p.add_argument("--limit", type=int, default=20)
    p = cmd(m, "get", cmd_m_get, json_flag=True, help="下载单个资源"); p.add_argument("ref")
    p.add_argument("--to", default="."); p.add_argument("--force", action="store_true")
    p = cmd(m, "open", cmd_m_open, help="在浏览器里打开课程（或某周）"); p.add_argument("ref")
    p.add_argument("week", nargs="?")
    p = cmd(m, "alerts", cmd_m_alerts, json_flag=True); p.add_argument("--limit", type=int, default=10)
    p = cmd(m, "messages", cmd_m_messages, json_flag=True, help="站内私信（只读）")
    p.add_argument("conversation", nargs="?", type=int); p.add_argument("--limit", type=int, default=20)
    p = cmd(m, "ls", cmd_m_ls, help="本地已同步的课件"); p.add_argument("course"); p.add_argument("week", nargs="?")

    cli_profile.add_commands(sub.add_parser("profile", help="管理本机命名账号").add_subparsers(dest="profile_cmd", required=True))
    cli_ed.add_commands(sub.add_parser("ed", help="Ed 查询").add_subparsers(dest="ecmd", required=True))
    cli_google.add_commands(sub.add_parser("google", help="Google 课程文件只读授权").add_subparsers(dest="google_cmd", required=True))
    cli_gmail.add_commands(sub.add_parser("gmail", help="Gmail 同步、离线搜索与可选邮箱操作").add_subparsers(dest="gcmd", required=True))
    cli_attendance.add_commands(sub.add_parser("attendance", help="考勤门户：登录、状态、读取签到记录（要装 [attendance]）")
                                .add_subparsers(dest="acmd", required=True))
    cli_ontrack.add_commands(sub.add_parser("ontrack", help="OnTrack / Doubtfire：课程、任务、任务书、导师评论与提交")
                             .add_subparsers(dest="ocmd", required=True))
    return ap


def _print_update_notice() -> None:
    """有新版本就在 stderr 提一行（只在终端里，别混进脚本和 agent 读的输出）。"""
    from . import update_check
    msg = update_check.notice()
    if msg and sys.stderr.isatty():
        print(f"\n↑ {msg}", file=sys.stderr)


def setup_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream.isatty():
                stream.reconfigure(errors="replace")    # 老终端的代码页打不出的字符别让程序崩掉
            else:
                stream.reconfigure(encoding="utf-8")    # 管道/重定向：Windows 默认是本地代码页，中文会丢
        except (AttributeError, ValueError):
            pass


def main(argv: list[str] | None = None) -> int:
    setup_streams()
    ap = build_parser()
    args = ap.parse_args(argv)
    from .materials_policy import command_error
    error = command_error(args, load_settings())
    if error:
        print(error, file=sys.stderr)
        return 1
    ensure_private_dir(HOME)      # 库里有同学的名字和私密帖，只给自己读
    quiet = args.cmd in ("mcp", "update", "doctor", "remote", "library", "keepalive")
    if not quiet:
        from . import update_check
        update_check.refresh_in_background()
    if not getattr(args, "fn", None):
        ap.print_help()
        print("\n不知道能做什么？运行 monash help 看功能大全和示例问法。")
        return EXIT_OK
    try:
        code = args.fn(args) or EXIT_OK
        if not quiet:
            _print_update_notice()
        return code
    except (MoodleAuthError, EdAuthError, GmailAuthError) as e:
        print(f"{e}", file=sys.stderr)
        return EXIT_AUTH
    except LookupError as e:                   # 包括 edquery.NotFound
        print(e, file=sys.stderr)
        return EXIT_NOT_FOUND
    except jobs.SyncBusy as e:
        print(e, file=sys.stderr)
        return 1
    except ValueError as e:
        print(e, file=sys.stderr)
        return EXIT_USAGE
    except (MoodleError, GmailError, urllib.error.URLError, TimeoutError, ConnectionError) as e:
        # HTTPError 也是 URLError：Ed 的 401 已经变成 EdAuthError，走到这里的是 5xx 重试完之类
        print(f"连不上 Monash 服务，或对方出错：{e}", file=sys.stderr)
        return EXIT_NETWORK
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
    except BrokenPipeError:
        return EXIT_OK
