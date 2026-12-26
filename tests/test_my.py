"""我的 Monash。课、教室和分数全是编的，不连真实网站。"""
import json
import re
from datetime import datetime, timedelta, timezone

import pytest

from monash_study_kit import campus, cli, my, remote, student_tools
from monash_study_kit import mcp_server as M, widgets as W
from monash_study_kit.moodlelib import MoodleAuthError, MoodleClient, MoodleError

URL = "https://learning.monash.edu/mod/{}/view.php?id={}"


def ahead(days, hours=0):
    return (datetime.now(timezone.utc) + timedelta(days=days, hours=hours)).isoformat(timespec="minutes")


def unit(code, mark, grade, state="final", credit=6, year="2026"):
    return {"year": year, "code": code, "title": "TITLE", "period": "1", "credit_points": credit, "mark": mark, "grade": grade, "state": state}


WES = {"units": [unit("FIT1045", 40, "N", year="2025"), unit("FIT1045", 85, "HD"), unit("FIT1047", 75, "D"), unit("MPU3113", 60, "C"),
                 unit("FIT1051", None, "SFR"), unit("FIT1008", None, None, "in_progress")],
       "averages": [{"course": "BACHELOR", "gpa": 3.5, "wam": 80.0}], "synced_at": "2026-12-26T00:00:00+00:00"}
ALLOCATE = {"units": [], "years": {}, "missing": [2026], "waiting": [{"code": "FIT1008", "type": "Seminar", "open": False}], "synced_at": "2026-12-26T00:00:00+00:00",
            "sessions": [{"code": c, "type": "Applied", "name": "X", "group": "1", "start": ahead(d), "end": ahead(d, 2), "place": ["Room 1"], "staff": []}
                         for c, d in (("FIT1008", -30), ("FIT1008", 2), ("FIT1051", 20), ("FIT1008", 400))]}
DUE = [{"course": "FIT1008", "activity": "Quiz 1", "name": "Quiz 1 closes", "kind": "closes", "due": ahead(3), "url": URL.format("quiz", 5)},
       {"course": "FIT1008", "activity": "Quiz 2", "name": "Quiz 2 opens", "kind": "opens", "due": ahead(4), "url": URL.format("quiz", 6)},
       {"course": "FIT1008", "activity": "", "name": "Essay", "kind": "due", "due": ahead(5), "url": URL.format("assign", 7)}]
ASSIGNED = [{"course": "FIT1008", "name": "Essay", "due": ahead(5), "submitted": True, "grade": None, "url": URL.format("assign", 7)},
            {"course": "FIT1008", "name": "Paper test", "due": ahead(-9), "submitted": False, "grade": "8", "url": URL.format("assign", 8)},
            {"course": "FIT1008", "name": "Report </script>", "due": ahead(1), "submitted": False, "grade": None, "url": URL.format("assign", 9)},
            {"course": "FIT1008", "name": "No date", "due": None, "submitted": False, "grade": None, "url": None}]


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(campus, "CACHE", tmp_path / "campus")
    monkeypatch.setattr(campus, "save_settings", lambda s: None)
    (tmp_path / "campus").mkdir()
    (tmp_path / "campus" / "wes.json").write_text(json.dumps(WES), encoding="utf-8")
    (tmp_path / "campus" / "allocate.json").write_text(json.dumps(ALLOCATE), encoding="utf-8")
    monkeypatch.setattr(M, "_client_or_none", lambda: object())
    monkeypatch.setattr(M, "_tracked_or_current", lambda: [{"id": 1, "fullname": "FIT1008 Intro", "shortname": "FIT1008"}])
    monkeypatch.setattr(M, "load_settings", lambda: {"wes_enabled": True, "allocate_enabled": True})
    monkeypatch.setattr(my.F, "due", lambda *a, **k: DUE)
    monkeypatch.setattr(my.F, "assignments", lambda *a: ASSIGNED)
    monkeypatch.setattr(my.F, "grades", lambda *a, **k: [{"item": "Essay", "grade": "8.00", "feedback": "private words"}])
    return tmp_path


def view_of(name, arguments=None):
    return M.call_tool(name, arguments or {})["_meta"][W.VIEW_KEY]


def test_cgpa_uses_the_last_attempt_and_leaves_mpu_out():
    assert campus.cgpa(WES) == {"value": 3.835, "exact": True}
    assert campus.cgpa({**WES, "averages": [{"course": "B", "gpa": 3.2, "wam": 80.0}]})["exact"] is False
    assert campus.cgpa({"units": [unit("FIT1008", None, None, "in_progress")], "averages": []}) is None
    # 只有分数没有等级时按分数段，四舍五入和学校一样
    assert campus.cgpa({"units": [unit("FIT1008", 79.5, None)], "averages": []})["value"] == 4.0


def test_no_cgpa_in_australia(monkeypatch):
    monkeypatch.setattr(campus, "page_timezone", lambda: "Australia/Melbourne")
    assert campus.cgpa(WES) is None


def test_calendar_and_assignment_list_become_one():
    got = my.merge(my.from_due(DUE), my.from_assignments(ASSIGNED))
    assert [(t["name"], t["state"], t["exam"]) for t in got] == [
        ("Paper test", "graded", True), ("Report </script>", "open", False), ("Quiz 1", None, True), ("Essay", "sent", False)]


def test_overview_panel_has_every_part(home):
    view = view_of(my.TOOL_NAME)
    assert view["kind"] == "school" and view["overview"] and view["moodle_state"] == "ok" and view["moodle_lost"] == []
    assert [s["code"] for s in view["sessions"]] == ["FIT1008", "FIT1051"]
    assert view["cgpa"]["value"] == 3.835 and len(view["tasks"]) == 4
    assert view["marks"] == [{"code": "FIT1008", "items": [{"name": "Essay", "grade": "8.00"}]}]


