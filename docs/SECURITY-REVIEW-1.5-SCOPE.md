# Security verification scope for v1.5+ features

**Status: verified (with operator boundaries noted) on 2026-12-13 at v1.23.1.** Originally created on 2026-11-01 for the public v1.5 feature set, and extended during the 2026-12-13 verification pass to cover v1.18 OnTrack/Doubtfire write gates, v1.20 background keepalive, v1.22 `<untrusted_content>` XML data boundaries, and v1.23 one-time `monash library` bootstrap authentication.

## Boundary and threat model

- **Local by default:** Moodle, Ed, optional Gmail, attendance, and OnTrack credentials live on the instance owner's machine. The chosen AI provider receives tool result content that a client requests, so privacy is not equivalent to offline processing.
- **Remote MCP:** An instance owner can expose their own endpoint over HTTPS and pair clients with OAuth. The maintainer does not operate a shared relay. Network exposure, trusted proxies, callbacks and per-client grants matter.
- **Read-only:** Moodle and Ed query tools must not submit assignments, attempt quizzes or post messages. The optional Gmail, attendance, and opt-in OnTrack write modules can perform state-changing operations only after a full preview and an explicit user confirmation.
- **Permission scope:** Older client pairings must not silently gain Gmail, attendance, or OnTrack access when the server is upgraded.
- **Attendance ethics:** Code discovery and the check-in mechanism must not imply that mere possession of a code proves attendance; students should check in only for classes actually attended.

## Verification checklist

- [x] Re-run v1.1 tests with current code and update stale file/line references; mark any changed behaviour explicitly
  - Verified `tests/test_security.py`, `tests/test_mcp.py`, `tests/test_remote.py`, and `tests/test_library.py` against `v1.23.1`. Added a dated v1.23.1 update note in [docs/security.md](security.md) documenting `library.py` bootstrap cookies, `untrusted.py` XML boundaries, `keepalive_service.py`, `ontrack.py`, and updated `pyproject.toml` dependencies (`pypdf>=6.21.4` and `tzdata` on Windows).
- [x] Inspect OAuth client registration, PKCE, redirect URI allowlist, state, replay resistance and code expiry with negative tests
  - Inspected `src/monash_study_kit/remote.py` (`SCOPES` updated to include `ontrack.read` and `ontrack.write`, `MAX_CLIENTS = 50`, `PAIR_MAX_TRIES = 5`, S256 PKCE, `hmac.compare_digest` token/resource checks, single-use authorization codes, rotating refresh tokens). Verified in `tests/test_remote.py` and `tests/test_security_v15.py::test_oauth_negative_pkce_expiry_and_client_mismatch`.
- [x] Test remote reverse-proxy exposure: no credential, library, diagnostics, setup or raw files accessible from the public endpoint
  - Verified `remote.py` binds loopback only (`make_server` rejects non-loopback addresses), enforces `Host` and `Origin` allowlists, and returns `404` on `/files/`, `/library`, `/doctor`, `/secrets/moodle-cookie`, `/../etc/passwd`, and `/dl/secret`, `405` on `DELETE /mcp`, and `403` on spoofed `Host` (`tests/test_security_v15.py::test_remote_proxy_exposes_no_files_library_doctor_or_secrets`, `tests/test_remote.py::test_remote_rejects_bad_hosts_origins_bodies_and_batch`).
- [x] Check each remote client's scopes independently; legacy grants remain restricted and revocation applies immediately
  - Verified in `tests/test_remote.py::test_tokens_from_before_the_scopes_column_stay_moodle_and_ed_only`, `tests/test_student_tools.py::test_old_remote_grants_get_no_student_tools_even_when_enabled_locally`, `tests/test_ontrack.py::test_remote_ontrack_scopes_and_materials_only_blocking`, and `tests/test_security_v15.py::test_remote_ontrack_oauth_scopes_and_single_client_revocation` (including immediate per-client revocation cutting client A with `401` while client B continues with `200`).
