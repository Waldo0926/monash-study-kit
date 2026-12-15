"""Stateful property-based verification of durable confirmation tickets (service_actions.py).

Proves at-most-once execution, fail-closed confirmation, owner & payload-digest
binding, expiry enforcement, and terminal-state absorption across arbitrary sequences
of interleaved transitions against real SQLite transactions.
"""
from __future__ import annotations

import itertools
import tempfile
from pathlib import Path

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, rule

from monash_study_kit import service_actions as SA

OWNERS = ("local-cli", "client-a", "client-b")
KINDS = ("gmail_send", "ontrack_set", "attendance_submit")
CONFIRM_BAD = (False, None, 0, 1, "true", "yes", [])


class FakeClock:
    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


class ActionStateMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_data = SA.DATA_DIR
        self._orig_time = SA.time.time
        self.clock = FakeClock()
        SA.DATA_DIR = Path(self._tmp.name)
        SA.time.time = self.clock

        self.seq = itertools.count(1)
        self.tickets: dict[str, dict] = {}
        self.exec_counts: dict[str, int] = {}

    def teardown(self) -> None:
        SA.DATA_DIR = self._orig_data
        SA.time.time = self._orig_time
        self._tmp.cleanup()

    @initialize()
    def seed_first_ticket(self) -> None:
        self.prepare_ticket(owner="local-cli", kind="gmail_send", payload_tag=1)

    @rule(
        owner=st.sampled_from(OWNERS),
        kind=st.sampled_from(KINDS),
        payload_tag=st.integers(min_value=1, max_value=9999),
    )
    def prepare_ticket(self, owner: str, kind: str, payload_tag: int) -> None:
        n = next(self.seq)
        payload = {"to": f"user{n}@monash.invalid", "seq": payload_tag, "raw": "secret"}
        res = SA.prepare(owner, kind, payload)
        aid = res["action_id"]
        assert aid not in self.tickets
        assert "raw" not in res["review"]
        self.tickets[aid] = {
            "owner": owner,
            "kind": kind,
            "digest": res["review_digest"],
            "expires": self.clock.now + 600,
            "state": "pending",
        }
        self.exec_counts[aid] = 0

    @rule(seconds=st.integers(min_value=1, max_value=400))
    def advance_clock(self, seconds: int) -> None:
        self.clock.now += seconds

    @rule(
        data=st.data(),
        outcome=st.sampled_from(["ok", "rejected", "boom"]),
        wrong_owner=st.booleans(),
        wrong_digest=st.booleans(),
        confirmed=st.one_of(st.just(True), st.sampled_from(CONFIRM_BAD)),
    )
    def execute_ticket(
        self,
        data: st.DataObject,
        outcome: str,
        wrong_owner: bool,
        wrong_digest: bool,
        confirmed: object,
    ) -> None:
        if not self.tickets:
            return
        aid = data.draw(st.sampled_from(sorted(self.tickets)))
        meta = self.tickets[aid]
        owner = "other-client" if wrong_owner else meta["owner"]
        digest = ("0" * 64) if wrong_digest else meta["digest"]

        def perform(kind: str, payload: dict) -> dict:
            self.exec_counts[aid] += 1
            if outcome == "rejected":
                raise SA.Rejected("validation refused")
            if outcome == "boom":
                raise RuntimeError("network drop")
            return {"sent": True, "kind": kind}

        if confirmed is not True:
            try:
                SA.execute(owner, aid, digest, confirmed, perform)
            except ValueError:
                return
            raise AssertionError("execute accepted non-True confirmation")

        expired = meta["expires"] < self.clock.now
        if wrong_owner or wrong_digest or expired:
            try:
                SA.execute(owner, aid, digest, True, perform)
            except ValueError:
                return
            raise AssertionError("execute accepted wrong owner/digest or expired ticket")

        if meta["state"] != "pending":
            res = SA.execute(owner, aid, digest, True, perform)
            assert res["state"] == meta["state"]
            return

        if outcome == "ok":
            res = SA.execute(owner, aid, digest, True, perform)
            assert res["state"] == "done"
            meta["state"] = "done"
        elif outcome == "rejected":
            try:
                SA.execute(owner, aid, digest, True, perform)
            except SA.Rejected:
                meta["state"] = "rejected"
            else:
                raise AssertionError("expected Rejected")
        else:
            try:
                SA.execute(owner, aid, digest, True, perform)
            except RuntimeError:
                meta["state"] = "unknown"
            else:
                raise AssertionError("expected RuntimeError")

    @invariant()
    def at_most_once_upstream_execution(self) -> None:
        for aid, count in self.exec_counts.items():
            assert count <= 1, f"ticket {aid} executed {count} times"


TestActionStateMachine = ActionStateMachine.TestCase
TestActionStateMachine.settings = settings(max_examples=80, stateful_step_count=25)
