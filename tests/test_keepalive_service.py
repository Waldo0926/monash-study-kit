"""后台续期：一轮续期的结果、系统定时任务的定义、装和卸。不会真的装进这台电脑（真装的那两个只在 CI 的 macOS / Windows 上跑）。"""
import plistlib
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from monash_study_kit import jobs, keepalive_service as K, session_recovery
from monash_study_kit.moodlelib import MoodleAuthError

NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
CMD = [r"C:\Users\Student A\AppData\Roaming\uv\tools\monash-study-kit\Scripts\pythonw.exe",
       "-m", "monash_study_kit.keepalive_service"]


@pytest.fixture
def status(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "STATUS_FILE", tmp_path / "status.json")
    monkeypatch.setattr(K, "LOG_FILE", tmp_path / "keepalive.log")
    monkeypatch.setattr(K, "load_settings", lambda: {})
    return tmp_path


def test_run_once_renews(status, monkeypatch):
    monkeypatch.setattr(jobs, "keepalive", lambda: 14000)
    r = K.run_once()
    assert r["result"] == "renewed" and r["time_remaining"] == 14000
    assert jobs.read_status()["keepalive_service"]["result"] == "renewed"
    assert "renewed" in (status / "keepalive.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("state, result", [("valid", "relogged"), ("needs_login", "needs_login")])
def test_run_once_relogs_quietly_when_expired(status, monkeypatch, state, result):
    monkeypatch.setattr(jobs, "keepalive", lambda: (_ for _ in ()).throw(MoodleAuthError("expired")))
    monkeypatch.setattr(session_recovery, "recover_now", lambda log: state)
    assert K.run_once()["result"] == result


def test_run_once_respects_materials_only_and_auto_relogin(status, monkeypatch):
    called = []
    monkeypatch.setattr(jobs, "keepalive", lambda: called.append(1))
    monkeypatch.setattr(K, "load_settings", lambda: {"materials_only": True})
    assert K.run_once()["result"] == "skipped" and not called
    monkeypatch.setattr(jobs, "keepalive", lambda: (_ for _ in ()).throw(MoodleAuthError("expired")))
    monkeypatch.setattr(session_recovery, "recover_now", lambda log: called.append("relogin"))
    monkeypatch.setattr(K, "load_settings", lambda: {"auto_relogin": False})
    assert K.run_once()["result"] == "expired" and "relogin" not in called


def test_network_error_keeps_no_details(status, monkeypatch):
    monkeypatch.setattr(jobs, "keepalive", lambda: (_ for _ in ()).throw(OSError("cookie=secret")))
    r = K.run_once()
    assert r == {**r, "result": "network_error", "detail": "OSError"}
    assert "secret" not in (status / "keepalive.log").read_text(encoding="utf-8")


def test_log_stays_small(status):
    for i in range(3000):
        K._log(f"2026-12-06T00:00:00+00:00 renewed {i:05d}")
    text = (status / "keepalive.log").read_text(encoding="utf-8")
    assert len(text) <= K.LOG_LIMIT + 200 and text.endswith("renewed 02999\n")


def test_plist_is_valid_and_runs_every_interval():
    data = plistlib.loads(K.build_plist(["/Users/a&b/monash", "keepalive", "run"], 20).encode())
    assert data["Label"] == K.LABEL and data["StartInterval"] == 1200 and data["RunAtLoad"] is True
    assert data["ProgramArguments"] == ["/Users/a&b/monash", "keepalive", "run"]


def test_task_xml_runs_on_battery_and_quotes_paths():
    root = ET.fromstring(K.build_task_xml(CMD, 20, datetime(2026, 12, 6, 21, 30)).split("\n", 1)[1])
    settings = root.find("t:Settings", NS)
    assert settings.find("t:DisallowStartIfOnBatteries", NS).text == "false"
    assert settings.find("t:StopIfGoingOnBatteries", NS).text == "false"
    assert settings.find("t:StartWhenAvailable", NS).text == "true"
    assert root.find("t:Triggers/t:TimeTrigger/t:Repetition/t:Interval", NS).text == "PT20M"
    assert root.find("t:Actions/t:Exec/t:Command", NS).text == CMD[0]
    assert root.find("t:Actions/t:Exec/t:Arguments", NS).text == "-m monash_study_kit.keepalive_service"


def test_install_and_uninstall_on_mac(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "_platform", lambda: "mac")
    monkeypatch.setattr(K, "_uid", lambda: 501)
    monkeypatch.setattr(K, "load_settings", lambda: {"keepalive_minutes": 20})
    monkeypatch.setattr(K, "is_default_profile", lambda: True)
    monkeypatch.delenv("MONASH_KIT_HOME")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    calls = []
    run = lambda args, **kw: calls.append(args) or SimpleNamespace(returncode=0)  # noqa: E731
    r = K.install(run=run)
    plist = tmp_path / "Library" / "LaunchAgents" / f"{K.LABEL}.plist"
    assert r["where"] == str(plist) and plistlib.loads(plist.read_bytes())["StartInterval"] == 1200
    assert ["launchctl", "bootstrap", "gui/501", str(plist)] in calls
    assert K.installed() and K.uninstall(run=run) and not plist.exists()
    assert ["launchctl", "bootout", f"gui/501/{K.LABEL}"] in calls
    assert K.uninstall(run=run) is False


def test_install_on_windows_uses_xml_and_cleans_up(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "_platform", lambda: "windows")
    monkeypatch.setattr(K, "load_settings", lambda: {})
    monkeypatch.setattr(K, "is_default_profile", lambda: True)
    monkeypatch.setattr(jobs, "STATUS_FILE", tmp_path / "status.json")
    monkeypatch.delenv("MONASH_KIT_HOME")
    seen = {}
    def run(args, **kw):
        if "/XML" in args:
            seen["xml"] = Path(args[args.index("/XML") + 1]).read_text(encoding="utf-16")
            seen["args"] = args
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
    r = K.install(minutes=30, run=run)
    assert r["minutes"] == 30 and seen["args"][:4] == ["schtasks", "/Create", "/TN", K.TASK_NAME]
    assert "<Interval>PT30M</Interval>" in seen["xml"]
    assert not list(tmp_path.glob("*.xml"))


def test_install_refuses_test_homes_and_named_profiles(monkeypatch):
    monkeypatch.setattr(K, "_platform", lambda: "mac")
    monkeypatch.setattr(K, "load_settings", lambda: {})
    with pytest.raises(ValueError, match="MONASH_KIT_HOME"):
        K.install(run=lambda *a, **k: pytest.fail("should not run"))
    monkeypatch.delenv("MONASH_KIT_HOME")
    monkeypatch.setattr(K, "is_default_profile", lambda: False)
    with pytest.raises(ValueError, match="profile"):
        K.install(run=lambda *a, **k: pytest.fail("should not run"))


def test_other_systems_get_a_cron_line(monkeypatch):
    monkeypatch.setattr(K, "_platform", lambda: "other")
    with pytest.raises(ValueError, match=r"\*/20 \* \* \* \*"):
        K.install()
    assert K.installed() is False and K.uninstall() is False


@pytest.mark.skipif(sys.platform != "darwin" or not shutil.which("plutil"), reason="plutil 只有 macOS 有")
def test_plist_passes_plutil(tmp_path):
    path = tmp_path / "k.plist"
    path.write_text(K.build_plist(K.command(), 20), encoding="utf-8")
    assert subprocess.run(["plutil", "-lint", str(path)], capture_output=True).returncode == 0


@pytest.mark.skipif(sys.platform != "win32", reason="任务计划程序只有 Windows 有")
def test_task_xml_is_accepted_by_task_scheduler(tmp_path):
    # 真的注册一次（名字带进程号，跑完马上删），确认这份 XML 任务计划程序认
    name = f"monash-study-kit-test-{__import__('os').getpid()}"
    path = tmp_path / "task.xml"
    path.write_text(K.build_task_xml(K.command(), 20), encoding="utf-16")
    r = subprocess.run(["schtasks", "/Create", "/TN", name, "/XML", str(path), "/F"], capture_output=True)
    try:
        assert r.returncode == 0, K._decode(r.stderr or r.stdout)
        q = subprocess.run(["schtasks", "/Query", "/TN", name, "/XML"], capture_output=True)
        assert q.returncode == 0 and b"PT20M" in q.stdout.replace(b"\x00", b"")
    finally:
        subprocess.run(["schtasks", "/Delete", "/TN", name, "/F"], capture_output=True)
