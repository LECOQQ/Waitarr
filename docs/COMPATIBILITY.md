---
title: "Jellyfin and qBittorrent versions tested with Waitarr"
description: "The Jellyfin, qBittorrent and Python versions Waitarr was exercised against, how each was tested, and what happens on a newer one."
translation: fr/compatibilite/
---

# Compatibility

Waitarr checks each service's version at startup and says clearly when
it is outside this matrix. It keeps running: an untested version is not
assumed broken, only unverified.

## ✅ Matrix

| Service | Minimum | Tested exactly | How |
| --- | --- | --- | --- |
| Jellyfin | 12.2.0 | 12.2.0 | Read-only, against a real server (production, observation mode) |
| Jellyfin | 12.2.0 | 12.2.0 | Scheduled tasks stopped and started by hand, against a disposable container (2026-10-30) |
| Jellyfin | 12.2.0 | 12.4.0, 12.3.0 | `make test-live`, a declared playback, and the library scan stopped and started, against the disposable containers below, amd64 |
| qBittorrent | 5.1.0 | 5.1.0 (Web API 2.11.4) | Read-only, against two real instances (production, observation mode) |
| qBittorrent | 5.1.0 | 5.3.1 (Web API 2.16.2) | Read and write, `make test-docker` (default image), disposable `linuxserver/qbittorrent` container, amd64 |
| qBittorrent | 5.1.0 | 5.3.0 (Web API 2.16.2), 5.2.4 (Web API 2.15.1), 5.1.4 and 5.1.0 (Web API 2.11.4) | Read and write, `make test-docker` with the images below, amd64 |
| Python | 3.12 | 3.12, 3.13, 3.14, 3.15 | CI (`make ci`); the image, the integration job and the publish job use 3.15 |
| Image | | amd64, arm64 | CI builds amd64 on pull requests, both on `main` and at release; runtime tested on amd64 |

- **Tested** means exercised for real, at that exact version.
- **Same series**: another patch of a tested version, 5.3.2 after 5.3.1.
  Waitarr says so, without a warning.
- **Assumed**: any other series newer than the minimum. Waitarr logs a
  warning.
- **Outside the matrix**: anything older than the minimum. Waitarr logs
  a warning in capitals.

What was probed on Jellyfin 12.2.0 for the tasks is in
[ADR 0013](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0013-suspend-jellyfin-tasks.md), *Facts probed*. On
12.3.0 and 12.4.0, stopping and starting the library scan behaved the same,
except that `Cancelling` lasted 3 to 4 seconds. The `make test-live` check
reads `/ScheduledTasks` and the four default keys (`GET` only). The stop and
the start are exercised by hand and against a fake server, never against a
real library in CI.

Jellyfin's `/Sessions`, `/System/Info/Public`, `/Library/VirtualFolders`
and `/ScheduledTasks` endpoints (read), and `DELETE` and `POST`
`/ScheduledTasks/Running/{Id}` (stop and start a task, active mode only),
and qBittorrent's `transfer/speedLimitsMode`, `transfer/setSpeedLimitsMode`
(Web API 2.8.14 and later) and `app/preferences` are the only APIs used.

## 🔁 Verify it yourself

```bash
waitarr check                       # versions, sessions, current state; never writes
make test-docker                    # write path against a disposable qBittorrent 5.3.1
WAITARR_QBIT_IMAGE=linuxserver/qbittorrent:<tag> make test-docker   # another version
```

The default image is pinned in `tests/integration/qbit_container.py`. The
other versions ran on these:

- 5.3.0, 2026-12-26:
  `linuxserver/qbittorrent:5.3.0@sha256:a8083a3337a175e84374e3c8cf34ab76566c54502a2e8580e53b6deaa5b2f619`
- 5.2.4, 2026-12-26:
  `linuxserver/qbittorrent:5.2.4@sha256:1ea873647c43d566f251a7122aee330b184509c57ee3257ed19f62dac0f8f24b`
- 5.1.4, 2026-12-26:
  `linuxserver/qbittorrent:5.1.4@sha256:c9990949e968e99333f47f49da7d16e81ba6e1469c8c46807a65b984c9e8b6ff`
- 5.1.0, 2026-10-27:
  `linuxserver/qbittorrent:5.1.0@sha256:ca6325989299ff807ab94c9505c138b6cadfe8a77c4ef14c5690094cbbe40d7d`

And Jellyfin on these, on 2026-12-26:

- 12.4.0:
  `jellyfin/jellyfin:12.4@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`
- 12.3.0:
  `jellyfin/jellyfin:12.3@sha256:2038fe038ab3876a80f6e7b7e0aef6607b032c7dc0c9b3ad3296d0b2eba3bbb5`

The source of truth for the startup check is
`src/waitarr/compatibility.py`. Add a version there only after it was
exercised for real.
