<p align="center">
  <img src="docs/assets/waitarr-logo.png" alt="Waitarr logo: a cartoon turtle in a cinema armchair with popcorn, in front of a play button" width="200">
</p>

<h1 align="center">Waitarr</h1>

<p align="center">
  <a href="https://github.com/LECOQQ/Waitarr/actions/workflows/ci.yml"><img src="https://github.com/LECOQQ/Waitarr/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-blue.svg" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/image-amd64%20%7C%20arm64-2496ED?logo=docker&logoColor=white" alt="amd64 and arm64">
</p>

<p align="center"><strong>English</strong> · <a href="README.fr.md">Français</a></p>

🍿 **Jellyfin and torrents on a Raspberry Pi, without the stutter.**

When a film starts in Jellyfin, Waitarr throttles qBittorrent. After the
credits, it gives the speed back. My NAS is a Raspberry Pi with second-hand
USB drives; Waitarr makes sure nobody notices.

📖 The guides are on [the project site](https://lecoqq.github.io/Waitarr/):
[is it the disk or the network?](https://lecoqq.github.io/Waitarr/guides/jellyfin-stutters/),
[why one USB disk cannot serve two readers](https://lecoqq.github.io/Waitarr/guides/one-disk-two-readers/).

<p align="center">
  <img src="docs/assets/waitarr-how-it-works.svg" alt="A film starts in Jellyfin; Waitarr, on a Raspberry Pi, slows qBittorrent down while the torrents keep seeding, then gives the speed back exactly as it was three minutes after the film stops." width="800">
</p>

## 🙋 Is it for you?

- Your media server is a Raspberry Pi or a small NAS.
- Jellyfin and qBittorrent share the same disk.
- Your films stutter while your torrents are seeding.

## 🎯 What it protects

**Disk reads.** A slow drive (USB, SMR, a small NAS) serves one reader
well, not two: the film stutters because the torrents read the same disk.
Waitarr gives that disk back to the playback.

| Contention | Symptom | Waitarr |
| --- | --- | --- |
| 💽 Disk | a playback, local or remote, stutters while torrents use the same disk | ✅ what it is built for |
| 🌐 Network | a remote stream buffers because seeding fills the upload link | ➖ eased as a side effect, not tuned for it ([#25](https://github.com/LECOQQ/Waitarr/issues/25)) |

Not sure which one you have? If the disk sits near 100 % busy while the
film stutters (`%util` in `iostat -x 2`), it is the disk. If local
playback is smooth and only remote viewers buffer, it is the network.

## 🤔 Why not just pause?

Pausing drops every peer and re-announces on resume. Waitarr throttles
instead, as hard as qBittorrent allows: 1 KiB/s (not 0, which qBittorrent
reads as *unlimited*), so the disk barely works for the torrents. It only
changes speed limits; it never pauses, stops or re-announces a torrent.
They stay in the swarm with their peers, and should keep counting as
seeding on private trackers (seed time, hit-and-run rules), though how
each tracker counts a torrent at a crawl has not been measured yet.

## 🛡️ You stay in charge

- 🔭 **See first if you like**: in observation mode it logs what it
  *would* do and touches nothing.
- ↩️ **It only gives back what it took**: the speed limits it found,
  exactly.
- ✋ **Your settings win**: turn the turtle on or off by hand and Waitarr
  steps aside until the movie is over.
- 🔌 **Stops cleanly**: on shutdown, after a crash or a restart, the state
  it found comes back.

## 📚 Library scans wait too

While something plays, Waitarr also stops the heavy Jellyfin scheduled
tasks (library scan, media segments, chapter images, trickplay images) and
runs again the ones it stopped once the throttle ends. A stopped task
starts again from zero: Jellyfin cannot resume it. For fewer restarts,
schedule *Scan Media Library* at night in *Dashboard > Scheduled Tasks*.
Details and the off switch: [docs/CONFIGURATION.md](docs/CONFIGURATION.md).

## ✅ Before you start

In qBittorrent, *Options > Speed > Rate Limits Settings*: check *Apply rate
limit to µTP protocol*, or µTP peers ignore the throttle (Waitarr warns at
startup).

## 🚀 Install with Compose

Copy this into a `docker-compose.yml` and set the two URLs:

```yaml
services:
  waitarr:
    image: ghcr.io/lecoqq/waitarr:0.4.1 # x-release-please-version
    restart: unless-stopped
    environment:
      TZ: Europe/Paris
      WAITARR_JELLYFIN_URL: http://jellyfin:8096
      WAITARR_JELLYFIN_API_KEY: ${WAITARR_JELLYFIN_API_KEY}
      WAITARR_QBIT_INSTANCES: main # several: main,seedbox
      WAITARR_MAIN_URL: http://qbittorrent:8080
      WAITARR_MAIN_PASSWORD: ${WAITARR_MAIN_PASSWORD}
      WAITARR_THROTTLE_DOWNLOAD: 1KiB # per second; without these two lines,
      WAITARR_THROTTLE_UPLOAD: 1KiB # qBittorrent's own alternative limits
    volumes:
      - waitarr-data:/data
    ports:
      - "127.0.0.1:8778:8778" # health endpoint
    stop_grace_period: 30s

volumes:
  waitarr-data:
```

Put the two secrets in a `.env` next to it (`chmod 600 .env`):

```bash
WAITARR_JELLYFIN_API_KEY=   # Jellyfin: Dashboard > API Keys
WAITARR_MAIN_PASSWORD=      # qBittorrent WebUI password
```

```bash
docker compose up -d
docker compose exec waitarr waitarr check
docker compose logs -f waitarr
```

Play something: the turtle turns on. Want to see first? Add
`WAITARR_MODE: observe` and it only logs what it would do.

Each extra qBittorrent is a name in `WAITARR_QBIT_INSTANCES` with its own
`WAITARR_<NAME>_URL` and `WAITARR_<NAME>_PASSWORD`. A fuller example:
[docker-compose.yml](docker-compose.yml) and [.env.example](.env.example).

Image: amd64 and arm64.

Each release image carries a signed build provenance. To check that an
image was built from this repository:

```bash
gh attestation verify oci://ghcr.io/lecoqq/waitarr:<version> -R LECOQQ/Waitarr
```

## ⚙️ Configuration

Delay before the speed comes back, throttle limits, which users or devices
count, several qBittorrent instances, health endpoint, ntfy, Healthchecks,
Jellyfin webhook: all in [docs/CONFIGURATION.md](docs/CONFIGURATION.md).
Everything above is also settable from a TOML file for advanced setups;
the commented example is
[config/waitarr.example.toml](config/waitarr.example.toml).

## 🧠 How it works

Every 15 seconds Waitarr asks Jellyfin who is playing, and reads each
qBittorrent's speed settings. A playback turns the alternative speed
limits (the turtle) on, with your limits; a few quiet minutes later, the
state it found is restored. If Jellyfin or qBittorrent cannot be read, it
changes nothing. Tasks follow the same demand, with the same delay.
Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md),
and the reasons behind each choice in [docs/adr/](docs/adr/README.md).

## 🚧 Limits

- Every torrent of an instance is throttled; throttling only the disk
  being read is planned.
- Jellyfin and qBittorrent only, for now. Tested versions:
  [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md).
- A task Waitarr stopped and a person started again is left running until
  the throttle ends; Jellyfin cannot tell a scheduled start from a manual
  one, so a task started during playback is stopped.
- qBittorrent's speed scheduler flips the same switch: Waitarr treats it
  as a human decision and warns at startup.
- Writes the limits do not govern, such as a completed download moved
  to its final folder, still reach the disk. Keep downloads in progress
  on a disk Jellyfin does not read:
  [ADR 0016](docs/adr/0016-downloads-off-the-media-disk.md).

## ❓ FAQ

**Does a playback on my local network count?** Yes. The disk does not
care where the viewer is.

**Can I leave music out?** Yes. Music reads little from the disk; to
keep the torrents at full speed while it plays, add to the Compose
`environment`:

```yaml
      WAITARR_IGNORE_LIBRARIES: Music       # your library's name in Jellyfin
      WAITARR_IGNORE_CLIENTS: Finamp        # or by client, comma separated
```

Users, devices, clients, media types and libraries can all be left out
or singled out; see [the configuration reference](docs/CONFIGURATION.md#-policy).

**What if Waitarr dies while throttling?** Start it again: it gives the
speed back. `waitarr restore --yes` does it without starting the service.
Run one process per state file: a second one is refused.

## 🛠️ Development

`make install`, then `make check`. See [CONTRIBUTING.md](CONTRIBUTING.md)
and [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). The longer story is in
[PHILOSOPHY.md](PHILOSOPHY.md).

## 📄 License

MIT. Built on [qbit-ops](https://github.com/LECOQQ/qbit-ops)' `qbit_core`.
