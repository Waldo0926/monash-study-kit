"""所有东西放在哪：一个目录装下数据、课件、登录凭据和专用浏览器配置。

    macOS    ~/Library/Application Support/monash-study-kit
    Windows  %LOCALAPPDATA%\\monash-study-kit
    Linux    ~/.local/share/monash-study-kit

数据可以放到别的盘（C 盘满了的话）：monash setup 第一次运行时会问，以后用 monash move <新位置> 整体搬过去。
选了别的位置时，上面这个默认目录里只留一个很小的 location.json，写着数据实际在哪。
设 MONASH_KIT_HOME 可以临时换位置（测试也靠它），优先于 location.json。卸载时删掉这两处就干净了。
用户可改的设置在 settings.json（`monash config`）。

服务器上的部署把数据、凭据、Ed 库放在各自的目录，用这几个环境变量指过去：
    MONASH_KIT_DATA     moodle.db 所在目录
    MONASH_KIT_SECRETS  cookie、日历链接、Ed 令牌所在目录
    MONASH_KIT_FILES    课件目录
    MONASH_KIT_ED_DATA  Ed 的数据目录（里面是 ed.db 和 files/，ed-digest 就是这个布局）
    MONASH_KIT_ED_TOKEN Ed 令牌文件
settings.json 里的每一项也能用 MONASH_KIT_<大写名字> 覆盖，比如 MONASH_KIT_DOWNLOAD_VIDEOS=true。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .home import DEFAULT_HOME as DEFAULT_HOME, LOCATION_FILE as LOCATION_FILE, resolve_home

PROFILE = os.environ.get("MONASH_KIT_PROFILE") or None
if PROFILE == "default":
    PROFILE = None


def is_default_profile() -> bool:
    """没有选命名 profile 时，保留原来的默认账号行为。"""
    return PROFILE is None


HOME = resolve_home()
SETTINGS_FILE = HOME / "settings.json"

DEFAULTS = {
    "materials_only": False,     # 只同步和导出课程资料；命名 profile 强制开启
    "use_ed": True,               # 不用 Ed 就设 false：同步、待办、体检不再提醒 Ed，AI 里也不列 Ed 的工具
    "gmail_enabled": False,      # monash gmail login 成功后自动打开：本地 MCP 的邮件工具
    "gmail_sync_minutes": 30,     # 开了 Gmail 时，MCP 在跑的时候多久在后台同步一次邮件；0 = 不自动同步
    "gmail_manage_enabled": False,  # 登录时自动打开（--read-only 除外）：起草、发草稿、改标签，每次先预览、用户确认才执行
    "attendance_enabled": False,  # monash attendance login 成功后自动打开：本地 MCP 的考勤工具
    "attendance_auto_sync": True,  # 开了考勤时按课表自动读：工作日早上 8 点，每节没签到的课开始 15 分钟后
    "attendance_fast_read": True,   # 不开浏览器直接请求门户页面（结构对不上会自动改用浏览器）；monash attendance probe 可以对照
    "attendance_keepalive_minutes": 0,  # 多久用一次轻量请求给考勤登录续期；0 = 不续期，先测出登录能维持多久再定
    "attendance_submit_enabled": False,  # 考勤登录时自动打开：签到提交，每次先预览、用户确认才执行
    "ontrack_enabled": False,     # monash ontrack login 成功后自动打开：OnTrack / Doubtfire 本地与远程 MCP 工具及待办整合
    "ontrack_url": "https://ontrack.infotech.monash.edu",  # Monash OnTrack / Doubtfire 默认站点地址（HTTPS），可用 --url 或设置覆盖
    "ontrack_write_enabled": False,  # 默认只读；设为 true 后 MCP 允许预览并经用户确认后修改任务状态、读/发导师消息（不含交作业）
    "allocate_enabled": False,    # monash allocate sync 成功后自动打开：本地 MCP 可以查课表，只读
    "wes_enabled": False,         # monash wes sync 成功后自动打开：本地 MCP 可以查成绩单，只读；远程 MCP 不给
    "download_videos": False,     # 录像动辄几百 MB；没装 [media] 转不了字幕，下下来 Claude 也看不了
    "max_file_mb": 300,           # 单个课件超过多少 MB 就不下，记成链接；0 = 不限。整个文件夹的 zip 超了会改成一个个下
    "skip_types": "",             # 不下哪几类文件，逗号隔开：slides,docs,sheets,archives,images,audio,code,pdf（录像看 download_videos）
    "auto_sync_hours": 1,         # MCP 在跑的时候，多久在后台同步一次
    "keepalive_minutes": 20,      # MCP 在跑的时候，多久给 Moodle 会话续一次期（空闲 4 小时就过期）
    "auto_relogin": True,          # 后台只尝试无界面恢复，失败不弹窗
    "timezone": "",               # IANA 时区，如 Australia/Melbourne；空则使用 tz_offset
    "tz_offset": 8,               # Moodle 账号的时区（页面上的时间按它显示）：马来西亚 8，澳洲 10（夏令时 11）
    "files_dir": "",              # 课件放哪；空 = 数据目录下的 files。Windows 路径太长时改成 C:\\Monash 之类
    "browser": "",                # 登录窗口用哪个浏览器程序；空 = 自动找 Chrome / Edge / Brave
    "export_format": "pdf",       # 课程资料正文导出为 pdf、both（PDF 和 md）或 md
    "export_dir": "",             # 课程资料导出到哪；空 = “下载”。每次导出在弹窗里选过就记住
    "google_docs_format": "pdf",  # Google Docs 导出格式：pdf 或 docx
    "web_notes": True,            # 抓 Moodle / Ed 链接到的课程笔记网页（老师的 github.io 讲义站之类）进全文搜索
    "update_check": True,         # 每天查一次 GitHub 上有没有新版本，有就提示
    "name_limit": 80,             # 文件名最长几个字符：Windows 整条路径不能超过 260，课程/周次/文件夹/文件四层很容易超
    "pdf_extractor": "pypdf",     # PDF 抽文字用什么：pypdf（随包装好）或 pdftotext（要另装 poppler，排版更准）
}


def _env_value(key: str, default):
    """MONASH_KIT_<KEY> 覆盖一项设置，按默认值的类型转换。"""
    raw = os.environ.get("MONASH_KIT_" + key.upper())
    if raw is None:
        return None
    if isinstance(default, bool):
        return raw.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(default, (int, float)):
        try:
            return type(default)(float(raw))
        except ValueError:
            return None
    return raw


def load_settings() -> dict:
    try:
        out = {**DEFAULTS, **json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))}
    except (OSError, ValueError, TypeError):
        out = dict(DEFAULTS)
    for key, default in DEFAULTS.items():
        v = _env_value(key, default)
        if v is not None:
            out[key] = v
    if PROFILE is not None:
        out["materials_only"] = True
    return out


# 设置在导入时读一次：Claude Desktop 启动的 MCP 读不到终端里设的环境变量，所以常用的都进 settings.json；
# 环境变量仍然优先（测试和高级用法）。
_s = load_settings()
SECRETS_DIR = Path((os.environ.get("MONASH_KIT_SECRETS") if is_default_profile() else None) or HOME / "secrets")   # Moodle cookie、Ed 令牌、日历链接（600 权限）
DATA_DIR = Path((os.environ.get("MONASH_KIT_DATA") if is_default_profile() else None) or HOME / "data")            # moodle.db、ed.db
FILES_DIR = Path((os.environ.get("MONASH_KIT_FILES") or _s["files_dir"] if is_default_profile() else None) or HOME / "files").expanduser()
_ED_DATA = os.environ.get("MONASH_KIT_ED_DATA") if is_default_profile() else None
ED_DB = Path(_ED_DATA) / "ed.db" if _ED_DATA else DATA_DIR / "ed.db"
ED_FILES_DIR = Path(_ED_DATA) / "files" if _ED_DATA else DATA_DIR / "ed-files"   # Ed Lessons 的课件 PDF
ED_TOKEN_FILE = Path((os.environ.get("MONASH_KIT_ED_TOKEN") if is_default_profile() else None) or SECRETS_DIR / "ed-token")
BROWSER_PROFILE = HOME / "browser-profile"   # 专用登录窗口的配置目录，和日常浏览器分开
LOG_FILE = HOME / "mcp.log"
TZ_OFFSET = float(os.environ.get("MONASH_KIT_TZ_OFFSET") or _s["tz_offset"])
BROWSER = os.environ.get("MONASH_KIT_BROWSER") or _s["browser"]


def ensure_private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def write_secret(path: Path, text: str) -> None:
    """原子写入、只有自己能读（Windows 上 chmod 不起作用，但目录本来就在用户自己的目录下）。"""
    ensure_private_dir(path.parent)
    from .local_state import atomic_write
    atomic_write(path, text)


def save_settings(values: dict) -> None:
    from .local_state import atomic_write, file_lock
    with file_lock(SETTINGS_FILE.with_suffix(".lock")):
        cur = {}
        try:
            cur = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        cur.update(values)
        atomic_write(SETTINGS_FILE, json.dumps(cur, ensure_ascii=False, indent=2) + "\n")


def page_timezone():
    from datetime import timedelta, timezone
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    settings = load_settings()
    name = settings.get("timezone", "").strip()
    if name:
        try:
            return ZoneInfo(name)
        except ZoneInfoNotFoundError:
            raise ValueError(f"无效或缺少时区数据：{name}；请安装 tzdata 或检查 timezone 设置") from None
    return timezone(timedelta(hours=float(settings.get("tz_offset", 8))))
