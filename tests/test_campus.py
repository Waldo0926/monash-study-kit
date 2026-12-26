"""Allocate+ 和 WES。名字、教室和分数全是编的，不连真实网站。"""
import json
from datetime import datetime, timezone

import pytest

from monash_study_kit import campus, cli, remote, student_tools
from monash_study_kit import mcp_server as M
from monash_study_kit.browser_login import LoginFailed

RAW = {
    "units": [{"code": "FIT1008", "name": "INTRO", "semester": "S1-01", "year": "2027", "campus": "MALAYSIA"}],
    "waiting": [{"code": "FIT1008", "type": "Seminar", "open": False}],
    "classes": [{"code": "FIT1008", "type": "Applied", "name": "INTRO", "group": "02", "dates": ["10/03/2027", "03/03/2027", "bad"], "start": "12:00",
                 "minutes": 120, "zone": "Asia/Kuala_Lumpur",
                 "places": [{"name": "Room 1", "dates": ["03/03/2027"]}, {"name": "Room 2", "dates": ["10/03/2027"]}],
                 "staff": [{"name": "Dr A", "dates": []}, {"name": "Ms B", "dates": ["10/03/2027"]}]}],
}
HEAD = {"head": True, "cells": ["Year", "Unit code", "Unit title", "Teaching period", "Credit points", "Mark", "Grade"]}


def row(*cells):
    return {"head": False, "cells": list(cells)}


RESULTS = {"tables": [
    [row("menu")],
    [HEAD, row("2026", "FIT1045", "ALGORITHMS", "1", "6", "61", "C"), row("2027", "FIT1008", "INTRO", "1", "6", "INCOMPLETE"),
     row("", "FIT1047", "SYSTEMS", "N/A", "6", "EXEMPTED"), row("2026", "FIT1051", "JAVA", "2", "6", "", "SFR"), row("UNIT LEVEL", "12", "", "")],
    [{"head": True, "cells": ["Course", "GPA", "WAM"]}, row("BACHELOR", "2.500", "61.000"), row("For an example")],
]}


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    settings = {}
    monkeypatch.setattr(campus, "CACHE", tmp_path / "campus")
    monkeypatch.setattr(campus, "save_settings", settings.update)
    return settings


def save(monkeypatch, system, raw):
    monkeypatch.setattr(campus, "_read", lambda *a: raw)
    return campus.sync(system, log=lambda m: None)


def test_sessions_follow_the_date():
    first, second = campus.parse_allocate(RAW)["sessions"]
    assert first["start"] == "2027-03-03T12:00+08:00" and first["end"] == "2027-03-03T14:00+08:00"
    assert (first["place"], first["staff"]) == (["Room 1"], ["Dr A"])
    assert (second["place"], second["staff"]) == (["Room 2"], ["Dr A", "Ms B"])


def test_record_rows():
    got = campus.parse_wes(RESULTS)
    assert [(u["code"], u["mark"], u["grade"], u["state"]) for u in got["units"]] == [
        ("FIT1045", 61, "C", "final"), ("FIT1008", None, None, "in_progress"), ("FIT1047", None, None, "exempted"), ("FIT1051", None, "SFR", "final")]
    assert got["averages"] == [{"course": "BACHELOR", "gpa": 2.5, "wam": 61.0}]


def test_unknown_page_is_an_error_and_keeps_the_old_copy(monkeypatch):
    save(monkeypatch, "wes", RESULTS)
    with pytest.raises(campus.CampusError):
        save(monkeypatch, "wes", {"tables": [[row("maintenance")]]})
    assert campus.record()["units"]


@pytest.mark.parametrize("system,url,title,ok", [
    ("allocate", "https://my-timetable.monash.edu/odd-student/dashboard.htm", "", True),
    ("allocate", "https://my-timetable.monash.edu/", "", False),
    ("allocate", "https://my-timetable.monash.edu.evil.com/odd-student/", "", False),
    ("allocate", "https://my-timetable.monash.edu@evil.com/odd-student/", "", False),
    ("wes", "https://my.monash.edu/wes/exam/results/", "Web Enrolment System", True),
    ("wes", "https://my.monash.edu/wes/exam/results/", "my.monash, the Monash University portal: Login", False),
    ("wes", "http://my.monash.edu/wes/", "Web Enrolment System", False),
    ("wes", "https://monashuni.okta.com/wes/", "Web Enrolment System", False),
])
def test_only_reads_after_login(system, url, title, ok):
    assert campus.ready(system, url, title) is ok


def test_year_decides_the_site():
    assert "/even-student/" in campus.allocate_home(datetime(2026, 11, 30))
    assert "/odd-student/" in campus.allocate_home(datetime(2026, 12, 1))


def test_scripts_only_read():
    for script in (campus.ALLOCATE_JS, campus.WES_JS):
        assert "method" not in script and "enrolment_form" not in script and ".click" not in script and ".submit" not in script


