"""OnTrack / Doubtfire HTTP transport, URL validation, binary checks, and upload helpers."""
from __future__ import annotations

import json
import os
import re
import secrets
import struct
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from .ontrack_parser import OnTrackError, _parse_instant, _redact

MAX_DOWNLOAD_BYTES = 256 * 1024 * 1024
MAX_ERROR_BYTES = 64 * 1024
MAX_UPLOAD_FILE_BYTES = 100 * 1024 * 1024
MAX_UPLOAD_TOTAL_BYTES = 100 * 1024 * 1024
DEFAULT_TIMEOUT = 30.0

UPLOAD_CONTENT_TYPES: dict[str, str] = {
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".gif": "image/gif",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".txt": "text/plain",
    ".zip": "application/zip",
}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """禁止 urllib 自动跟随重定向，避免 Username / Auth-Token / Cookie 泄露到站外。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = urllib.request.build_opener(_NoRedirect())


def normalize_base_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        raise ValueError("请提供 OnTrack 站点地址（例如 https://ontrack.example.edu）")
    if "://" not in raw:
        raw = "https://" + raw
    parts = urllib.parse.urlsplit(raw)
    if parts.username or parts.password:
        raise ValueError("OnTrack 站点地址不能包含用户名或密码")
    if parts.query or parts.fragment:
        raise ValueError("OnTrack 站点地址不能包含查询参数或锚点")
    if not parts.hostname:
        raise ValueError(f"无效的 OnTrack 站点地址：{url}")
    is_local = parts.hostname in {"127.0.0.1", "localhost", "::1"}
    if parts.scheme != "https" and not (parts.scheme == "http" and is_local):
        raise ValueError("OnTrack 站点地址必须使用 https://")
    path = parts.path.rstrip("/")
    return f"{parts.scheme}://{parts.netloc}{path}"


def _domain_matches(hostname: str, cookie_domain: str) -> bool:
    norm = cookie_domain.lstrip(".").lower()
    host = hostname.lower()
    return bool(norm) and (host == norm or host.endswith("." + norm))


def _cookie_path_matches(req_path: str, cookie_path: str) -> bool:
    if not req_path.startswith(cookie_path):
        return False
    return len(req_path) == len(cookie_path) or cookie_path.endswith("/") or req_path[len(cookie_path)] == "/"


def _cookie_expired(expires: Any, now: datetime) -> bool:
    if expires in (None, "", 0, -1):
        return False
    if isinstance(expires, (int, float)):
        return float(expires) <= now.timestamp()
    try:
        dt = _parse_instant(str(expires))
        return dt is None or dt <= now
    except OnTrackError:
        return True


def filter_applicable_cookies(records: list[dict[str, Any]], base_url: str, now: datetime) -> list[dict[str, Any]]:
    parts = urllib.parse.urlsplit(base_url)
    host = parts.hostname or ""
    is_https = parts.scheme == "https"
    out = []
    for c in records:
        name = c.get("name")
        value = c.get("value")
        domain = c.get("domain")
        path = c.get("path") if isinstance(c.get("path"), str) and c["path"].startswith("/") else "/"
        if (
            not isinstance(name, str)
            or not name
            or not isinstance(value, str)
            or not value
            or not isinstance(domain, str)
            or not _domain_matches(host, domain)
            or (c.get("secure") is True and not is_https)
            or not _cookie_path_matches("/api/auth/access-token", path)
            or _cookie_expired(c.get("expires"), now)
            or re.search(r"[;\r\n]", name)
            or re.search(r"[;\r\n]", value)
        ):
            continue
        item: dict[str, Any] = {"name": name, "value": value, "domain": domain, "path": path}
        if "secure" in c and isinstance(c["secure"], bool):
            item["secure"] = c["secure"]
        if "expires" in c and isinstance(c["expires"], (int, float, str)):
            item["expires"] = c["expires"]
        out.append(item)
    return out


def _cookie_header(cookies: list[dict[str, Any]]) -> str:
    return "; ".join(f"{c['name']}={c['value']}" for c in cookies)


def _content_range(value: str | None) -> tuple[int, int, int] | None:
    if not value:
        return None
    m = re.match(r"^bytes (\d+)-(\d+)/(\d+)$", value.strip())
    if not m:
        return None
    start, end, total = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if start < 0 or end < start or total <= end:
        return None
    return start, end, total


def _response_filename(disposition: str | None) -> str | None:
    if not disposition:
        return None
    filename = None
    ext_m = re.search(r"(?:^|;)\s*filename\*=UTF-8''([^;]+)", disposition, re.I)
    if ext_m:
        try:
            filename = urllib.parse.unquote(ext_m.group(1).strip())
        except Exception:  # noqa: BLE001
            filename = None
    if not filename:
        q_m = re.search(r'(?:^|;)\s*filename="([^"]*)"', disposition, re.I)
        if q_m:
            filename = q_m.group(1)
        else:
            p_m = re.search(r"(?:^|;)\s*filename=([^;]+)", disposition, re.I)
            if p_m:
                filename = p_m.group(1).strip()
    if not filename:
        return None
    safe = filename.replace("\\", "/").rsplit("/", 1)[-1]
    safe = re.sub(r"[\x00-\x1f\x7f]", "", safe).strip()
    return safe if safe and safe not in {".", ".."} else None


def is_valid_zip(data: bytes) -> bool:
    """校验 ZIP 结束目录与中央目录结构，避免把错误 HTML 当成压缩包保存。"""
    n = len(data)
    if n < 22:
        return False
    first = max(0, n - 22 - 0xFFFF)
    for offset in range(n - 22, first - 1, -1):
        if data[offset:offset + 4] != b"PK\x05\x06":
            continue
        disk, cd_disk, disk_entries, entries, cd_size, cd_offset, comment_len = struct.unpack_from(
            "<HHHHIIH", data, offset + 4
        )
        if offset + 22 + comment_len != n:
            continue
        if disk != 0 or cd_disk != 0 or disk_entries != entries or cd_offset + cd_size != offset:
            return False
        if entries == 0:
            return cd_size == 0
        cursor = cd_offset
        for _ in range(entries):
            if cursor + 46 > offset or data[cursor:cursor + 4] != b"PK\x01\x02":
                return False
            name_len, extra_len, cmt_len = struct.unpack_from("<HHH", data, cursor + 28)
            local_offset = struct.unpack_from("<I", data, cursor + 42)[0]
            if local_offset + 30 > cd_offset or data[local_offset:local_offset + 4] != b"PK\x03\x04":
                return False
            cursor += 46 + name_len + extra_len + cmt_len
        return cursor == offset
    return False


def is_valid_pdf(data: bytes) -> bool:
    return len(data) >= 5 and data[:5] == b"%PDF-"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip(". ")
    if not cleaned:
        return "file"
    stem = cleaned.split(".", 1)[0].upper()
    if stem in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        cleaned = "_" + cleaned
    return cleaned[:120]


def _read_bounded(resp, limit: int | None) -> bytes:
    if limit is None:
        return resp.read()
    cr = _content_range(resp.headers.get("Content-Range"))
    if cr and cr[2] > limit:
        raise OnTrackError(f"OnTrack 下载超过 {limit // (1024 * 1024)} MiB 上限")
    cl_raw = resp.headers.get("Content-Length")
    if cl_raw and cl_raw.strip().isdigit() and int(cl_raw.strip()) > limit:
        raise OnTrackError(f"OnTrack 下载超过 {limit // (1024 * 1024)} MiB 上限")
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = resp.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise OnTrackError(f"OnTrack 下载超过 {limit // (1024 * 1024)} MiB 上限")
        chunks.append(chunk)
    return b"".join(chunks)


def _upstream_error_detail(body: bytes) -> str | None:
    if not body:
        return None
    try:
        parsed = json.loads(body.decode("utf-8", errors="replace"))
    except ValueError:
        return None
    if not isinstance(parsed, dict) or not isinstance(parsed.get("error"), str):
        return None
    safe = re.sub(r"[\x00-\x1f\x7f]+", " ", parsed["error"])
    safe = re.sub(r"\s+", " ", safe).strip()
    return safe[:500] if safe else None


def _http_send(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    limit: int | None = None,
    secret_values: tuple[str, ...] = (),
) -> tuple[int, dict[str, str], bytes]:
    req = urllib.request.Request(url, data=body, method=method)
    for k, v in (headers or {}).items():
        # 使用 add_unredirected_header 双重保证敏感头不跨重定向
        if k.lower() in {"auth-token", "username", "cookie", "authorization"}:
            req.add_unredirected_header(k, v)
        else:
            req.add_header(k, v)
    try:
        resp = _opener.open(req, timeout=timeout)
        try:
            data = _read_bounded(resp, limit)
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return int(resp.status), hdrs, data
        finally:
            resp.close()
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read(MAX_ERROR_BYTES + 1)
            if len(err_body) > MAX_ERROR_BYTES:
                err_body = b""
        except OSError:
            err_body = b""
        hdrs = {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
        try:
            e.close()
        except Exception:  # noqa: BLE001
            pass
        return int(e.code), hdrs, err_body
    except urllib.error.URLError as e:
        reason = _redact(str(e.reason), *secret_values)
        raise OnTrackError(f"连不上 OnTrack：{reason}") from e
    except TimeoutError as e:
        raise OnTrackError(f"OnTrack 请求超时（{int(timeout)} 秒）") from e
    except OSError as e:
        raise OnTrackError(f"OnTrack 网络错误：{_redact(str(e), *secret_values)}") from e


def prepare_uploads(file_paths: list[str], requirements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(file_paths) != len(requirements):
        raise ValueError(
            f"该任务需要按要求顺序提交 {len(requirements)} 个文件，但只收到 {len(file_paths)} 个。"
        )
    uploads: list[dict[str, Any]] = []
    total_bytes = 0
    for idx, (raw_path, req) in enumerate(zip(file_paths, requirements), 1):
        p = Path(raw_path).expanduser()
        try:
            before = os.lstat(p)
        except OSError as e:
            raise ValueError(f"第 {idx} 个上传文件不可读：{raw_path}") from e
        if os.path.islink(p) or not p.is_file():
            raise ValueError(f"第 {idx} 个上传文件必须是普通文件（不允许符号链接）：{raw_path}")
        if before.st_size <= 0:
            raise ValueError(f"第 {idx} 个上传文件为空：{raw_path}")
        if before.st_size > MAX_UPLOAD_FILE_BYTES:
            raise ValueError(f"第 {idx} 个上传文件超过 100 MiB 本地安全上限：{raw_path}")
        try:
            data = p.read_bytes()
        except OSError as e:
            raise ValueError(f"读取第 {idx} 个上传文件失败：{raw_path}") from e
        try:
            after = os.lstat(p)
        except OSError as e:
            raise ValueError(f"第 {idx} 个上传文件在读取期间消失：{raw_path}") from e
        if (
            os.path.islink(p)
            or after.st_dev != before.st_dev
            or after.st_ino != before.st_ino
            or after.st_size != len(data)
            or after.st_mtime_ns != before.st_mtime_ns
            or after.st_ctime_ns != before.st_ctime_ns
        ):
            raise ValueError(f"第 {idx} 个上传文件在读取期间发生了变化：{raw_path}")
        total_bytes += len(data)
        if total_bytes > MAX_UPLOAD_TOTAL_BYTES:
            raise ValueError("所有上传文件总大小超过 100 MiB 上限")
        filename = p.name
        ctype = UPLOAD_CONTENT_TYPES.get(p.suffix.lower(), "application/octet-stream")
        uploads.append({
            "key": req["key"],
            "requirement_name": req["name"],
            "requirement_type": req["type"],
            "path": str(p),
            "filename": filename,
            "content_type": ctype,
            "size": len(data),
            "bytes": data,
        })
    return uploads


def _encode_form_data(
    fields: list[tuple[str, str]],
    files: list[tuple[str, str, str, bytes]],
) -> tuple[str, bytes]:
    boundary = "----MonashStudyKitOnTrack" + secrets.token_hex(12)
    chunks: list[bytes] = []
    for name, val in fields:
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        chunks.append(val.encode("utf-8"))
        chunks.append(b"\r\n")
    for key, filename, ctype, payload in files:
        safe_name = filename.replace('"', "_").replace("\r", "").replace("\n", "")
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(f'Content-Disposition: form-data; name="{key}"; filename="{safe_name}"\r\n'.encode())
        chunks.append(f"Content-Type: {ctype}\r\n\r\n".encode())
        chunks.append(payload)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return f"multipart/form-data; boundary={boundary}", b"".join(chunks)
