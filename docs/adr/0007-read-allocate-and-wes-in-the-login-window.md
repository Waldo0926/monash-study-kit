# Read Allocate+ and WES in the login window

Status: accepted for 1.24.0

Students asked for their weekly classes and their marks next to their Moodle
deadlines. Neither system gives students an API or a token. WES also signs out
after a short idle time, so a saved cookie would not last.

`monash allocate sync` and `monash wes sync` open the dedicated login window that
`monash login` already uses, try once without showing it, and show it only when the
student has to sign in. After the page has left the login screen, one script reads
the page and sends GET requests to the same site. The result is saved in
`data/campus/`, readable only by the owner, and every later question is answered
from that file. No cookie is saved.

Three limits come with it:

* Allocate+ also returns class options the university has not released. They can
  still change, so they stay in the page and only allocated classes are saved.
* WES has an enrolment form that can drop a unit. Only the results page is opened.
* Marks are sensitive. Both tools are listed only for local MCP clients after the
  first sync, and the remote server refuses them by name.

Costs: the readers depend on the page layout and on Allocate+'s internal JSON. When
either changes, sync stops with an error and keeps the old copy. Data is as old as
the last sync, so every answer carries `synced_at`. Named profiles and
materials-only mode can't use it.