def test_missing_parts_are_said_and_the_rest_stays(home, monkeypatch):
    campus.forget("wes")
    monkeypatch.setattr(my.F, "assignments", lambda *a: (_ for _ in ()).throw(MoodleError("down")))
    view = view_of(my.TOOL_NAME)
    assert "units" not in view and view["sessions"] and [t["name"] for t in view["tasks"]] == ["Quiz 1", "Essay"]
    # 作业没读到不影响分数，写明是哪门课少了哪一项
    assert view["moodle_lost"] == [{"code": "FIT1008", "parts": ["work"]}] and view["marks"]
    notes = my._run({})["notes"]
    assert any("monash wes sync" in n for n in notes) and "FIT1008 的作业没有读到，等一下再试" in notes


def test_hidden_marks_are_not_a_failure(home, monkeypatch):
    class Page:
        status = 404

        def __init__(self, body):
            self.body = body

        def text(self):
            return self.body

    client = MoodleClient.__new__(MoodleClient)
    monkeypatch.setattr(M, "_client_or_none", lambda: client)
    monkeypatch.setattr(my.F, "grades", lambda c, *a, **k: c.html("/grade/report/user/index.php"))
    for body, lost in (('<div class="errorbox">hidden</div>', []), ("not found", [{"code": "FIT1008", "parts": ["marks"]}])):
        monkeypatch.setattr(client, "get", lambda url, body=body: Page(body))
        assert view_of(my.TOOL_NAME)["moodle_lost"] == lost


def test_says_why_moodle_is_missing(home, monkeypatch):
    def fail(error):
        def run(*a, **k):
            raise error
        return run
    for error, state in ((MoodleAuthError("x"), "expired"), (MoodleError("down"), "offline")):
        monkeypatch.setattr(M, "_tracked_or_current", fail(error))
        assert view_of(my.TOOL_NAME)["moodle_state"] == state
    monkeypatch.setattr(M, "_client_or_none", lambda: None)
    assert view_of(my.TOOL_NAME)["moodle_state"] == "signed_out"
    assert any("monash login" in n for n in my._run({})["notes"])


def test_missing_year_goes_to_the_panel(home):
    view = view_of("get_class_timetable")
    assert view["missed_years"] == [{"year": 2026, "kept": False}] and view["one_year_only"] is False


def test_expired_moodle_login_still_shows_classes(home, monkeypatch):
    def expired(*a, **k):
        raise MoodleAuthError("expired")
    monkeypatch.setattr(M, "_tracked_or_current", expired)
    monkeypatch.setattr(my.F, "due", expired)
    view = view_of(my.TOOL_NAME)
    assert view["moodle_at"] is None and view["tasks"] == [] and view["sessions"] and view["units"]


def test_single_tools_only_show_their_part(home, monkeypatch):
    parts = {"sessions", "units", "tasks", "marks"}
    assert parts & set(view_of("get_class_timetable")) == {"sessions"}
    assert {s["code"] for s in view_of("get_class_timetable", {"course": "fit1051"})["sessions"]} == {"FIT1051"}
    assert parts & set(view_of("get_academic_record")) == {"units"}
    for name, rows, part in (("list_moodle_due", DUE, "tasks"), ("list_moodle_assignments", ASSIGNED, "tasks"),
                             ("get_moodle_grades", [{"course": "FIT1008", "course_id": 1, "grade": "8"}], "marks")):
        monkeypatch.setitem(M.TOOLS, name, (lambda a, rows=rows: rows, "", {}))
        result = M.call_tool(name, {})
        assert parts & set(result["_meta"][W.VIEW_KEY]) == {part}
        assert json.loads(result["content"][0]["text"]) == rows
    # 看单份作业返回的是正文，没有面板
    monkeypatch.setitem(M.TOOLS, "list_moodle_assignments", (lambda a: "text", "", {}))
    assert "_meta" not in M.call_tool("list_moodle_assignments", {"assignment_id": 7})


def test_listed_after_a_sync_and_never_remote(home):
    assert my.TOOL_NAME not in student_tools.tools({})
    assert my.TOOL_NAME not in student_tools.tools({"wes_enabled": True, "materials_only": True})
    assert my.TOOL_NAME in {t["name"] for t in M.tool_list()}
    scopes = frozenset(remote.SCOPES)
    listed = remote.handle_remote({"id": 1, "method": "tools/list"}, scopes, "c")["result"]["tools"]
    assert my.TOOL_NAME not in {t["name"] for t in listed}
    assert "error" in remote.handle_remote({"id": 1, "method": "tools/call", "params": {"name": my.TOOL_NAME, "arguments": {}}}, scopes, "c")


def test_zone_name(monkeypatch):
    monkeypatch.setattr(my, "page_timezone", lambda: timezone(timedelta(hours=8)))
    assert my.zone_name() == "Etc/GMT-8"


def test_page_holds_the_data_safely_and_forget_removes_it(home, capsys):
    args = cli.build_parser().parse_args(["my", "--no-open"])
    args.fn(args)
    assert "my-monash.html" in capsys.readouterr().out
    html = campus.page_file().read_text(encoding="utf-8")
    blob = re.search(r'id="view-data">(.*?)</script>', html, re.S).group(1)
    assert "<" not in blob and "Report </script>" in [t["name"] for t in json.loads(blob)["tasks"]]
    assert "private words" not in html
    campus.forget("wes")
    assert not campus.page_file().exists()
