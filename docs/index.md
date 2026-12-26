---
title: "Throttle qBittorrent while Jellyfin plays, so films stop stuttering"
description: "Waitarr slows your torrents to a crawl when a film starts in Jellyfin, then gives their speed back after the credits. For a Raspberry Pi, a USB drive, a small NAS."
template: home.html
translation: fr/
---

# The film starts. The&nbsp;torrents can&nbsp;wait.

Waitarr watches Jellyfin. When someone presses play, it slows qBittorrent
to a crawl, so that the disk has only the film to serve. Three minutes
after the credits, the torrents get their speed back, exactly as it was.

![An evening in two lines. In Jellyfin, a film plays from start to credits. In qBittorrent, the speed is high before the film, falls to a trickle when it starts, then comes back three minutes after it ends. The torrents stay connected throughout.](assets/evening.svg)

My NAS is a Raspberry Pi with second-hand USB drives. Nobody built it to be
a cinema. Waitarr makes sure nobody notices.

## What brings you here?

| You have | Read |
|---|---|
| a film that stutters | [Disk or network?](guides/jellyfin-stutters.md) |
| a film tonight | [Throttle qBittorrent](guides/throttle-qbittorrent.md) |
| a weary USB drive | [One disk, two readers](guides/one-disk-two-readers.md) |
| particular tastes | [Configuration](CONFIGURATION.md) |

## House rules

**Nobody is shown the door.** A slowed torrent keeps its peers and its
place in the swarm. A paused one gives up both.

**Your hand wins.** Change the speed limits yourself and Waitarr steps aside
until the film is over.

**When in doubt, nothing moves.** If Jellyfin or qBittorrent stops
answering, Waitarr leaves everything as it is.

## Install

One container, for amd64 and arm64. It asks for two addresses and two
secrets; [the guide](guides/throttle-qbittorrent.md) has the Compose file.

```bash
docker compose up -d
docker compose exec waitarr waitarr check
```

Would you rather see before you trust? With `WAITARR_MODE: observe`, it
writes in its log what it would have done. In that mode it cannot touch
anything, even by mistake.

## Going further

- [Configuration](CONFIGURATION.md): every setting, its default, its variable if it has one.
- [Compatibility](COMPATIBILITY.md): the Jellyfin and qBittorrent versions tested.
- [Philosophy](https://github.com/LECOQQ/Waitarr/blob/main/PHILOSOPHY.md): why it exists, what it refuses to do.
- [Source code and issues](https://github.com/LECOQQ/Waitarr) on GitHub.