def test_timetable_window(monkeypatch):
    save(monkeypatch, "allocate", RAW)
    now = datetime(2027, 3, 1, tzinfo=timezone.utc)
    assert len(campus.timetable(7, now=now)["sessions"]) == 1
    assert len(campus.timetable(30, "fit1008", now=now)["sessions"]) == 2
    assert campus.timetable(7, "FIT9999", now=now)["next"] is None
    # 正在上的课还算
    assert campus.timetable(1, now=datetime(2027, 3, 3, 5, tzinfo=timezone.utc))["sessions"]


class FakeCDP:
    def __init__(self, pages, value):
        self.pages, self.value, self.calls = pages, value, []

    def call(self, method, params=None, timeout=15, *, session_id=None):
        self.calls.append(method)
        if method == "Target.getTargets":
            return {"targetInfos": self.pages.pop(0) if len(self.pages) > 1 else self.pages[0]}
        if method == "Target.attachToTarget":
            return {"sessionId": "s"}
        if method == "Runtime.evaluate":
            return {"result": {"value": self.value}}
        return {}


def fake_browser(monkeypatch, pages, value=RAW):
    made = []

    class Fake:
        def __init__(self, url, headless=False):
            self.cdp, self.closed = FakeCDP(pages, value), False
            made.append(self)

        def close(self):
            self.closed = True
    monkeypatch.setattr("monash_study_kit.browser_login.Browser", Fake)
    monkeypatch.setattr(campus.time, "sleep", lambda s: None)
    return made


def page(url):
    return [{"type": "page", "targetId": "t", "url": url, "title": ""}]


def test_nothing_runs_on_the_login_page(monkeypatch):
    made = fake_browser(monkeypatch, [page("https://monashuni.okta.com/login"), page("https://monashuni.okta.com/login"),
                                      page("https://my-timetable.monash.edu/odd-student/")])
    assert campus._read("allocate", True, 5, lambda m: None) == RAW
    calls = made[0].cdp.calls
    assert calls.index("Target.attachToTarget") > 2 and calls.count("Runtime.evaluate") == 1 and made[0].closed


def test_closed_window_and_expired_login(monkeypatch):
    made = fake_browser(monkeypatch, [[]])
    with pytest.raises(LoginFailed):
        campus._read("allocate", True, 5, lambda m: None)
    assert made[0].closed
    fake_browser(monkeypatch, [page("https://monashuni.okta.com/login")])
    with pytest.raises(LoginFailed):
        campus._read("allocate", False, 0.05, lambda m: None)


def test_materials_only_refuses(monkeypatch):
    monkeypatch.setattr(campus, "load_settings", lambda: {"materials_only": True})
    with pytest.raises(campus.CampusError):
        campus.sync("wes")
    assert not set(student_tools.tools({"materials_only": True, "wes_enabled": True, "allocate_enabled": True})) & set(campus.TOOL_NAMES)


def test_local_tools_need_a_sync_and_remote_is_refused(monkeypatch, clean):
    assert not set(student_tools.tools({})) & set(campus.TOOL_NAMES)
    save(monkeypatch, "wes", RESULTS)
    assert clean == {"wes_enabled": True}
    monkeypatch.setattr(M, "load_settings", lambda: {"wes_enabled": True, "allocate_enabled": True})
    assert set(campus.TOOL_NAMES) <= {t["name"] for t in M.tool_list()}
    scopes = frozenset(remote.SCOPES)
    listed = remote.handle_remote({"id": 1, "method": "tools/list"}, scopes, "c")["result"]["tools"]
    assert not {t["name"] for t in listed} & set(campus.TOOL_NAMES)
    for name in campus.TOOL_NAMES:
        reply = remote.handle_remote({"id": 1, "method": "tools/call", "params": {"name": name, "arguments": {}}}, scopes, "c")
        assert "error" in reply


def test_cli(monkeypatch, capsys):
    ap = cli.build_parser()
    run = lambda *a: (lambda args: args.fn(args))(ap.parse_args(list(a)))  # noqa: E731
    with pytest.raises(SystemExit) as e:
        run("wes", "show")
    assert "monash wes sync" in str(e.value)
    save(monkeypatch, "wes", RESULTS)
    save(monkeypatch, "allocate", RAW)
    capsys.readouterr()
    run("wes", "show", "--json")
    assert json.loads(capsys.readouterr().out)["averages"][0]["wam"] == 61.0
    run("wes", "show", "--text")
    out = capsys.readouterr().out
    assert "还没出分" in out and "免修" in out and "SFR" in out
    run("allocate", "show", "--text", "--days", "200")
    out = capsys.readouterr().out
    assert "FIT1008" in out and "还没开放选班" in out
    run("wes", "forget")
    with pytest.raises(campus.CampusError):
        campus.record()
