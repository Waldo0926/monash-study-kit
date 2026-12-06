"""新版本提示：版本比较、缓存节奏、网络出错不崩、各处提示。"""
import json
import time

from monash_study_kit import __version__, update_check as U


def _on(tmp_path, monkeypatch):
    monkeypatch.delenv("MONASH_KIT_NO_UPDATE_CHECK", raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(U, "CACHE_FILE", tmp_path / "update-check.json")
    monkeypatch.setattr(U, "HOME", tmp_path)


def test_version_comparison():
    assert U.is_newer("0.10.0", "0.9.3") and U.is_newer("1.0.0", "0.99.99")
    assert not U.is_newer("0.2.0", "0.2.0") and not U.is_newer(None, "0.1.0") and not U.is_newer("0.1.9", "0.2.0")
    assert U.parse("0.2.0rc1") == (0, 2, 0)


def test_checks_at_most_daily_and_survives_network_errors(tmp_path, monkeypatch):
    _on(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(U, "fetch_latest", lambda timeout=5: calls.append(1) or "99.0.0")
    assert U.refresh()["latest"] == "99.0.0"
    U.refresh()
    assert len(calls) == 1                                    # 24 小时内不再查
    assert U.available() == "99.0.0" and "monash update" in U.notice()

    def down(timeout=5):
        raise OSError("no network")
    monkeypatch.setattr(U, "fetch_latest", down)
    assert U.refresh(force=True)["latest"] == "99.0.0"        # 没网就沿用上次的结果
    U.clear()
    assert U.available() is None


def test_disabled_by_env_or_setting(tmp_path, monkeypatch):
    _on(tmp_path, monkeypatch)
    (tmp_path / "update-check.json").write_text(json.dumps({"checked_at": time.time(), "latest": "99.0.0"}),
                                                encoding="utf-8")
    assert U.available() == "99.0.0"
    monkeypatch.setenv("CI", "true")
    assert U.available() is None
    monkeypatch.delenv("CI")
    monkeypatch.setattr(U, "load_settings", lambda: {"update_check": False})
    assert U.available() is None


def test_version_regex_matches_the_real_file():
    from pathlib import Path
    src = (Path(U.__file__).parent / "__init__.py").read_text(encoding="utf-8")
    assert U.VERSION_RE.search(src).group(1) == __version__


def test_notice_reaches_study_todo_and_status(tmp_path, monkeypatch):
    from monash_study_kit import mcp_server as M
    _on(tmp_path, monkeypatch)
    (tmp_path / "update-check.json").write_text(json.dumps({"checked_at": time.time(), "latest": "99.0.0"}),
                                                encoding="utf-8")
    init = M.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})["result"]
    assert "99.0.0" in init["instructions"]
    r = M.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "study_todo"}})["result"]
    update = json.loads(r["content"][0]["text"])["update"]
    assert update["version"] == "99.0.0" and update["command"] == "monash update"
    assert r["_meta"]["monash/view"]["update"]["version"] == "99.0.0"      # 面板顶部的横幅


def test_fetch_prefers_pypi_and_falls_back_to_github(monkeypatch):
    import urllib.error
    pages = {U.PYPI_URL: json.dumps({"info": {"version": "2.3.4"}}).encode(),
             U.VERSION_URL: b'__version__ = "2.3.0"\n'}

    def get(url, timeout):
        if isinstance(pages[url], Exception):
            raise pages[url]
        return pages[url]
    monkeypatch.setattr(U, "_get", get)
    assert U.fetch_latest() == "2.3.4"
    pages[U.PYPI_URL] = urllib.error.HTTPError(U.PYPI_URL, 404, "Not Found", {}, None)   # 还没发到 PyPI
    assert U.fetch_latest() == "2.3.0"
    pages[U.PYPI_URL] = b"<html>oops</html>"
    assert U.fetch_latest() == "2.3.0"


def test_malformed_update_cache_never_breaks_cli_notices(tmp_path, monkeypatch):
    _on(tmp_path, monkeypatch)
    for bad in ([], None, 42, {"checked_at": "yesterday", "latest": []}, {"checked_at": float("inf"), "latest": 42}):
        U.CACHE_FILE.write_text(json.dumps(bad), encoding="utf-8")
        assert U.available() is None
        assert U.read_cache().get("checked_at", 0) == 0


def test_update_survives_the_tool_environment_being_replaced(monkeypatch):
    # uv can delete and rebuild the whole environment while `monash update` runs.
    # After that the running process cannot import new modules, so anything the
    # command needs afterwards has to be loaded before the install starts.
    import subprocess
    import sys
    from monash_study_kit import cli

    cleared = []
    monkeypatch.setattr(U, "clear", lambda: cleared.append(True))
    monkeypatch.setattr(cli.os, "name", "posix")
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/" + name)

    def fake_run(cmd, *a, **k):
        import monash_study_kit
        monkeypatch.setitem(sys.modules, "monash_study_kit.update_check", None)
        monkeypatch.delattr(monash_study_kit, "update_check", raising=False)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    assert cli.cmd_update(None) == 0
    assert cleared == [True]


