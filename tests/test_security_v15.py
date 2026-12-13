"""v1.5–v1.23 安全核验：远程 MCP OAuth/PKCE、确认凭据并发/防篡改、作用域隔离与 doctor 脱敏。"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import urllib.parse
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from monash_study_kit import attendance, doctor, gmail, ontrack, remote, service_actions, student_services
from monash_study_kit import mcp_server as M


def _pkce():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


@pytest.fixture
def remote_srv(tmp_path):
    con = remote.db(tmp_path / "remote.db")
    srv = remote.make_server(("127.0.0.1", 0), con)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", con
    srv.shutdown()
    srv.server_close()
    con.close()


def _http(url, method="GET", data=None, headers=None, form=None):
    import urllib.error
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    body = None
    hdrs = dict(headers or {})
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    elif data is not None:
        body = json.dumps(data).encode()
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, method=method, headers=hdrs)
    try:
        resp = opener.open(req)
    except urllib.error.HTTPError as e:
        resp = e
    raw = resp.read()
    try:
        parsed = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        parsed = raw.decode(errors="replace")
    return getattr(resp, "status", resp.code), resp.headers, parsed


def _pair_and_token(base, con, extra_form=None, client_name="Claude"):
    cb = "https://claude.ai/api/mcp/auth_callback"
    _, _, reg = _http(base + "/oauth/register", "POST", {"redirect_uris": [cb], "client_name": client_name})
    cid = reg["client_id"]
    verifier, challenge = _pkce()
    pairing = remote.open_pairing(con)
    form = {
        "client_id": cid,
        "redirect_uri": cb,
        "response_type": "code",
        "state": "st1",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "pairing_code": pairing,
        **(extra_form or {}),
    }
    st, hdr, _ = _http(base + "/oauth/authorize", "POST", form=form)
    assert st == 302
    code = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(hdr["Location"]).query))["code"]
    st, _, tok = _http(base + "/oauth/token", "POST", form={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": cb,
        "client_id": cid,
        "code_verifier": verifier,
    })
    assert st == 200
    return cid, tok


# ---------------------------------------------------------------- 1. OAuth / PKCE 负向校验与 OnTrack 远程作用域


def test_oauth_negative_pkce_expiry_and_client_mismatch(remote_srv):
    base, con = remote_srv
    cb = "https://claude.ai/api/mcp/auth_callback"
    _, _, reg = _http(base + "/oauth/register", "POST", {"redirect_uris": [cb], "client_name": "Test"})
    cid = reg["client_id"]

    # 拒绝 plain PKCE 与缺失 code_challenge
    for bad in (
        {"code_challenge": "plain-challenge", "code_challenge_method": "plain"},
        {"code_challenge_method": "S256"},
    ):
        st, _, _ = _http(base + "/oauth/authorize?" + urllib.parse.urlencode({
            "client_id": cid, "redirect_uri": cb, "response_type": "code", **bad,
        }))
        assert st == 400

    # 授权码过期被拒且随用随删
    verifier, challenge = _pkce()
    pairing = remote.open_pairing(con)
    st, hdr, _ = _http(base + "/oauth/authorize", "POST", form={
        "client_id": cid, "redirect_uri": cb, "response_type": "code",
        "code_challenge": challenge, "code_challenge_method": "S256", "pairing_code": pairing,
    })
    assert st == 302
    code = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(hdr["Location"]).query))["code"]
    con.execute("UPDATE codes SET expires=?", (remote._now() - 10,))
    st, _, err = _http(base + "/oauth/token", "POST", form={
        "grant_type": "authorization_code", "code": code, "redirect_uri": cb,
        "client_id": cid, "code_verifier": verifier,
    })
    assert st == 400 and err["error"] == "invalid_grant"

    # client_id 与 redirect_uri 不匹配被拒
    pairing = remote.open_pairing(con)
    st, hdr, _ = _http(base + "/oauth/authorize", "POST", form={
        "client_id": cid, "redirect_uri": cb, "response_type": "code",
        "code_challenge": challenge, "code_challenge_method": "S256", "pairing_code": pairing,
    })
    code2 = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(hdr["Location"]).query))["code"]
    st, _, err = _http(base + "/oauth/token", "POST", form={
        "grant_type": "authorization_code", "code": code2, "redirect_uri": cb,
        "client_id": "wrong-client", "code_verifier": verifier,
    })
    assert st == 400 and err["error"] == "invalid_grant"


def test_remote_ontrack_oauth_scopes_and_single_client_revocation(remote_srv, monkeypatch, tmp_path):
    base, con = remote_srv
    real_db = remote.db
    monkeypatch.setattr(M, "load_settings", lambda: {"ontrack_enabled": True, "ontrack_write_enabled": True})
    monkeypatch.setattr(remote, "db", lambda path=None: real_db(tmp_path / "remote.db"))

    # 元数据声明支持 ontrack.read / ontrack.write
    _, _, asm = _http(base + "/.well-known/oauth-authorization-server")
    assert {"ontrack.read", "ontrack.write"} <= set(asm["scopes_supported"])

    # 配对页默认勾选 ontrack.read，写权限 ontrack.write 默认不勾
    _, _, reg_check = _http(base + "/oauth/register", "POST", {"redirect_uris": ["https://claude.ai/api/mcp/auth_callback"]})
    _, challenge = _pkce()
    remote.open_pairing(con)
    st, _, page = _http(base + "/oauth/authorize?" + urllib.parse.urlencode({
        "client_id": reg_check["client_id"],
        "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
        "response_type": "code",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }))
    assert st == 200
    assert 'name="grant_ontrack.read" value="1" checked' in page
    assert 'name="grant_ontrack.write" value="1">' in page

    cid_a, tok_a = _pair_and_token(base, con, {"grant_ontrack.read": "1"}, client_name="ClientA")
    cid_b, tok_b = _pair_and_token(base, con, {"grant_ontrack.read": "1", "grant_ontrack.write": "1"}, client_name="ClientB")
    assert tok_a["scope"] == "monash ontrack.read"
    assert tok_b["scope"] == "monash ontrack.read ontrack.write"

    # ClientA 看不到写工具；ClientB 看得到
    _, _, list_a = _http(base + "/mcp", "POST", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                        {"Authorization": "Bearer " + tok_a["access_token"]})
    names_a = {t["name"] for t in list_a["result"]["tools"]}
    assert "ontrack_units" in names_a and "ontrack_prepare_action" not in names_a

    _, _, list_b = _http(base + "/mcp", "POST", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                        {"Authorization": "Bearer " + tok_b["access_token"]})
    names_b = {t["name"] for t in list_b["result"]["tools"]}
    assert {"ontrack_units", "ontrack_prepare_action", "execute_student_action"} <= names_b

    # 单客户端吊销立即切断 ClientA，不影响 ClientB
    assert remote.command(SimpleNamespace(action="revoke", all=False, client=cid_a)) == 0
    st_a, _, _ = _http(base + "/mcp", "POST", {"jsonrpc": "2.0", "id": 2, "method": "ping"},
                       {"Authorization": "Bearer " + tok_a["access_token"]})
    st_b, _, _ = _http(base + "/mcp", "POST", {"jsonrpc": "2.0", "id": 2, "method": "ping"},
                       {"Authorization": "Bearer " + tok_b["access_token"]})
    assert st_a == 401 and st_b == 200


# ---------------------------------------------------------------- 2. 反向代理暴露面负向检查


def test_remote_proxy_exposes_no_files_library_doctor_or_secrets(remote_srv):
    base, con = remote_srv
    _, tok = _pair_and_token(base, con)
    auth = {"Authorization": "Bearer " + tok["access_token"]}

    for path in ("/files/", "/library", "/doctor", "/secrets/moodle-cookie", "/../etc/passwd", "/dl/secret"):
        st, _, _ = _http(base + path, headers=auth)
        assert st == 404, path

    st_del, _, _ = _http(base + "/mcp", method="DELETE", headers=auth)
    assert st_del == 405

    st_host, _, _ = _http(base + "/mcp", method="POST", data={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                          headers={**auth, "Host": "attacker.example"})
    assert st_host == 403


# ---------------------------------------------------------------- 3. 确认凭据并发、过期、篡改与预览完整性


def test_service_actions_concurrent_execution_runs_once(tmp_path, monkeypatch):
    monkeypatch.setattr(service_actions, "DATA_DIR", tmp_path / "data")
    ticket = service_actions.prepare("client-1", "gmail.labels", {"account": "me@example.edu", "message_id": "m1"})

    entered = threading.Barrier(2)
    release = threading.Event()
    calls = []
    results = []
    errors = []

    def perform(kind, payload):
        calls.append((kind, payload["message_id"]))
        entered.wait(timeout=5)
        release.wait(timeout=5)
        return {"ok": True}

    def worker(idx):
        try:
            if idx == 1:
                # 等第一个线程先拿锁并进入 executing
                entered.wait(timeout=5)
                release.set()
            res = service_actions.execute("client-1", ticket["action_id"], ticket["review_digest"], True, perform)
            results.append((idx, res))
        except Exception as exc:  # noqa: BLE001
            errors.append((idx, exc))

    t0 = threading.Thread(target=worker, args=(0,))
    t1 = threading.Thread(target=worker, args=(1,))
    t0.start()
    t1.start()
    t0.join(timeout=5)
    t1.join(timeout=5)

    assert not errors
    assert calls == [("gmail.labels", "m1")]
    assert len(results) == 2
    states = {r["state"] for _, r in results}
    assert "done" in states and states <= {"done", "executing"}


def test_send_draft_rejects_draft_mutation_after_preview(tmp_path, monkeypatch):
    import base64
    from email.message import EmailMessage

    monkeypatch.setattr(service_actions, "DATA_DIR", tmp_path / "data")
    msg1 = EmailMessage()
    msg1["To"] = "tutor@example.edu"
    msg1["Cc"] = "cc@example.edu"
    msg1["Bcc"] = "bcc@example.edu"
    msg1["Subject"] = "Draft v1"
    msg1.set_content("Original draft body")
    raw1 = base64.urlsafe_b64encode(msg1.as_bytes()).decode()

    msg2 = EmailMessage()
    msg2["To"] = "tutor@example.edu"
    msg2["Subject"] = "Draft v2 (tampered)"
    msg2.set_content("Modified body")
    raw2 = base64.urlsafe_b64encode(msg2.as_bytes()).decode()

    current_raw = {"val": raw1}
    sent = []

    class FakeGmail:
        def get(self, path, **params):
            if path == "profile":
                return {"emailAddress": "me@student.monash.edu"}
            if path == "drafts/d1":
                return {"id": "d1", "message": {"raw": current_raw["val"]}}
            raise AssertionError(path)

        def send_draft(self, draft_id):
            sent.append(draft_id)
            return {"id": draft_id}

    monkeypatch.setattr(gmail, "Client", FakeGmail)
    prep = student_services.mail_prepare({"operation": "send_draft", "draft_id": "d1"}, {"owner": "local"})
    # 预览包含收件人、Bcc、主题、正文与附件列表
    assert prep["review"]["to"] == "tutor@example.edu"
    assert prep["review"]["cc"] == "cc@example.edu"
    assert prep["review"]["bcc"] == "bcc@example.edu"
    assert prep["review"]["subject"] == "Draft v1"
    assert "Original draft body" in prep["review"]["body"]
    assert prep["review"]["attachments"] == []

    # 发前草稿被修改 -> 拒绝执行，不发送
    current_raw["val"] = raw2
    with pytest.raises(service_actions.Rejected, match="changed after review"):
        student_services.confirm(
            {"action_id": prep["action_id"], "review_digest": prep["review_digest"], "user_confirmed": True},
            {"owner": "local", "scopes": {"gmail.manage"}},
        )
    assert sent == []


def test_attendance_and_ontrack_preview_completeness(tmp_path, monkeypatch):
    monkeypatch.setattr(service_actions, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(attendance, "_load", lambda: {
        "records": [{
            "id": "rec-1",
            "course": "FIT2102",
            "session": "Workshop 01",
            "date": (datetime.now(attendance.TZ) - timedelta(hours=1)).strftime("%Y-%m-%d"),
            "time": (datetime.now(attendance.TZ) - timedelta(hours=1)).strftime("%I:%M%p"),
            "completed": False,
            "entryUrl": attendance.ORIGIN + "/student/entry/123",
        }]
    })
    att_prep = student_services.attendance_call(
        "prepare",
        {"record_id": "rec-1", "code": "ab12c", "actually_attended": True},
        {"owner": "local", "scopes": {"attendance.submit"}},
    )
    assert att_prep["review"]["code"] == "AB12C"
    assert att_prep["review"]["record"]["course"] == "FIT2102"
    assert att_prep["review"]["record"]["session"] == "Workshop 01"

    class FakeOnTrack:
        base_url = "https://ontrack.example.edu"
        session = {"username": "alice"}

    monkeypatch.setattr(ontrack, "OnTrackClient", FakeOnTrack)
    monkeypatch.setattr(ontrack, "project_snapshot", lambda cl, unit: {
        "project": {"id": 42},
        "unit": {"code": "FIT2115"},
        "tasks": [],
    })
    monkeypatch.setattr(ontrack, "select_task", lambda snap, task: (
        {"abbreviation": "1.1P", "name": "Intro", "status": "working_on_it"},
        {"id": 11},
    ))
    ot_prep = student_services.ontrack_call(
        "prepare",
        {"operation": "chat_send", "unit": "FIT2115", "task": "1.1P", "message": "Hi tutor"},
        {"owner": "local", "scopes": {"ontrack.write"}},
    )
    assert ot_prep["review"]["unit_code"] == "FIT2115"
    assert ot_prep["review"]["task"] == "1.1P"
    assert ot_prep["review"]["message"] == "Hi tutor"
    assert ot_prep["review"]["account"] == "alice"


# ---------------------------------------------------------------- 4. doctor 脱敏、隐私文档与只读边界


def test_doctor_scrubs_oauth_json_cookies_and_google_tokens(tmp_path, monkeypatch):
    sample = (
        '{"access_token": "ya29.a0AfH6SM_secret_access", "refresh_token": "1//0gSecretRefresh", '
        '"id_token": "eyJhbGci.eyJzdWI.sig", "client_secret": "GOCSPX-secret123"} '
        "code_verifier=verif_secret_456 Cookie: MoodleSession=abc; refresh_token=rt999"
    )
    scrubbed = doctor.scrub(sample)
    for secret in ("ya29.a0AfH6SM_secret_access", "1//0gSecretRefresh", "eyJhbGci.eyJzdWI.sig",
                   "GOCSPX-secret123", "verif_secret_456", "MoodleSession=abc", "rt999"):
        assert secret not in scrubbed

    # 异常堆栈经过 doctor.run() 也被脱敏
    def crash_google():
        raise RuntimeError('Token error: {"access_token": "ya29.secret_crash"}')
    crash_google.__name__ = "check_google_crash"
    monkeypatch.setattr(doctor, "CHECKS", [crash_google])
    monkeypatch.setattr(doctor, "load_settings", lambda: {})
    rep = doctor.run()
    assert "ya29.secret_crash" not in json.dumps(rep, ensure_ascii=False)

    # 考勤错误被脱敏且不泄露学生个人记录
    monkeypatch.setattr(doctor, "load_settings", lambda: {"attendance_enabled": True})
    monkeypatch.setattr(doctor, "SECRETS_DIR", tmp_path / "secrets")
    monkeypatch.setattr(doctor, "DATA_DIR", tmp_path / "data")
    (tmp_path / "secrets").mkdir(parents=True)
    (tmp_path / "secrets" / "attendance-state.json").write_text("{}", encoding="utf-8")
    (tmp_path / "data" / "attendance").mkdir(parents=True)
    (tmp_path / "data" / "attendance" / "records.json").write_text(json.dumps({
        "last_success": "2026-12-13T00:00:00+00:00",
        "records": [{"id": "r1", "student": "Alice Secret"}],
        "last_error": "HTTP failed Bearer att-secret-tok",
    }), encoding="utf-8")
    from monash_study_kit import attendance_auto
    monkeypatch.setattr(attendance_auto, "lifetime", lambda: {})
    chk = doctor.check_attendance()
    assert "att-secret-tok" not in chk["detail"] and "Alice Secret" not in chk["detail"]


def test_privacy_doc_discloses_ai_client_data_transfer():
    from pathlib import Path
    privacy = (Path(__file__).resolve().parents[1] / "PRIVACY.md").read_text(encoding="utf-8")
    assert "the AI app you connect to your instance" in privacy
    assert "only the results of the queries that app makes on your behalf" in privacy