- [x] Test expiry, replay, concurrent execution, tampering and cross-client execution of prepare/execute tickets
  - Inspected `src/monash_study_kit/service_actions.py` (`BEGIN IMMEDIATE` SQLite claim transitions `pending` -> `executing` -> `done`/`rejected`/`unknown`) and `src/monash_study_kit/student_services.py`. Verified in `tests/test_student_tools.py::test_mail_write_runs_only_after_preview_and_explicit_confirmation`, `tests/test_student_tools.py::test_remote_write_needs_confirmation_and_tickets_belong_to_one_client`, `tests/test_ontrack.py::test_ontrack_write_gates_fail_closed`, `tests/test_security_v15.py::test_service_actions_concurrent_execution_runs_once`, and `tests/test_security_v15.py::test_send_draft_rejects_draft_mutation_after_preview`.
- [x] Verify the action preview includes the exact email recipients (including Bcc), attachments and body, or the attendance class and code
  - Verified in `tests/test_security_v15.py::test_send_draft_rejects_draft_mutation_after_preview` (`to`, `cc`, `bcc`, `subject`, `body`, `attachments`), `tests/test_security_v15.py::test_attendance_and_ontrack_preview_completeness` (attendance record course/session and upper-cased 5-char `code`; OnTrack `unit_code`, `task`, `account`, and `message`/`state`), and `tests/test_student_tools.py::test_mail_write_runs_only_after_preview_and_explicit_confirmation`.
- [x] Verify actions are never executed by tool orchestration solely from AI-generated `user_confirmed=true` without a distinct, informed user confirmation in the client workflow
  - Verified server-side enforcement: `execute_student_action` requires both an active `action_id` and matching SHA-256 `review_digest` from a prior `prepare` call (`user_confirmed=true` alone cannot execute without an exact prepared ticket), and server instructions require showing the full preview before asking the user (`tests/test_student_tools.py::test_instructions_point_mail_questions_at_this_server`, `tests/test_ontrack.py::test_ontrack_write_gates_fail_closed`). See residual client-workflow note below.
- [x] Verify unknown send outcomes are not retried blindly; inspect provider-side state before a new attempt
  - Verified `service_actions.execute` records `state="unknown"` on upstream failure and refuses duplicate execution on replay with a non-retry instruction (`tests/test_gmail.py::test_write_is_not_retried_after_server_failure`, `tests/test_ontrack.py::test_ontrack_write_gates_fail_closed`).
- [x] Check Gmail OAuth minimum privilege, read-only option, stored tokens, revocation and consent-screen wording
  - Inspected `src/monash_study_kit/gmail.py` and `src/monash_study_kit/google_client.json`: bundled desktop client (`installed` only), default `gmail.modify`, `--read-only` requests `gmail.readonly`, tokens stored via `write_secret` (`0600` in `0700` `SECRETS_DIR`), `Client._credentials()` refuses `--read-only` tokens at prepare time, consent/permission wording documented in `PRIVACY.md` and `docs/google-and-attendance-setup.md` (`tests/test_student_tools.py`, `tests/test_gmail.py::test_readonly_token_cannot_modify_mailbox`).
- [x] Check Attendance browser/HTTP reader parity against current portal markup without leaking student records into logs
  - Verified offline HTML/JSON parser parity across `tests/test_attendance_parity.py`, `tests/test_attendance_fast.py`, `tests/test_attendance_session.py`, and `tests/test_attendance_browser.py`, and verified `doctor.check_attendance()` scrubs errors and excludes student record content (`tests/test_security_v15.py::test_doctor_scrubs_oauth_json_cookies_and_google_tokens`). Live Monash portal markup verification remains an operator check when connected to a real session.
- [x] Test sensitive data scrubbing in doctor output and exceptions, especially with newly added Google/OAuth/attendance tokens
  - Hardened `src/monash_study_kit/doctor.py` (`JSON_SECRET`, `COOKIE_HEADER`, `GOOGLE_TOKEN`, `SECRET`) to scrub JSON-quoted OAuth tokens, `access_token`, `id_token`, `client_secret`, `code_verifier`, `Cookie:` headers, and raw `ya29.*` / `1//*` tokens alongside Moodle/Ed/OnTrack credentials. Verified in `tests/test_doctor.py`, `tests/test_security.py`, `tests/test_ontrack.py::test_doctor_and_help_cover_ontrack_safely`, and `tests/test_security_v15.py::test_doctor_scrubs_oauth_json_cookies_and_google_tokens`.
