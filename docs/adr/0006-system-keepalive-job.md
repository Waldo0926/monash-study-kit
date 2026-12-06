# Keep Moodle signed in with a system job

Status: accepted for 1.20.0

Moodle ends a session after 4 hours with no requests. Until 1.19 the only thing
that renewed it was the MCP server's background thread, so the session lasted
only as long as an AI app was open. Classmates close their AI app or use clients
that start the server per chat (Codex, Claude Code), and then had to log in again
every few hours.

Add `monash keepalive install`, which registers a small system job that runs
`monash keepalive run` every `keepalive_minutes` (20): a launchd LaunchAgent on
macOS and a Task Scheduler task on Windows, defined in XML so it also runs on
battery and starts a missed run when the computer wakes. Each run renews the
session, or after a real expiry calls the same headless `session_recovery` used by
the MCP server, with the same lock and cooldown. It never opens a window. The idea
of a launchd keepalive job comes from bunizao/moodle-cli (MIT).

moodle-cli also renews through Moodle's mobile app token. Monash has the mobile
web service turned off (`enablemobilewebservice` is 0 in the public config), and
reading cookies from the user's own browser is out of scope for this package, so
neither is used here.

Costs: a scheduled job outside the app that has to be removed on uninstall
(`monash uninstall` does it), and a path to the installed program baked into the
job, which `monash setup` refreshes. It still can't run while the computer is
asleep or off, and Okta's own session length decides whether recovery works
without MFA. Linux only gets a suggested cron line. Named profiles,
materials-only mode and `MONASH_KIT_HOME` overrides don't install it.
