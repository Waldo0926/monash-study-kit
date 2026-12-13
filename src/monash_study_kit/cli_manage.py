"""CLI client wiring, background keepalive, self-update, and uninstall handlers."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .output import emit_json, local_time, want_json

CONNECT_TARGETS = ["claude", "claude-desktop", "claude-code", "codex", "cursor", "vscode", "windsurf", "gemini", "hermes"]

# 从 PyPI 装。PyPI 上暂时装不到（刚合进 main、还没发版那几分钟，或者 PyPI 抽风）时退回 main 的 zip
PACKAGE = "monash-study-kit"
SOURCE = "https://github.com/Waldo0926/monash-study-kit/archive/refs/heads/main.zip"

# 可选依赖和用来判断装没装的模块。更新时要原样带上，不然 --reinstall 会把它们卸掉
OPTIONAL_EXTRAS = {"gmail": "google_auth_oauthlib", "attendance": "playwright", "media": "faster_whisper"}


def cmd_connect(args):
    from . import claude_setup, cli, clients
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
            return cli.EXIT_USAGE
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
    from . import cli, keepalive_service as K
    if args.kcmd == "run":
        r = K.run_once(log=print if sys.stdout and sys.stdout.isatty() else None)
        K.check_update()
        return cli.EXIT_OK if r["result"] in ("renewed", "relogged", "skipped", "busy") else 1
    if args.kcmd == "install":
        r = K.install(args.minutes)
        print(f"已打开后台续期：每 {r['minutes']} 分钟给 Moodle 续一次期，AI 软件关着也会续")
        print(f"位置：{r['where']}")
        print("电脑睡眠时不会运行，醒来后会补一次；关掉：monash keepalive uninstall")
        return cli.EXIT_OK
    if args.kcmd == "uninstall":
        print("已关掉后台续期" if K.uninstall() else "本来就没开后台续期")
        return cli.EXIT_OK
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
    return cli.EXIT_OK


def cmd_uninstall(args):
    from . import claude_setup, cli, clients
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
    if cli._yes(f"要删除所有数据吗（课件、登录状态、登录窗口的配置）？{cli.HOME}", default=False):
        from .paths import SECRETS_DIR
        if not cli.delete_all_data(cli.HOME, SECRETS_DIR):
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
