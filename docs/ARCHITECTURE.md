# Architecture

`monash-study-kit` is a local-first Python package (`src/monash_study_kit/`) that exposes one shared core through three surfaces: a terminal CLI, a local stdio MCP server, and an optional self-hosted remote HTTPS MCP server with OAuth.

## System overview

```text
  Terminal CLI (`monash ...`)                 ──▶ entry.py / cli*.py ──┐
  Local MCP client (Claude / Codex / Cursor)  ──▶ mcp_server.py ───────┼─▶ Core services & local store
  Self-hosted Remote MCP (OAuth + PKCE)       ──▶ remote.py ───────────┘    (MONASH_KIT_HOME)
                                                                                  │
     ┌───────────────────────┬────────────────────────┬───────────────────────────┴──────────────────┐
     ▼                       ▼                        ▼                                              ▼
  Moodle (read-only)      Ed Discussion (read-only)  OnTrack / Doubtfire (opt-in)            Optional student services
  moodlelib.py            edlib.py                   ontrack.py                              gmail.py / gmail_tools.py
  syncer.py               edsync.py                  cli_ontrack.py                          attendance*.py
  moodle_content.py       edquery.py                 (isolated browser profile +             recordings.py / transcribe.py
  submissions.py          edexport.py                 confirmation-gated writes)             (two-step preview + confirm)
```

## Module map (`src/monash_study_kit/`)

| Area | Key modules | Responsibility |
| --- | --- | --- |
| Entrypoints & CLI | `entry.py`, `cli.py`, `cli_manage.py`, `cli_moodle.py`, `cli_ed.py`, `cli_ontrack.py`, `cli_gmail.py`, `cli_google.py`, `cli_attendance.py`, `cli_campus.py`, `cli_profile.py`, `help_menu.py` | Command routing, interactive setup, diagnostics (`doctor.py`, `doctor_deep.py`), self-update checks (`update_check.py`) |
| MCP & UI panels | `mcp_server.py`, `mcp_catalog.py`, `remote.py`, `context_pack.py`, `untrusted.py`, `widgets.py`, `my.py`, `ui/panel.html`, `claude_setup.py`, `clients.py` | Local stdio MCP tools, tool metadata catalog, budgeted Context Pack assembly, XML untrusted-content boundaries, optional remote OAuth/PKCE server with per-client feature grants, bilingual interactive UI panels |
| Moodle & Ed core | `moodlelib.py`, `syncer.py`, `moodle_content.py`, `lessons.py`, `lesson_reader.py`, `submissions.py`, `edlib.py`, `edsync.py`, `edquery.py` | Strictly read-only upstream clients, selective download policies (`materials_policy.py`, `skipped.py`), shared sync locking, change tracking (`changes.py`) |
| Local library & index | `home.py`, `paths.py`, `local_state.py`, `library.py`, `content_index.py`, `textextract.py`, `htmlmd.py`, `mdhtml.py`, `export.py`, `pdfrender.py` | Local folder layout (`MONASH_KIT_HOME`), full-text search over course materials/PDFs/Ed posts, Markdown/HTML/PDF export |
| OnTrack & optional modules | `ontrack.py`, `ontrack_http.py`, `ontrack_parser.py`, `ontrack_actions.py`, `gmail.py`, `gmail_tools.py`, `attendance.py`, `attendance_http.py`, `attendance_auto.py`, `attendance_evidence.py`, `campus.py`, `recordings.py`, `transcribe.py` | Pure-Python OnTrack transport, schema parser, high-level action orchestration, and optional Gmail/attendance/media workflows |
| Confirmation & safety | `service_actions.py`, `service_setup.py`, `student_services.py`, `student_tools.py`, `browser_login.py`, `session_recovery.py`, `keepalive_service.py` | Two-step preview/confirm action tickets, isolated browser login profiles, credential/session handling |

## Trust and privacy boundaries

1. **Local by default**: Credentials, cookies, OAuth tokens, synced materials, and indexes live under `MONASH_KIT_HOME` on the user's machine. Sending queried tool output to a cloud AI client is documented explicitly in [`PRIVACY.md`](../PRIVACY.md).
2. **Read-only default vs opt-in confirmed actions**: Moodle and Ed remain strictly read-only ([ADR 0002](adr/0002-read-only-public-package.md)). Optional mail, attendance, and OnTrack write actions require explicit opt-in and two-step preview confirmation ([ADR 0004](adr/0004-confirmed-mail-and-attendance-actions.md)).
3. **Submission & materials-only isolation**: Personal submission caches stay outside the course library, search index, and exports ([November 2026 reliability audit](read-reliability-audit-2026-11.md)).
4. **Remote MCP isolation**: Remote endpoints enforce OAuth + PKCE, redirect URI allowlists, host/origin checks, and per-client scope isolation ([`panels-library-remote.md`](panels-library-remote.md), [`SECURITY-REVIEW-1.5-SCOPE.md`](SECURITY-REVIEW-1.5-SCOPE.md)).

## Architecture Decision Records

See [`docs/adr/README.md`](adr/README.md) for the full list of accepted ADRs (`0001`–`0005`).
