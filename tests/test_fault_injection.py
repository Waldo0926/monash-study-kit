"""Fault-injection tests for Moodle/Ed/OnTrack HTTP clients and MCP JSON-RPC dispatch."""
from __future__ import annotations

import json
import sqlite3
from email.message import Message

import pytest

from monash_study_kit import edlib, mcp_server as M, moodlelib as ML


def test_moodle_http_faults_bound_retries_and_never_fake_auth_error(monkeypatch) -> None:
    client = ML.MoodleClient(jar={"MoodleSession": "synthetic"}, persist=False)
    waits: list[float] = []
    monkeypatch.setattr(ML.time, "sleep", waits.append)

    # 3 consecutive ConnectionResetError -> bounded to 3 attempts and re-raises OSError, not MoodleAuthError.
    calls = 0

    def reset_once(*args, **kwargs):
        nonlocal calls
        calls += 1
        raise ConnectionResetError("connection reset by peer")

    monkeypatch.setattr(client, "_request_once", reset_once)
    with pytest.raises(ConnectionResetError):
        client._request("https://learning.monash.edu/my/courses.php")
    assert calls == 3
    assert waits == [1, 2]

    # 429 with HTTP Retry-After -> sleeps bounded wait and succeeds on retry.
    waits.clear()
    headers = Message()
    headers["Retry-After"] = "3"
    seq = iter(
        [
            ML.Response(429, "https://learning.monash.edu/my/", headers, b"rate limited"),
            ML.Response(200, "https://learning.monash.edu/my/", Message(), b'{"ok":true}'),
        ]
    )
    monkeypatch.setattr(client, "_request_once", lambda *a, **k: next(seq))
    resp = client._request("https://learning.monash.edu/my/courses.php")
    assert resp.status == 200 and waits == [3]


def test_moodle_corrupt_json_raises_moodle_error_not_auth_error(monkeypatch) -> None:
    client = ML.MoodleClient(jar={"MoodleSession": "synthetic"}, persist=False)
    client._sesskey = "synthetic"
    monkeypatch.setattr(
        client,
        "_request",
        lambda *a, **k: ML.Response(200, "", {}, b"{truncated ajax"),
    )
    with pytest.raises(ML.MoodleError):
        client.call("core_session_time_remaining")


def test_ed_retry_delay_handles_malformed_and_http_date_headers() -> None:
    assert edlib.retry_delay("5", 0) == 5
    assert edlib.retry_delay("not-a-number", 1) >= 1
    assert edlib.retry_delay("Wed, 21 Oct 2015 07:28:00 GMT", 0) >= 1


def test_mcp_handle_rejects_malformed_requests_and_isolates_db_or_disk_faults(monkeypatch) -> None:
    # Batch / non-dict JSON-RPC payload
    bad_batch = M.handle([{"jsonrpc": "2.0", "id": 1}])  # type: ignore[arg-type]
    assert bad_batch is not None and bad_batch["error"]["code"] == -32600

    # Invalid params type
    bad_params = M.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": "oops"})
    assert bad_params is not None and bad_params["error"]["code"] == -32602

    # Unknown method
    unknown_method = M.handle({"jsonrpc": "2.0", "id": 3, "method": "nope/method", "params": {}})
    assert unknown_method is not None and unknown_method["error"]["code"] == -32601

    # Tool raising sqlite3.OperationalError("database is locked") or OSError(ENOSPC)
    def locked_tool(_args):
        raise sqlite3.OperationalError("database is locked")

    def full_disk_tool(_args):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(M, "available_tools", lambda: {"locked": (locked_tool, True), "disk": (full_disk_tool, True)})
    for idx, name in ((4, "locked"), (5, "disk")):
        reply = M.handle(
            {"jsonrpc": "2.0", "id": idx, "method": "tools/call", "params": {"name": name, "arguments": {}}}
        )
        assert reply is not None
        assert reply["result"]["isError"] is True
        text = reply["result"]["content"][0]["text"]
        assert "出错了" in text
        assert "MoodleSession" not in json.dumps(reply)
