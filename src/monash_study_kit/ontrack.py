"""OnTrack / Doubtfire 纯 Python 客户端、会话续期、本地快照与任务查询。

设计参考并致谢 bunizao/ontrack-cli (MIT License, https://github.com/bunizao/ontrack-cli)，
以纯 Python 标准库 + pypdf 重新实现，复用 monash-study-kit 的专用浏览器配置（BROWSER_PROFILE）、
原子凭据存储（SECRETS_DIR）和 PDF 文本提取（textextract），无需 Node.js 或额外依赖。

安全边界：
  * 自定义 _NoRedirect 拦截所有 3xx，Username / Auth-Token / Cookie 绝不跨重定向泄露。
  * 会话与刷新 Cookie 仅保存在 SECRETS_DIR/ontrack-session.json（0600 权限，原子写入）。
  * 所有错误摘要都会脱敏 access_token / refresh_token。
  * 下载限制 256 MiB 并校验 PDF/ZIP 文件头与 Content-Range；上传限制 100 MiB 并防符号链接与 TOCTOU。
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Any

from . import local_state, paths, textextract  # noqa: F401
from .ontrack_actions import (  # noqa: F401
    _matching_projects,
    auth_check,
    enable_after_login,
    list_chats,
    list_tasks,
    load_cache,
    project_snapshot,
    read_task_sheet_markdown,
    resolve_project_id,
    save_download,
    select_task,
    sync,
    task_detail,
    todo_summary,
    user_info,
)
from .ontrack_http import (  # noqa: F401
    DEFAULT_TIMEOUT,
    MAX_DOWNLOAD_BYTES,
    MAX_ERROR_BYTES,
    MAX_UPLOAD_FILE_BYTES,
    MAX_UPLOAD_TOTAL_BYTES,
    UPLOAD_CONTENT_TYPES,
    _content_range,
    _cookie_expired,
    _cookie_header,
    _cookie_path_matches,
    _domain_matches,
    _encode_form_data,
    _http_send,
    _NoRedirect,
    _opener,
    _read_bounded,
    _response_filename,
    _safe_filename,
    _upstream_error_detail,
    filter_applicable_cookies,
    is_valid_pdf,
    is_valid_zip,
    normalize_base_url,
    prepare_uploads,
)
from .ontrack_parser import (  # noqa: F401
    ACTION_REQUIRED_STATUSES,
    GRADE_FALLBACK,
    SECRET_KEYS,
    STATUS_META,
    SUBMISSION_TYPES,
    WRITABLE_TASK_STATES,
    OnTrackAuthError,
    OnTrackError,
    OnTrackNotFoundError,
    _effective_due,
    _effective_start,
    _is_future,
    _iso_utc,
    _local_today,
    _now_utc,
    _opt_bool,
    _opt_int,
    _opt_str,
    _parse_civil_date,
    _parse_instant,
    _redact,
    _req_int,
    _req_str,
    _sanitize_value,
    build_project_snapshot,
    grade_label,
    is_final_status,
    parse_grade_definitions,
    parse_project,
    parse_projects,
    parse_roles,
    parse_task,
    parse_task_comment,
    parse_task_definition,
    parse_unit,
    parse_unit_summary,
    parse_upload_requirements,
    safe_user_view,
    status_label,
)
from .paths import DATA_DIR, SECRETS_DIR, ensure_private_dir, load_settings, page_timezone, save_settings, write_secret  # noqa: F401

SESSION_FILE = SECRETS_DIR / "ontrack-session.json"
CACHE_DIR = DATA_DIR / "ontrack"
CACHE_FILE = CACHE_DIR / "snapshot.json"
SHEETS_DIR = CACHE_DIR / "sheets"
DEFAULT_BASE_URL = "https://ontrack.infotech.monash.edu"

RENEW_MARGIN_SECONDS = 120
REQUEST_GAP = 0.15


def configured_base_url(explicit: str | None = None) -> str:
    for candidate in (
        explicit,
        os.environ.get("MONASH_KIT_ONTRACK_URL"),
        os.environ.get("ONTRACK_BASE_URL"),
        load_settings().get("ontrack_url"),
        DEFAULT_BASE_URL,
    ):
        if candidate and str(candidate).strip():
            return normalize_base_url(str(candidate))
    return DEFAULT_BASE_URL


def discover_auth_method(base_url: str, timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    url = f"{normalize_base_url(base_url)}/api/auth/method"
    status, _, body = _http_send(url, headers={"Accept": "application/json"}, timeout=timeout)
    if status < 200 or status >= 300:
        raise OnTrackAuthError(f"无法获取 OnTrack 登录方式（HTTP {status}）", status_code=status)
    try:
        data = json.loads(body.decode("utf-8"))
    except ValueError as e:
        raise OnTrackError("OnTrack /api/auth/method 返回了无效 JSON") from e
    if not isinstance(data, dict) or not isinstance(data.get("method"), str) or not data["method"].strip():
        raise OnTrackError("OnTrack /api/auth/method 响应缺少 method")
    redirect_to = data.get("redirect_to")
    if redirect_to is not None and not isinstance(redirect_to, str):
        raise OnTrackError("OnTrack /api/auth/method 的 redirect_to 格式无效")
    return {"method": data["method"].strip(), "redirect_to": redirect_to}


def discover_login_url(base_url: str, timeout: float = DEFAULT_TIMEOUT) -> str:
    base = normalize_base_url(base_url)
    info = discover_auth_method(base, timeout=timeout)
    method = info["method"]
    redirect_to = info.get("redirect_to")
    if method != "saml" and not (redirect_to and redirect_to.strip()):
        return f"{base}/sign_in"
    if not redirect_to or not redirect_to.strip():
        raise OnTrackError("OnTrack 未返回 SAML 登录地址")
    resolved = urllib.parse.urljoin(base + "/", redirect_to.strip())
    parts = urllib.parse.urlsplit(resolved)
    is_local = parts.hostname in {"127.0.0.1", "localhost", "::1"}
    if (parts.scheme != "https" and not (parts.scheme == "http" and is_local)) or parts.username or parts.password:
        raise OnTrackError("OnTrack 返回的登录跳转地址无效")
    return resolved


def exchange_refresh_cookies(
    base_url: str,
    cookies: list[dict[str, Any]],
    *,
    now: datetime | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, Any] | None:
    """用 refresh_token (+ username) Cookie 换取短期 access_token。

    返回 None 表示服务端明确拒绝该 Cookie（401/403/419 或返回 null）；网络故障会抛 OnTrackError。
    """
    if not cookies:
        return None
    ref_now = now or _now_utc()
    base = normalize_base_url(base_url)
    cookie_val = _cookie_header(cookies)
    secrets_hide = tuple(c["value"] for c in cookies if c.get("value"))
    status, _, body = _http_send(
        f"{base}/api/auth/access-token",
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Cookie": cookie_val,
        },
        body=b'{"delete_auth_token":false}',
        timeout=timeout,
        secret_values=secrets_hide,
    )
    if status in (401, 403, 419):
        return None
    if status < 200 or status >= 300:
        raise OnTrackError(f"换取 OnTrack 访问令牌失败（HTTP {status}）", status_code=status)
    try:
        payload = json.loads(body.decode("utf-8"))
    except ValueError as e:
        raise OnTrackError("OnTrack 换取令牌返回了无效 JSON") from e
    if payload is None:
        return None
    if not isinstance(payload, dict):
        raise OnTrackAuthError("OnTrack 未返回有效的访问令牌")
    user = payload.get("user")
    token = payload.get("auth_token")
    expiry_raw = payload.get("auth_token_expiry")
    username = user.get("username") if isinstance(user, dict) else None
    if not isinstance(token, str) or not token or not isinstance(expiry_raw, str) or not isinstance(username, str) or not username:
        raise OnTrackAuthError("OnTrack 返回的会话信息不完整")
    expiry = _parse_instant(expiry_raw)
    if expiry is None or expiry <= ref_now:
        raise OnTrackAuthError("换取到的 OnTrack 访问令牌已过期")
    renewal = [c for c in cookies if c.get("name") in {"refresh_token", "username"}]
    return {
        "base_url": base,
        "username": username,
        "access_token": token,
        "auth_token_expiry": _iso_utc(expiry),
        "provenance": "browser",
        "user": safe_user_view(user, username),
        **({"refresh_cookies": renewal} if any(c.get("name") == "refresh_token" for c in renewal) else {}),
    }


def load_stored_session(base_url: str | None = None) -> dict[str, Any] | None:
    if not SESSION_FILE.is_file():
        return None
    try:
        data = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if base_url and data.get("base_url") != normalize_base_url(base_url):
        return None
    if not isinstance(data.get("username"), str) or not data["username"]:
        return None
    if not isinstance(data.get("access_token"), str) or not data["access_token"]:
        return None
    if not isinstance(data.get("base_url"), str) or not data["base_url"]:
        return None
    return data


def save_stored_session(session: dict[str, Any], *, keep_refresh: bool = True) -> dict[str, Any]:
    ensure_private_dir(SESSION_FILE.parent)
    lock_path = SESSION_FILE.with_suffix(".lock")
    with local_state.file_lock(lock_path):
        prev = load_stored_session(session["base_url"])
        to_save = dict(session)
        if keep_refresh and prev and prev.get("username") == session.get("username"):
            if "refresh_cookies" not in to_save and prev.get("refresh_cookies"):
                to_save["refresh_cookies"] = prev["refresh_cookies"]
        write_secret(SESSION_FILE, json.dumps(to_save, ensure_ascii=False, indent=2) + "\n")
    return to_save


def clear_session() -> dict[str, Any]:
    removed = False
    if SESSION_FILE.exists():
        SESSION_FILE.unlink()
        removed = True
    return {"logged_out": True, "removed_session": removed}


def _env_credentials(base_url: str) -> dict[str, Any] | None:
    username = os.environ.get("MONASH_KIT_ONTRACK_USERNAME") or os.environ.get("ONTRACK_USERNAME")
    token = os.environ.get("MONASH_KIT_ONTRACK_TOKEN") or os.environ.get("ONTRACK_AUTH_TOKEN")
    if username and token:
        return {
            "base_url": normalize_base_url(base_url),
            "username": username.strip(),
            "access_token": token.strip(),
            "auth_token_expiry": None,
            "provenance": "environment",
            "user": None,
        }
    return None


def _is_fresh(expiry_iso: str | None, now: datetime) -> bool:
    if not expiry_iso:
        return False
    return _is_future(expiry_iso, now + timedelta(seconds=RENEW_MARGIN_SECONDS))


def login_browser(
    base_url: str,
    *,
    interactive: bool = True,
    timeout: float = 300.0,
    log=print,
) -> dict[str, Any]:
    """用 monash-study-kit 专用浏览器配置（BROWSER_PROFILE）登录 OnTrack，复用已有的 Okta 会话。"""
    from .browser_login import Browser, LoginFailed
    from .cdp import WebSocketClosed

    base = normalize_base_url(base_url)
    login_url = discover_login_url(base)
    try:
        browser = Browser(login_url, headless=not interactive)
    except LoginFailed as e:
        raise OnTrackAuthError(str(e)) from e

    if interactive:
        log(f"已打开 OnTrack 登录窗口（{base}）：完成登录并勾选 Remember me，成功后窗口会自动关闭。")

    started = time.monotonic()
    last_fingerprint = ""
    last_checked = 0.0
    saw_refresh = False
    try:
        while time.monotonic() - started < timeout:
            time.sleep(1.0)
            try:
                urls = browser.page_urls()
                if interactive and not urls:
                    raise OnTrackAuthError("OnTrack 登录窗口被关掉了，尚未完成登录（请重新运行 monash ontrack login）")
                raw_cookies = browser.cdp.call("Storage.getCookies").get("cookies", [])
            except (WebSocketClosed, OSError, RuntimeError) as e:
                raise OnTrackAuthError("OnTrack 登录窗口已关闭，尚未完成登录") from e

            now = _now_utc()
            applicable = filter_applicable_cookies(raw_cookies, base, now)
            relevant = [c for c in applicable if c["name"] in {"refresh_token", "username"}]
            if not any(c["name"] == "refresh_token" for c in relevant):
                continue
            saw_refresh = True
            fp = _cookie_header(relevant)
            if fp == last_fingerprint and (time.monotonic() - last_checked) < 5.0:
                continue
            last_fingerprint = fp
            last_checked = time.monotonic()
            session = exchange_refresh_cookies(base, relevant, now=now)
            if session is not None:
                return save_stored_session(session)

        if interactive and not saw_refresh:
            raise OnTrackAuthError(
                '等待登录超时，未收到刷新 Cookie。请在 OnTrack 登录页勾选 "Remember me" 后重试，'
                "或运行 monash ontrack login --paste。"
            )
        raise OnTrackAuthError("等待 OnTrack 登录超时" if interactive else "后台自动续期 OnTrack 会话超时")
    finally:
        browser.close()


def parse_pasted_credentials(raw: str, base_url: str, username: str | None = None) -> dict[str, Any]:
    """解析 --paste 粘贴的 JSON 响应、cURL 命令、Cookie 字符串或裸 refresh_token。"""
    text = (raw or "").strip()
    if not text:
        raise ValueError("未粘贴任何凭据内容")
    base = normalize_base_url(base_url)
    host = urllib.parse.urlsplit(base).hostname or ""

    if text.startswith("{"):
        try:
            data = json.loads(text)
        except ValueError as e:
            raise ValueError("粘贴的 JSON 格式无效") from e
        token = data.get("auth_token") or data.get("access_token")
        expiry = data.get("auth_token_expiry")
        user = data.get("user") if isinstance(data.get("user"), dict) else {}
        uname = user.get("username") or data.get("username") or username
        if not token or not uname:
            raise ValueError("JSON 中缺少 auth_token 或 username")
        expiry_dt = _parse_instant(expiry) if expiry else (_now_utc() + timedelta(minutes=10))
        if expiry_dt is None or expiry_dt <= _now_utc():
            raise OnTrackAuthError("粘贴的访问令牌已过期，请重新获取")
        return {
            "kind": "session",
            "session": {
                "base_url": base,
                "username": str(uname),
                "access_token": str(token),
                "auth_token_expiry": _iso_utc(expiry_dt),
                "provenance": "paste",
                "user": safe_user_view(user, str(uname)),
            },
        }

    cookie_str = None
    curl_cookie = re.search(r"(?:-H|--header)\s+['\"]cookie:\s*([^'\"]+)['\"]", text, re.I)
    if curl_cookie:
        cookie_str = curl_cookie.group(1)
    else:
        b_flag = re.search(r"(?:-b|--cookie)\s+['\"]([^'\"]+)['\"]", text)
        if b_flag:
            cookie_str = b_flag.group(1)
        elif re.match(r"^cookie:\s*", text, re.I):
            cookie_str = re.sub(r"^cookie:\s*", "", text, flags=re.I).strip()
        elif "refresh_token=" in text:
            cookie_str = text

    cookies: list[dict[str, Any]] = []
    if cookie_str:
        for pair in cookie_str.split(";"):
            if "=" not in pair:
                continue
            k, v = pair.split("=", 1)
            k, v = k.strip(), v.strip()
            if k in {"refresh_token", "username"} and v:
                cookies.append({"name": k, "value": v, "domain": host, "path": "/"})
    else:
        if re.search(r"[\s;]", text):
            raise ValueError("无法识别粘贴的格式：请粘贴 Cookie、cURL、access-token JSON 或单个 refresh_token")
        cookies.append({"name": "refresh_token", "value": text, "domain": host, "path": "/"})

    if not any(c["name"] == "refresh_token" for c in cookies):
        raise ValueError("粘贴的内容中没有找到 refresh_token")
    if username and not any(c["name"] == "username" for c in cookies):
        cookies.append({"name": "username", "value": username.strip(), "domain": host, "path": "/"})
    return {"kind": "cookies", "cookies": cookies}


def login_paste(base_url: str, raw: str, *, username: str | None = None) -> dict[str, Any]:
    base = normalize_base_url(base_url)
    parsed = parse_pasted_credentials(raw, base, username=username)
    if parsed["kind"] == "session":
        return save_stored_session(parsed["session"])
    session = exchange_refresh_cookies(base, parsed["cookies"])
    if session is None:
        raise OnTrackAuthError("OnTrack 拒绝了粘贴的 refresh_token（可能已过期或缺少 --username）")
    return save_stored_session(session)


def resolve_session(
    base_url: str | None = None,
    *,
    force_refresh: bool = False,
    rejected_token: str | None = None,
    allow_headless_browser: bool = True,
) -> dict[str, Any]:
    base = configured_base_url(base_url)
    env_sess = _env_credentials(base)
    if env_sess:
        return env_sess

    now = _now_utc()
    cached = load_stored_session(base)
    if rejected_token and cached and cached.get("access_token") == rejected_token:
        cached = {**cached, "access_token_invalidated": True}
        save_stored_session(cached)

    if (
        not force_refresh
        and cached
        and not cached.get("access_token_invalidated")
        and _is_fresh(cached.get("auth_token_expiry"), now)
    ):
        return cached

    if cached and cached.get("refresh_cookies"):
        applicable = filter_applicable_cookies(cached["refresh_cookies"], base, now)
        renewed = exchange_refresh_cookies(base, applicable, now=now)
        if renewed is not None:
            if renewed["username"] != cached["username"]:
                raise OnTrackAuthError("刷新 Cookie 返回了另一个账号，请重新运行 monash ontrack login")
            return save_stored_session(renewed)
        stripped = {k: v for k, v in cached.items() if k != "refresh_cookies"}
        if not _is_future(cached.get("auth_token_expiry"), now) or cached.get("access_token_invalidated"):
            stripped["access_token_invalidated"] = True
        save_stored_session(stripped, keep_refresh=False)
        cached = stripped

    settings = load_settings()
    if (
        allow_headless_browser
        and settings.get("auto_relogin", True)
        and (paths.BROWSER_PROFILE / "Default").exists()
    ):
        try:
            return login_browser(base, interactive=False, timeout=25.0, log=lambda *_: None)
        except OnTrackAuthError:
            pass

    if (
        not force_refresh
        and cached
        and not cached.get("access_token_invalidated")
        and _is_future(cached.get("auth_token_expiry"), _now_utc())
    ):
        return cached

    raise OnTrackAuthError("OnTrack 未登录或会话已过期。请运行 monash ontrack login 重新登录。")


def local_status() -> dict[str, Any]:
    settings = load_settings()
    url = (
        os.environ.get("MONASH_KIT_ONTRACK_URL")
        or os.environ.get("ONTRACK_BASE_URL")
        or settings.get("ontrack_url")
        or DEFAULT_BASE_URL
    )
    stored = load_stored_session()
    now = _now_utc()
    refresh_expiry = None
    if stored and stored.get("refresh_cookies"):
        for c in stored["refresh_cookies"]:
            if c.get("name") == "refresh_token" and c.get("expires") is not None:
                exp = c["expires"]
                if isinstance(exp, (int, float)):
                    refresh_expiry = _iso_utc(datetime.fromtimestamp(float(exp), tz=timezone.utc))
                else:
                    refresh_expiry = str(exp)
    cache = load_cache()
    return {
        "enabled": bool(settings.get("ontrack_enabled")),
        "write_enabled": bool(settings.get("ontrack_write_enabled")),
        "base_url": url or (stored or {}).get("base_url") or None,
        "configured": bool(stored or (url and _env_credentials(url))),
        "username": (stored or {}).get("username"),
        "provenance": (stored or {}).get("provenance"),
        "access_token_valid": bool(stored and not stored.get("access_token_invalidated") and _is_future(stored.get("auth_token_expiry"), now)),
        "access_token_expiry": (stored or {}).get("auth_token_expiry"),
        "has_refresh_cookie": bool(stored and any(c.get("name") == "refresh_token" for c in stored.get("refresh_cookies") or [])),
        "refresh_cookie_expiry": refresh_expiry,
        "cached_units": len(cache.get("projects", [])) if cache else 0,
        "cached_tasks": sum(len(p.get("tasks", [])) for p in (cache or {}).get("projects", [])),
        "last_sync": (cache or {}).get("synced_at"),
    }


class OnTrackClient:
    """OnTrack / Doubtfire HTTP 客户端，带自动 401/419 续期重试与只读/写接口封装。"""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        session: dict[str, Any] | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        delay: float = REQUEST_GAP,
    ):
        self.session = session or resolve_session(base_url)
        self.base_url = normalize_base_url(self.session["base_url"])
        self.timeout = timeout
        self.delay = delay
        self._last_req = 0.0
        self._projects_cache: dict[bool, list[dict[str, Any]]] = {}

    def _pace(self) -> None:
        if self.delay <= 0:
            return
        wait = self.delay - (time.monotonic() - self._last_req)
        if wait > 0:
            time.sleep(wait)
        self._last_req = time.monotonic()

    def _url(self, path: str, query: dict[str, Any] | None = None) -> str:
        full = f"{self.base_url}/{path.lstrip('/')}"
        if query:
            params = []
            for k, v in query.items():
                if v is None:
                    continue
                if isinstance(v, bool):
                    params.append((k, "true" if v else "false"))
                else:
                    params.append((k, str(v)))
            if params:
                full += "?" + urllib.parse.urlencode(params)
        return full

    def _send(
        self,
        path: str,
        *,
        method: str = "GET",
        query: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
        limit: int | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        url = self._url(path, query)
        upper = method.upper()
        for attempt in range(2):
            self._pace()
            tok = self.session["access_token"]
            req_headers = {
                "Accept": "application/json",
                "Username": self.session["username"],
                "Auth-Token": tok,
                **(headers or {}),
            }
            status, resp_headers, data = _http_send(
                url,
                method=upper,
                headers=req_headers,
                body=body,
                timeout=self.timeout,
                limit=limit,
                secret_values=(tok,),
            )
            if status in (401, 419) and upper == "GET" and attempt == 0 and self.session.get("provenance") != "environment":
                self.session = resolve_session(self.base_url, force_refresh=True, rejected_token=tok)
                continue
            if status in (401, 419):
                raise OnTrackAuthError("OnTrack 拒绝了当前登录会话，请运行 monash ontrack login 重新登录。", status_code=status)
            if status == 404:
                raise OnTrackNotFoundError("OnTrack 中找不到请求的课程或任务")
            if status < 200 or status >= 300:
                detail = _upstream_error_detail(data)
                if detail:
                    detail = _redact(detail, tok)
                raise OnTrackError(
                    f"OnTrack 返回 HTTP {status}" + (f"：{detail}" if detail else ""),
                    status_code=status,
                )
            return status, resp_headers, data
        raise OnTrackAuthError("刷新后的 OnTrack 会话仍被拒绝", status_code=419)

    def _request_json(
        self,
        path: str,
        *,
        method: str = "GET",
        query: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
    ) -> tuple[int, Any]:
        status, _, data = self._send(path, method=method, query=query, headers=headers, body=body)
        try:
            return status, json.loads(data.decode("utf-8"))
        except ValueError as e:
            raise OnTrackError("OnTrack 返回了无效的 JSON 响应") from e

    def download_file(
        self,
        path: str,
        *,
        query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        base_headers = {"Accept": "application/octet-stream"}
        status, hdrs, first = self._send(path, query=query, headers=base_headers, limit=MAX_DOWNLOAD_BYTES)
        ctype = (hdrs.get("content-type") or "").split(";", 1)[0].strip() or None
        fname = _response_filename(hdrs.get("content-disposition"))
        if status != 206:
            return {"bytes": first, "content_type": ctype, "filename": fname}

        cr = _content_range(hdrs.get("content-range"))
        if not cr or cr[0] != 0 or len(first) != (cr[1] - cr[0] + 1):
            raise OnTrackError("OnTrack 返回了无效的 Content-Range 响应")
        total = cr[2]
        if total > MAX_DOWNLOAD_BYTES:
            raise OnTrackError("OnTrack 下载超过 256 MiB 上限")
        buf = bytearray(total)
        buf[0:len(first)] = first
        offset = cr[1] + 1
        while offset < total:
            r_status, r_hdrs, part = self._send(
                path,
                query=query,
                headers={**base_headers, "Range": f"bytes={offset}-"},
                limit=MAX_DOWNLOAD_BYTES,
            )
            r_cr = _content_range(r_hdrs.get("content-range"))
            if r_status != 206 or not r_cr or r_cr[0] != offset or r_cr[2] != total or len(part) != (r_cr[1] - r_cr[0] + 1):
                raise OnTrackError("OnTrack 分片下载返回的 Content-Range 无效")
            buf[offset:offset + len(part)] = part
            offset = r_cr[1] + 1
        return {"bytes": bytes(buf), "content_type": ctype, "filename": fname}

    def auth_method(self) -> dict[str, Any]:
        return discover_auth_method(self.base_url, timeout=self.timeout)

    def projects(self, include_inactive: bool = False) -> list[dict[str, Any]]:
        if include_inactive not in self._projects_cache:
            _, raw = self._request_json("api/projects", query={"include_inactive": include_inactive})
            self._projects_cache[include_inactive] = parse_projects(raw)
        return self._projects_cache[include_inactive]

    def project(self, project_id: int) -> dict[str, Any]:
        try:
            _, raw = self._request_json(f"api/projects/{project_id}")
        except OnTrackError as e:
            if e.status_code == 403:
                raise OnTrackError(
                    f"无权访问项目 {project_id}（项目 ID 请使用 monash ontrack courses --include-inactive 显示的 id）",
                    status_code=403,
                ) from e
            raise
        return parse_project(raw)

    def unit(self, unit_id: int) -> dict[str, Any]:
        _, raw = self._request_json(f"api/units/{unit_id}")
        return parse_unit(raw)

    def roles(self, active_only: bool = True) -> list[dict[str, Any]]:
        _, raw = self._request_json("api/unit_roles", query={"active_only": active_only})
        return parse_roles(raw)

    def download_unit_resources(self, project_id: int) -> dict[str, Any]:
        proj = self.project(project_id)
        unit_id = proj["unit"]["id"]
        dl = self.download_file(f"api/units/{unit_id}/all_resources")
        if not is_valid_zip(dl["bytes"]):
            raise OnTrackError("OnTrack 返回的课程资源压缩包不是有效的 ZIP 文件")
        return {
            "project_id": project_id,
            "unit_id": unit_id,
            "unit_code": proj["unit"]["code"],
            "filename": dl["filename"] or f"{_safe_filename(proj['unit']['code'])}-resources.zip",
            "bytes": dl["bytes"],
        }

    def download_task_sheet(self, unit_id: int, task_definition_id: int) -> dict[str, Any]:
        dl = self.download_file(
            f"api/units/{unit_id}/task_definitions/{task_definition_id}/task_pdf",
            query={"as_attachment": True},
        )
        if (dl.get("filename") or "").lower() == "filenotfound.pdf":
            raise OnTrackError("该任务没有任务书 PDF（task sheet）")
        if dl.get("content_type") != "application/pdf" or not is_valid_pdf(dl["bytes"]):
            raise OnTrackError("OnTrack 返回的任务书不是有效的 PDF 文件")
        return dl

    def download_task_resources(self, unit_id: int, task_definition_id: int) -> dict[str, Any]:
        return self.download_file(
            f"api/units/{unit_id}/task_definitions/{task_definition_id}/task_resources"
        )

    def task_comments(self, project_id: int, task_definition_id: int) -> list[dict[str, Any]]:
        """注意：Doubtfire 服务端在拉取评论历史时会顺带把非讨论类消息标为已读。"""
        _, raw = self._request_json(f"api/projects/{project_id}/task_def_id/{task_definition_id}/comments")
        if not isinstance(raw, list):
            raise OnTrackError("task comments 必须是列表")
        return [parse_task_comment(c) for c in raw]

    def update_task_state(self, project_id: int, task_definition_id: int, state: str) -> dict[str, Any]:
        if state not in WRITABLE_TASK_STATES:
            raise ValueError(f"状态必须是：{', '.join(WRITABLE_TASK_STATES)}")
        payload = json.dumps({"trigger": state}).encode("utf-8")
        _, raw = self._request_json(
            f"api/projects/{project_id}/task_def_id/{task_definition_id}",
            method="PUT",
            headers={"Content-Type": "application/json"},
            body=payload,
        )
        if not isinstance(raw, dict):
            raise OnTrackError("update_task_state 返回了无效对象")
        return {
            "id": _req_int(raw.get("id"), "task_update.id"),
            "task_definition_id": _req_int(raw.get("task_definition_id"), "task_update.task_definition_id"),
            "status": _req_str(raw.get("status"), "task_update.status"),
        }

    def add_task_comment(self, project_id: int, task_definition_id: int, message: str) -> dict[str, Any]:
        body = urllib.parse.urlencode({"comment": message}).encode("utf-8")
        _, raw = self._request_json(
            f"api/projects/{project_id}/task_def_id/{task_definition_id}/comments",
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
            body=body,
        )
        return parse_task_comment(raw)

    def submit_task(
        self,
        project_id: int,
        task_definition_id: int,
        uploads: list[dict[str, Any]],
        *,
        submission_type: str = "ready_for_feedback",
        comment: str | None = None,
        accept_tii_eula: bool = False,
    ) -> dict[str, Any]:
        if submission_type not in SUBMISSION_TYPES:
            raise ValueError(f"提交类型必须是：{', '.join(SUBMISSION_TYPES)}")
        fields = [("trigger", submission_type)]
        if comment is not None:
            fields.append(("comment", comment))
        if accept_tii_eula:
            fields.append(("accepted_tii_eula", "true"))
        files = [(u["key"], u["filename"], u["content_type"], u["bytes"]) for u in uploads]
        ctype, body = _encode_form_data(fields, files)
        status, raw = self._request_json(
            f"api/projects/{project_id}/task_def_id/{task_definition_id}/submission",
            method="POST",
            headers={"Content-Type": ctype},
            body=body,
        )
        if status != 201:
            raise OnTrackError(f"OnTrack 提交返回 HTTP {status}（预期 201）", status_code=status)
        if not isinstance(raw, dict):
            raise OnTrackError("submit_task 返回了无效对象")
        return {
            "id": _req_int(raw.get("id"), "task_update.id"),
            "task_definition_id": _req_int(raw.get("task_definition_id"), "task_update.task_definition_id"),
            "status": _req_str(raw.get("status"), "task_update.status"),
        }