- [x] Review Python dependencies, bundled assets, release workflow and Google OAuth client configuration for exposure
  - Verified `pyproject.toml` (core dependencies `pypdf>=6.21.4` and Windows-only `tzdata`; `media`, `gmail`, `attendance` remain optional extras), `scripts/check_dist.py` wheel/sdist checks, `.github/workflows/release.yml` (SHA-pinned Actions + PyPI Trusted Publishing with zero stored secrets), and `src/monash_study_kit/google_client.json` (`installed` desktop client; tested in `tests/test_student_tools.py::test_bundled_google_app_is_a_desktop_client_if_present`).
- [x] Verify current docs explain that connecting to a cloud AI client sends queried tool results to that client
  - Verified in `PRIVACY.md` (`Sharing` section and Chinese summary) and `tests/test_security_v15.py::test_privacy_doc_discloses_ai_client_data_transfer`.
- [x] Record tests, commit/version, environment and residual findings before publishing a new overall security verdict
  - Recorded below for `v1.23.1`.

## Verification record (`v1.23.1`)

- **Date:** 2026-12-13
- **Version:** `1.23.1` (`src/monash_study_kit/__init__.py`)
- **Environment:** macOS 27.2.1 (`arm64`), Python 3.11.15 (`uv` project environment), local loopback sockets enabled for `test_remote.py`, `test_library.py`, `test_cdp.py`, and `test_security_v15.py`. Cross-platform Linux/macOS/Windows Python 3.10/3.13 execution is covered by `.github/workflows/test.yml`.
- **Commands executed:**
  - `uv run pytest -q` (offline synthetic suite; optional-dependency / Windows-only / headless-Chromium tests skipped when absent)
  - `uvx ruff@0.6.9 check src tests` (passed with 0 errors)
  - `uv build && uv run --no-project scripts/check_dist.py dist 1.23.1` (passed)
- **Changes landed during verification:**
  - Added `"ontrack.read"` and `"ontrack.write"` to `SCOPES` in `src/monash_study_kit/remote.py` so OAuth metadata and `scope` requests match the documented OnTrack remote choices.
  - Hardened `scrub()` in `src/monash_study_kit/doctor.py` for JSON-quoted OAuth tokens, `Cookie:` headers, `code_verifier`, and raw Google `ya29.*`/`1//*` tokens.
  - Updated `read_task_sheet_markdown` in `src/monash_study_kit/ontrack.py` to cache PDFs via `save_download` (PID-scoped atomic temp file with cleanup on failure).

## Residual findings and operator boundaries

- **Verdict:** **GO for self-hosted local/remote use within documented boundaries.**
- **Third-party AI client confirmation UX:** The MCP server enforces a two-step `prepare` -> `execute_student_action` flow bound to a SHA-256 `review_digest`, explicit `user_confirmed=true`, and server instructions. However, the server cannot cryptographically observe whether a third-party AI host actually showed the preview before passing `user_confirmed=true`. Mitigation: all write tools are opt-in, remote scopes default to unchecked during pairing, and OnTrack graded file submission (`monash ontrack submit`) remains CLI/website-only.
- **Self-hosted reverse proxy & live portal markup:** TLS termination, firewalling, and reverse-proxy header forwarding remain the self-hosting operator's responsibility. Attendance parser parity is verified offline against scrubbed HTML fixtures (`tests/test_attendance_parity.py`); live Monash portal changes are detected as runtime parse/auth errors rather than silent mis-submissions.
- **Carried-forward Windows notes:** `chmod` (`0600`/`0700`) is a no-op on Windows (protected by `%LOCALAPPDATA%` default user ACLs), and Windows login uses a loopback `127.0.0.1` DevTools port because Windows lacks Unix fd-passing pipes for `PipeCDP`.

## Existing design evidence, not a substitute for verification

- [ADR 0002](adr/0002-read-only-public-package.md): Moodle/Ed read-only boundary
- [ADR 0004](adr/0004-confirmed-mail-and-attendance-actions.md): two-step confirmed actions
- [Privacy policy](../PRIVACY.md): data sources, storage, AI-client transfer and deletion
- [Remote MCP notes](panels-library-remote.md): optional remote architecture
- [Google and attendance setup](google-and-attendance-setup.md): optional service configuration

Keep passwords, session cookies, API tokens, real emails and personal attendance records out of public issues and screenshots.