def _cache(tmp_path, **extra):
    (tmp_path / "update-check.json").write_text(json.dumps({"checked_at": time.time(), "latest": "99.0.0", **extra}),
                                                encoding="utf-8")


def test_notice_json_is_cleaned():
    assert U.clean_notice({"version": "not a version", "zh": "x"}) is None
    assert U.clean_notice(["1.0.0"]) is None
    n = U.clean_notice({"version": "2.0.0", "zh": "修好了\x07登录" + "很" * 600, "en": "  ", "important": "yes",
                        "extra": "ignored"})
    assert n["important"] is False and "en" not in n and "extra" not in n
    assert "\x07" not in n["zh"] and len(n["zh"]) == U.NOTE_LIMIT and n["zh"].endswith("…")


def test_notes_only_show_for_the_released_version(tmp_path, monkeypatch):
    _on(tmp_path, monkeypatch)
    _cache(tmp_path, notice={"version": "99.0.0", "zh": "加了后台续期", "en": "Background keepalive", "important": True})
    i = U.info()
    assert i["notes"] == {"zh": "加了后台续期", "en": "Background keepalive"} and i["important"]
    assert "加了后台续期" in U.notice() and "重要更新" in U.notice()
    # 说明写的是还没发到 PyPI 的版本：只提示有新版本，不显示说明
    _cache(tmp_path, notice={"version": "99.1.0", "zh": "还没发布"})
    assert U.info()["notes"] == {} and "还没发布" not in U.notice()


def test_refresh_reads_notice_and_keeps_old_one_when_offline(tmp_path, monkeypatch):
    _on(tmp_path, monkeypatch)
    monkeypatch.setattr(U, "fetch_latest", lambda timeout=5: "99.0.0")
    pages = {U.NOTICE_URL: json.dumps({"version": "99.0.0", "en": "Hello"}).encode()}
    monkeypatch.setattr(U, "_get", lambda url, timeout: pages[url])
    assert U.refresh(force=True)["notice"]["en"] == "Hello"
    pages[U.NOTICE_URL] = b"<html>404</html>"
    assert U.refresh(force=True)["notice"]["en"] == "Hello"


def test_ai_is_told_once_a_day(tmp_path, monkeypatch):
    from monash_study_kit import mcp_server as M
    _on(tmp_path, monkeypatch)
    _cache(tmp_path, notice={"version": "99.0.0", "zh": "加了后台续期"})
    texts = []
    for i in range(2):
        r = M.handle({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": "get_monash_status"}})
        texts.append([c["text"] for c in r["result"]["content"]])
    assert len(texts[0]) == 2 and "加了后台续期" in texts[0][1] and "monash update" in texts[0][1]
    assert len(texts[1]) == 1
    assert U.read_cache()["notice"]["zh"] == "加了后台续期"       # 记“已经说过”不会弄丢说明


def test_system_notification_once_per_version(tmp_path, monkeypatch):
    from monash_study_kit import keepalive_service as K
    _on(tmp_path, monkeypatch)
    monkeypatch.setattr(K, "LOG_FILE", tmp_path / "keepalive.log")
    monkeypatch.setattr(K, "system_lang", lambda: "zh")
    _cache(tmp_path, notice={"version": "99.0.0", "zh": "加了后台续期", "en": "Keepalive"})
    sent = []
    send = lambda title, body: sent.append((title, body)) or True  # noqa: E731
    assert K.check_update(send) is True and K.check_update(send) is False
    assert sent == [("Monash 学习助手：有新版本 99.0.0", "加了后台续期\n在终端运行 monash update 更新")]
    monkeypatch.setattr(U, "load_settings", lambda: {"update_check": False})
    _cache(tmp_path, latest="99.0.1")
    assert K.check_update(send) is False and len(sent) == 1


def test_notification_commands_pass_text_safely(monkeypatch):
    from monash_study_kit import keepalive_service as K
    calls = []
    def run(args, **kw):
        calls.append((args, kw))
        return type("R", (), {"returncode": 0})()
    monkeypatch.setattr(K, "_platform", lambda: "mac")
    assert K.notify('标题 "x"', "正文'; rm -rf ~", run=run)
    assert calls[-1][0][-2:] == ['标题 "x"', "正文'; rm -rf ~"]          # 通过 argv 传，不拼进脚本
    monkeypatch.setattr(K, "_platform", lambda: "windows")
    assert K.notify("t", "b<&>", run=run)
    assert calls[-1][1]["env"]["MSK_BODY"] == "b<&>" and "b<&>" not in " ".join(calls[-1][0])
    monkeypatch.setattr(K, "_platform", lambda: "other")
    assert K.notify("t", "b", run=run) is False


def test_repo_notice_json_is_valid():
    from pathlib import Path
    path = Path(U.__file__).resolve().parents[2] / "notice.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    n = U.clean_notice(data)
    assert n and set(data) <= {"version", "zh", "en", "important"}
    assert not U.is_newer(n["version"])                     # 不能写还没发的版本号
    assert n.get("zh") and n.get("en") and len(data["zh"]) <= U.NOTE_LIMIT and len(data["en"]) <= U.NOTE_LIMIT
