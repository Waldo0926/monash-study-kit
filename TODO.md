# TODO / 待办总览

> GitHub Issues are the executable backlog (`priority:P0`–`P3`, `area:*`). This file is the prioritized overview and must link to Issues rather than drifting into a separate list. Tick an item only after its Issue is closed with verification evidence.
>
> GitHub Issues 是唯一可执行的待办清单；本文件仅作按优先级排列的总览，Issue 附验收证据关闭后同步勾选。

- Issues: https://github.com/Waldo0926/monash-study-kit/issues
- Architecture & ADRs: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · [`docs/adr/README.md`](docs/adr/README.md)
- Security & reliability records: [`docs/SECURITY-REVIEW-1.5-SCOPE.md`](docs/SECURITY-REVIEW-1.5-SCOPE.md) · [`docs/read-reliability-audit-2026-11.md`](docs/read-reliability-audit-2026-11.md)
- Shipped releases: [`CHANGELOG.md`](CHANGELOG.md) (current: `v1.25.0`)

## Shipped baseline (`v1.25.0`) / 已交付基线

- [x] Core Moodle & Ed read-only sync, local full-text search index, deadlines, grades, announcements, course exports, and selective download controls (`max_file_mb`, `skip_types`, shared sync lock)
- [x] Local MCP server, interactive bilingual UI panels (to-do, lesson progress, quiz), and optional self-hosted remote MCP with OAuth/PKCE and per-client scopes
- [x] Optional Gmail, attendance, and media transcription modules with two-step preview/confirmation boundaries (ADR 0004)
- [x] Pure-Python OnTrack / Doubtfire integration (`monash ontrack`) with isolated browser login, PDF-to-Markdown task sheets, local snapshot sync, and opt-in confirmation-gated MCP/CLI actions (`v1.18.0` to `v1.18.1`)
- [x] Hermes Agent setup (`monash connect hermes`, `v1.19.0`) and Windows UTF-8 BOM config handling, resilient Claude Desktop config parsing, unsynced Ed warnings, and MCP `initialize` protocol version fallback (`v1.19.1`)
- [x] Background Moodle keepalive as a system job (`monash keepalive install`, launchd on macOS, Task Scheduler on Windows, [ADR 0006](docs/adr/0006-system-keepalive-job.md), `v1.20.0`)
- [x] Update notes from `notice.json` shown in the to-do panel banner, once a day by the AI, in the terminal and as a system notification from the keepalive job (`v1.21.0`)
- [x] Token-budgeted unit context packing (`get_unit_context_pack` / `monash pack`), `<untrusted_content>` XML data boundaries with closing-tag escaping on forum, message, Ed, and Gmail bodies, and reproducible offline `content_index` retrieval benchmark (`scripts/benchmark_retrieval.py`) (`v1.22.0` to `v1.22.1`)
- [x] One-time 5-minute bootstrap link (`HttpOnly; SameSite=Strict` session cookie exchange) protecting the loopback `monash library` page (`v1.23.0`)
- [x] Read reliability audit fixes (November 2026) and cross-platform CI (Linux/macOS/Windows, Python 3.10/3.13, wheel smoke test, `version-bump` guard)
- [x] Modularised `ontrack.py`, `cli.py`, and `mcp_server.py` into single-responsibility modules, trimmed `README.md`/`README.zh-CN.md` into bilingual landing pages linking to `docs.sxwen.com`, and documented the bundled Google desktop OAuth client threat model & rotation workflow in `docs/security.md` (`v1.23.2`)
- [x] Read-only Allocate+ timetable and WES academic record, local only (`v1.24.0`)
- [x] "My study" panel for classes, assignments, exams and results with CGPA, and `monash my` to open it in the browser (`v1.25.0`)
- [x] Sign-in progress, named missing units, look switch and room timetable links on the My study page (`v1.26.0`)

## P1 — Security & verification / 安全与重点验收

- [x] [#69](https://github.com/Waldo0926/monash-study-kit/issues/69) Work through the security verification checklist in [`docs/SECURITY-REVIEW-1.5-SCOPE.md`](docs/SECURITY-REVIEW-1.5-SCOPE.md) (remote MCP OAuth/PKCE, confirmation tickets, per-client scope isolation, `monash doctor` scrubbing, and v1.18 OnTrack opt-in write gates) and record evidence / 完成远程 MCP、二次确认与可选模块的安全核验清单并沉淀实测证据

## P2 — Hardening & coverage / 健壮性与测试加固

- [x] [#70](https://github.com/Waldo0926/monash-study-kit/issues/70) Expand scrubbed synthetic fixture coverage and cross-platform verification for OnTrack (`v1.18`) task layouts, refresh-cookie renewal, and fail-closed confirmation previews / 补充 OnTrack 脱敏夹具测试与跨平台验证

## Explicitly out of scope / 明确边界

- Turning Moodle or Ed tools into write/submission bots (read-only boundary, [ADR 0002](docs/adr/0002-read-only-public-package.md)).
- Hosting a shared multi-tenant cloud relay for student credentials (local-first and self-hosted only, [`PRIVACY.md`](PRIVACY.md)).
