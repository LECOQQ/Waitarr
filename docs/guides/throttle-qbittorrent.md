---
title: "Automatically throttle qBittorrent while Jellyfin is playing"
description: "One container that turns on qBittorrent's alternative speed limits when a film starts in Jellyfin and restores yours after it. The Compose file, the checks, the settings."
translation: fr/guides/brider-qbittorrent/
---

# Throttle qBittorrent while Jellyfin plays

At the bottom of qBittorrent's window sits a small speedometer. One click and
every torrent slows down. Here, we call it the turtle. All it lacks is someone
to click when the film starts.

## 🧭 Before you start

- In qBittorrent, *Options > Speed > Rate Limits Settings*, tick *Apply rate
  limit to µTP protocol*. Many peers speak µTP; without the box, the turtle
  does not apply to them.
- In Jellyfin, *Dashboard > API Keys*, create a key.
- Have the password of qBittorrent's web interface at hand. If your user is
  not `admin`, you will add a `WAITARR_MAIN_USERNAME` line below.

Waitarr is tested with Jellyfin 12.2 to 12.4 and qBittorrent 5.1 to 5.3
([the details](../COMPATIBILITY.md)). On a newer series it says `[WARN]`,
then does its job.

## 🚀 Install

A `docker-compose.yml`:

```yaml
services:
  waitarr:
    image: ghcr.io/lecoqq/waitarr:0.4.2 # x-release-please-version
    restart: unless-stopped
    environment:
      TZ: Europe/Paris
      WAITARR_JELLYFIN_URL: http://jellyfin:8096
      WAITARR_JELLYFIN_API_KEY: ${WAITARR_JELLYFIN_API_KEY}
      WAITARR_QBIT_INSTANCES: main # several: main,seedbox
      WAITARR_MAIN_URL: http://qbittorrent:8080
      WAITARR_MAIN_PASSWORD: ${WAITARR_MAIN_PASSWORD}
      WAITARR_THROTTLE_DOWNLOAD: 1KiB # per second; never 0, which means unlimited
      WAITARR_THROTTLE_UPLOAD: 1KiB
    volumes:
      - waitarr-data:/data
    stop_grace_period: 30s # the time to give the speed back

volumes:
  waitarr-data:
```

The names `jellyfin` and `qbittorrent` work when the three containers share
a Docker network. Otherwise, write addresses: `http://192.168.1.10:8096`.

The two secrets go in a `.env` beside it, readable by you alone
(`chmod 600 .env`):

```bash
# Jellyfin: Dashboard > API Keys > +
WAITARR_JELLYFIN_API_KEY=
# The password of qBittorrent's web page
WAITARR_MAIN_PASSWORD=
```

Then start it, and ask it what it sees:

```bash
docker compose up -d
docker compose exec waitarr waitarr check
```

```text
Config: /config/waitarr.toml (mode: active)
[OK  ] jellyfin: Jellyfin 12.2.0: tested
[OK  ] main: qBittorrent 5.1.4 (Web API 2.11.4): tested
[OK  ] jellyfin: 0 session(s) playing
[OK  ] main: alternative mode off, own alternative limits 10 KiB/s down / 10 KiB/s up; if demand started: would throttle to 1 KiB/s down / 1 KiB/s up
[OK  ] jellyfin: 4 scheduled task(s) held while something plays
         …
```

## 🍿 Press play

```bash
docker compose logs -f waitarr
```

```text
main: throttle (alternative limits on: 1 KiB/s down / 1 KiB/s up) -- alice playing "Big Buck Bunny" (Living room on Jellyfin Android TV).
```

Waitarr looks at Jellyfin every fifteen seconds. Once the turtle is on, the
torrents still send what they had already promised: on my NAS, the disk is
free about twenty seconds later.

After the credits, it waits three minutes in case there is another episode:

```text
main: release, restoring the state found before (alternative mode off, limits 10 KiB/s down / 10 KiB/s up) -- no counted playback for 3m1s.
```

Jellyfin has chores of its own: the library scan, the chapter images, the
previews of the seek bar, the media segments. If one runs during a film,
Waitarr stops it, then starts it again afterwards, from the beginning.
`WAITARR_JELLYFIN_SUSPEND_TASKS: "false"` leaves them alone.

## 🤔 Why not just pause?

To pause is first of all to leave the swarm, and so to lose your place in it.
When the torrents resume, your seedbox starts at a disadvantage, in upload
speed as in the choice of peers.

At 1 KiB/s, the torrents stay on the line and the disk hardly hears them: in a test, on another disk, a throttled seed read about
60 KiB a minute, against 6.5 MiB a second when free.

On a private tracker, the torrents should therefore keep counting as seeding.
How each tracker sees a torrent at a crawl has not been measured, so watch
yours the first evening.

## 🎚️ Fit it to your evenings

Add these under `environment`:

| Your evening | The line |
|---|---|
| choosing the next film takes a while | `WAITARR_RELEASE_AFTER: 10m` |
| dinner is served mid-film | `WAITARR_COUNT_PAUSED: "true"` |
| music plays all day | `WAITARR_IGNORE_LIBRARIES: Music` |
| you want to see before you trust | `WAITARR_MODE: observe` |
| there is a seedbox as well | `WAITARR_QBIT_INSTANCES: main,seedbox` |

`Music` is the name of your library. The last line replaces the one the file
already has, and the seedbox needs its own
`WAITARR_SEEDBOX_URL` and `WAITARR_SEEDBOX_PASSWORD`. And if dinner lasts more
than three minutes without the second line, the torrents start again before
you do.

If fifteen seconds is too long, Jellyfin's Webhook plugin can wake Waitarr
the moment a film starts; that one asks for [a line in a configuration
file](../CONFIGURATION.md#-http). Every other setting is in
[Configuration](../CONFIGURATION.md).

## 🧯 When it does not slow down

- **`waitarr check` shows a `[FAIL]`.** The line names the service that did
  not answer and why.
- **Some peers still run at full speed.** The µTP box above is not ticked, or
  they are on your own network: tick *Apply rate limit to peers on LAN*, at
  the same place.
- **qBittorrent's own speed schedule is on.** It flips the same switch.
  Waitarr takes it for your hand, so it steps aside. Keep one of the two.
- **The turtle is on, the film still stutters.** Something else is reading or
  writing: a finished download on its way to its final folder, a recheck.
  [What a speed limit cannot do](one-disk-two-readers.md#-what-slowing-down-cannot-do).
- **Waitarr died in the middle of a film.** Docker starts it again. It
  remembers what it owes, and the speed comes back after the credits.

## 🧩 Others who do this

Most tools in this corner share out bandwidth, because their viewers are far
away. Waitarr looks after the disk, because mine are on the sofa. Choose by
what runs out first:

| What you lack | Take |
|---|---|
| upload speed | [speedrr](https://github.com/itschasa/speedrr) or [qbt-flow](https://github.com/smit-p/qbt-flow) |
| the same, inside Jellyfin | [Torrent Throttle](https://github.com/voc0der/jellyfin-plugin-torrent-throttle) |
| a tidy SABnzbd queue | [throttlarr](https://github.com/newandreas/throttlarr) |
| a second disk | Waitarr |

speedrr and qbt-flow also speak to Plex, Emby and Transmission.
