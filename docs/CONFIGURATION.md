---
title: "Every Waitarr setting: variables, TOML file, defaults"
description: "The reference of Waitarr's configuration: Compose variables, the TOML file, throttle values, ignored users and libraries, the webhook, the health endpoint."
translation: fr/configuration/
---

# Configuration

Waitarr reads environment variables, then a TOML file, then defaults
(see [Precedence](#-precedence)). The common case (one Jellyfin, one or
more qBittorrent) needs no file at all: see
[Compose-only setup](#-compose-only-setup). The TOML file is for the
advanced cases. Secrets come from the environment or from files, never
from the TOML file: Waitarr refuses a `password`, `api_key`, `apikey` or
`token` written there.

The file is found at `--config`, else `$WAITARR_CONFIG`, else
`./waitarr.toml`. The image sets `WAITARR_CONFIG=/config/waitarr.toml`.
`waitarr check` validates it and reads every service once, without
writing anything.

## 🔀 Precedence

For every key that has a variable: **the variable, then the file, then
the default**. A variable set to an empty value counts as absent, so the
example Compose file's `WAITARR_MODE=${WAITARR_MODE:-}` leaves
`waitarr.toml` in charge while `.env` does not set it. Secrets follow the
same rule: an empty `WAITARR_<NAME>_PASSWORD` falls back to its `_FILE`.

## 🐳 Compose-only setup

| Variable | Meaning |
| --- | --- |
| `WAITARR_JELLYFIN_URL` | Base URL of Jellyfin. Defines the source named `jellyfin` (its key is `WAITARR_JELLYFIN_API_KEY`). |
| `WAITARR_QBIT_INSTANCES` | Names of the qBittorrent instances, separated by commas or spaces (`main,seedbox`). The list replaces any `[[targets]]` in the file; an entry of the same name in the file supplies the keys the variables do not. |
| `WAITARR_<NAME>_URL` | WebUI base URL of that instance; it also overrides the `url` of a `[[targets]]` entry of that name. |
| `WAITARR_<NAME>_USERNAME` | WebUI user (default `admin` for an instance defined by variables). |
| `WAITARR_<NAME>_PASSWORD` | WebUI password (or `_FILE`). |
| `WAITARR_<NAME>_THROTTLE_DOWNLOAD` / `_UPLOAD` | Per-instance limits, both or neither. |

When both `WAITARR_JELLYFIN_URL` and `WAITARR_QBIT_INSTANCES` are set, the
file may be absent. With a file, a variable overrides the matching key.

## 🗂️ Top level

| Key | Default | Variable | Meaning |
| --- | --- | --- | --- |
| `mode` | `"active"` | `WAITARR_MODE` | `active` throttles during playback; `observe` logs what it would do and writes nothing. |
| `poll_interval` | `"15s"` | `WAITARR_POLL_INTERVAL` | How often sources and targets are read. At least `1s`. |
| `state_file` | `"waitarr-state.json"` | `WAITARR_STATE_FILE` | What Waitarr owns, for restoration after a restart. Relative to the working directory (`/data` in the image). |
| `restore_on_exit` | `true` | | Give everything back on SIGTERM or Ctrl-C. |
| `log_level` | `"INFO"` | `WAITARR_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. |

Durations: `"15s"`, `"3m"`, `"1h30m"`, or a number of seconds.
Rates: `"1KiB"`, `"512KiB"`, `"2MiB"` (per second), or a number of bytes
per second.

## 🎯 `[policy]`

| Key | Default | Variable | Meaning |
| --- | --- | --- | --- |
| `strategy` | `"global"` | | The only strategy: throttle every target while anything counted plays. |
| `release_after` | `"3m"` | `WAITARR_RELEASE_AFTER` | Delay after the last counted playback before giving the speed back. Raise it (`"10m"`) if choosing the next film often takes longer: Jellyfin does not report browsing ([ADR 0014](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0014-no-anticipation-from-sessions.md)). |
| `users` | `[]` | `WAITARR_USERS` | Only these Jellyfin users count. Empty: everyone. |
| `ignore_users` | `[]` | `WAITARR_IGNORE_USERS` | These users never count. |
| `ignore_devices` | `[]` | `WAITARR_IGNORE_DEVICES` | Sessions on these devices never count. |
| `ignore_clients` | `[]` | `WAITARR_IGNORE_CLIENTS` | Sessions from these clients (e.g. `"Finamp"`, `"Jellyfin Web"`) never count. |
| `media_types` | `[]` | `WAITARR_MEDIA_TYPES` | Only these item types count (`"Movie"`, `"Episode"`, `"Audio"`, ...). Empty: all. |
| `libraries` | `[]` | `WAITARR_LIBRARIES` | Only items from these Jellyfin libraries count, by name. Empty: all. |
| `ignore_libraries` | `[]` | `WAITARR_IGNORE_LIBRARIES` | Items from these libraries never count (e.g. `"Music"`). |
| `count_paused` | `false` | `WAITARR_COUNT_PAUSED` | Whether a paused session keeps the throttle on (`true` / `false`). |
| `start_window` | `"3m"` | `WAITARR_START_WINDOW` | How long a new session counts while it is reported paused and has never played (clients often report a session paused while they buffer), and how long a stream being prepared counts before it plays. After it, or once the session has played, `count_paused` decides, and a stream still being prepared stops counting. The window covers 3 minutes and `release_after` extends the hold past it, which spans starts of up to about 4 minutes. `"0s"` turns both off: a session reported paused follows `count_paused`, and a stream being prepared never counts. Waitarr keeps this per session in memory only, so a restart gives every session its window again. |

A list variable is comma separated (`WAITARR_IGNORE_CLIENTS=Finamp,Jellyfin
Media Player`) and replaces the file's list; left empty, the file decides.
A value that lists nothing (`,`) and an empty string in a file's list
(`users = [""]`) are refused.
An item belongs to every library with a folder holding its file
(Jellyfin libraries may share folders). It is ignored if **any** of its
libraries is in `ignore_libraries`, and counted by `libraries` if **any**
of them is listed; `ignore_libraries` wins over `libraries`. The folders
come from `/Library/VirtualFolders`, read when something plays and at
most every 10 minutes, never per item. A file outside every library, or
whose folders could not be read yet, has no library.

A session whose server is already transcoding or remuxing, before the
client reports any item, counts as a stream being prepared (shown as such
in the logs, `check` and `/healthz`) while the session itself is live: its
last activity is less than a minute old, since a job can outlive its
session's activity. A missing or unreadable date is not live, and the
Jellyfin server's clock must be right: one more than a minute slow would
ignore a real stream being prepared. It names no item, so it is kept
unless an allow-list on the item (`libraries`, `media_types`) is set;
the user and the ignore-lists apply as usual. It ends with the server's
job, or after `start_window` from its first sighting if it never becomes a
playback, and the usual release delay follows.

Names compare case-insensitively. A session without a user name (or
library) is excluded by an allow-list and kept by an ignore-list. The choice is
explained in [ADR 0007](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0007-playback-filter.md).

## 🐢 `[throttle]`

The alternative limits applied while throttling, per second. Both or
neither. Never `0`, which qBittorrent reads as "unlimited". Overridable
per target with `throttle = { download = "...", upload = "..." }`, and
globally with `WAITARR_THROTTLE_DOWNLOAD` and `WAITARR_THROTTLE_UPLOAD`.

Without `[throttle]`, each instance's own alternative limits are used;
Waitarr warns at startup when those are unlimited.

## 🌐 `[http]`

| Key | Default | Meaning |
| --- | --- | --- |
| `listen` | `"0.0.0.0:8778"` | Address of `GET /healthz` (`WAITARR_HTTP_LISTEN`). `""` in the file disables it; an empty variable is ignored. |
| `webhook` | `false` | Accept `POST /hooks/jellyfin` to poll at once. |

`/healthz` answers `200` when the last tick is recent and reached every
service, `503` otherwise, with a JSON body: mode, sessions, each
service's reachability and version, each target's ownership, phase and
state, the tasks Waitarr owns (`tasks`, each with its ownership and phase),
the sources whose tasks cannot be read
(`task_errors`) and the sources whose library folders cannot be read
(`libraries_unreadable`, a list of names: it marks the body and leaves the
status code alone).

`phase` names where Waitarr stands on a target or a task, and both show
`idle` (nothing owned). A target shows `engaging`, `releasing` or `resuming`
(a write that may not have landed), `engaged` (held), and `yielded-blank` or
`yielded-holding` (a human's throttle, with nothing, or Waitarr's limits,
left to give back). A task shows `stopping` or `starting` (a write that may
not have landed), `held`, and `yielded` (a human's decision, left alone). In
observation mode, `would-engage` (target) and `would-hold` (task) stand for
what the write would have done. The cases are in [ADR 0003](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0003-ownership-state-machine.md) for targets
and [ADR 0013](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0013-suspend-jellyfin-tasks.md) for tasks.

Who watches what (user, title, device, client) and the versions of Waitarr
and of the services are part of the body only for a request that carries
`WAITARR_WEBHOOK_TOKEN`, as the `X-Waitarr-Token` header; `waitarr status`
sends it when that variable is set. Any other caller gets each session's
source and paused flag, no version, and the error messages without the URLs
of the services. With no token set, the detail is never served.

For the webhook, install Jellyfin's *Webhook* plugin and add a *Generic*
destination to `http://<waitarr>:8778/hooks/jellyfin`, on *Playback
Start* and *Playback Stop*. With `WAITARR_WEBHOOK_TOKEN` set, send it
as the `X-Waitarr-Token` header or `?token=`. The body is ignored: the
webhook only wakes the loop ([ADR 0010](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0010-polling-first-webhook-as-nudge.md)).

With the webhook on, Waitarr checks at startup that the plugin is active and,
once per run, logs a warning when a playback found by polling had no webhook
within 30 s; a refused token is logged at most once a minute. These are log
lines only.

## 🔔 `[notify]`

| Key | Default | Meaning |
| --- | --- | --- |
| `failure_threshold` | `2` | Consecutive failures of a service before a failure notification: failed reads, and for a target also refused writes. Reads and writes are counted apart, each reset only by its own success. |
| `healthchecks_interval` | `"60s"` | Minimum time between two success pings. |

Destinations, from the environment only (each also accepts `_FILE`):

| Variable | Effect |
| --- | --- |
| `WAITARR_NOTIFY_WEBHOOK_URL` | POST `{"source", "event", "title", "message"}` as JSON on failure and recovery. |
| `WAITARR_NOTIFY_NTFY_URL` | Publish to an ntfy topic URL (`https://ntfy.sh/<topic>`). |
| `WAITARR_NOTIFY_NTFY_TOKEN` | Bearer token for a protected ntfy topic. |
| `WAITARR_HEALTHCHECKS_URL` | Healthchecks ping URL: success after healthy ticks, `/fail` when health turns bad. |

## 🎬 `[[sources]]`

| Key | Meaning |
| --- | --- |
| `name` | Lowercase letters, digits, `-`, `_`; at most 32 characters, starting with a letter or digit; unique across sources and targets. Not `healthchecks` or any name whose variables are already a setting (`notify-webhook`, `notify-ntfy`). |
| `type` | `"jellyfin"`. |
| `url` | Base URL, e.g. `http://jellyfin:8096`. |
| `timeout` | Request timeout (default `"10s"`). |
| `api_key_file` | Path of a file holding the API key. |
| `suspend_tasks` | Stop Jellyfin's heavy scheduled tasks while the throttle holds (default `true`; `WAITARR_<NAME>_SUSPEND_TASKS`). |
| `tasks` | The tasks to hold, by `Key` (default below; `WAITARR_<NAME>_TASKS`, comma separated). |

API key: `WAITARR_<NAME>_API_KEY`, or a file named by
`WAITARR_<NAME>_API_KEY_FILE` or `api_key_file`. Create it in Jellyfin's
*Dashboard > API Keys*: a dashboard key sees every session.

### Scheduled tasks

While the throttle holds (same demand, same `release_after`, same
playback filter), Waitarr stops each listed task found running, including
one started meanwhile by the schedule or by hand: Jellyfin does not tell
them apart. When the hold ends it starts again every task it stopped,
provided nothing ran it since. A task restarts from zero.

The default `tasks`, by `Key` (the dashboard shows translated names):
`RefreshLibrary` (*Scan Media Library*), `TaskExtractMediaSegments`,
`RefreshChapterImages` and `RefreshTrickplayImages`. Other tasks are never
touched. A key Jellyfin does not list (a plugin that is absent) is a
warning at startup and in `waitarr check`, never an error.

With `suspend_tasks = false`, nothing is stopped; the listed tasks seen
running during the hold are still logged. The API key must belong to an
administrator: every task route answers 403 to a user token.

The yielding rule ([ADR 0013](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0013-suspend-jellyfin-tasks.md)): a
task Waitarr stopped and found running again was started by a person, and
stays running. If a key leaves `tasks`, or `suspend_tasks` turns `false`,
while Waitarr owns the task, it is still started again when the hold
ends. A source removed from the file while
Waitarr owns tasks of it stops Waitarr from starting: run
`waitarr restore --yes` with the previous file.

Stopping Waitarr during a playback starts the owned tasks again
(`restore_on_exit`), as it gives qBittorrent's limits back. In observation
mode nothing is written; the log says `[observe] would stop task ...`.
If Jellyfin's tasks cannot be read, no task changes and the throttling goes
on; the reason shows under `task_errors` in `GET /healthz`, which stays
unchanged otherwise. The state file is schema 2 (`tasks` per source); an
older Waitarr refuses it ([ADR 0013](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0013-suspend-jellyfin-tasks.md)).

## 🧲 `[[targets]]`

| Key | Meaning |
| --- | --- |
| `name` | As for sources. |
| `type` | `"qbittorrent"`. |
| `url` | WebUI base URL, e.g. `http://qbittorrent:8080`. |
| `username` | WebUI user (or `WAITARR_<NAME>_USERNAME`). |
| `password_file` | Path of a file holding the password. |
| `throttle` | Per-target limits, overriding `[throttle]`. |
| `timeout` | Request timeout (default `"10s"`). |

Password: `WAITARR_<NAME>_PASSWORD`, or a file named by
`WAITARR_<NAME>_PASSWORD_FILE` or `password_file`.

`<NAME>` is the entry's `name` in upper case, `-` becoming `_`: a target
named `seedbox-2` reads `WAITARR_SEEDBOX_2_PASSWORD`.

## 🩺 Startup checks

At startup, Waitarr logs one block: its version and mode, the polling
interval and release delay, the health endpoint, the active playback
filters, then each source and target with its URL (without credentials),
its detected version and compatibility verdict, and the Jellyfin tasks it
follows. It never logs a secret. `GET /healthz` is served before these
checks, so a service that does not answer delays the block, not the
endpoint.

At startup, every hour, and in `waitarr check`, Waitarr reads each
qBittorrent's preferences and reports what lets traffic escape the
throttle. It never changes these settings itself.

| Severity | Setting | Fix in qBittorrent |
| --- | --- | --- |
| warning | µTP enabled (`bittorrent_protocol` TCP and µTP, or µTP) and *Apply rate limit to µTP protocol* unchecked: µTP peers ignore the throttle | *Options > Speed > Rate Limits Settings* > *Apply rate limit to µTP protocol* |
| notice | *Apply rate limit to peers on LAN* unchecked: a peer on the local network still reads the disk at full speed | same place, *Apply rate limit to peers on LAN* |
| warning | The speed scheduler is enabled: it flips the same switch | *Options > Speed > Alternative Rate Limits* > *Schedule the use of alternative rate limits* |

The findings are listed under `warnings` in `GET /healthz`; they do not
change its status code. The log says each one when it first appears, and
again when it no longer applies, not at every hourly check.

## 🧾 Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success; for `status`, healthy. |
| `1` | A service failed, the state file cannot be trusted, or (for `run`) something could not be restored on exit. `waitarr check` also ends here, with a `[FAIL]` line, when a service reports no version or one that cannot be read. |
| `2` | Invalid configuration; every problem is listed. |
