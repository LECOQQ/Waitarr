---
title: "Jellyfin stutters while torrents run: is it the disk or the network?"
description: "One command tells whether your torrents hog the disk or fill the upload line. Then the cure for each, starting with the ones that need nothing installed."
translation: fr/guides/jellyfin-saccade/
---

# Jellyfin stutters when the torrents run

The picture freezes. Someone on the sofa turns to look at you. You stop
qBittorrent and the film starts again: the trial was short.

The torrents did it, granted. But they have two ways of doing it: they keep
the disk busy, or they fill the line. The cure for one does little for the
other, so ask the disk first.

## 🩺 Ask the disk

On the machine that holds the films, while the picture stutters:

```bash
iostat -x 2
```

`iostat` comes with the `sysstat` package. Skip the first table: it averages
everything since the machine started. In the next ones, find the line of the
disk where the films live, then its last column, named `%util`: the share of
the time it had something to do.

| `%util` | The film | The culprit |
|---|---|---|
| ≈ 100 | stutters at home too | [the disk](#-if-it-is-the-disk) |
| low | stutters far away | [the line](#-if-it-is-the-line) |
| low | stutters at home too | neither |

In the last case, look at Jellyfin itself: its dashboard says whether it is
transcoding.

A single hard drive tells the truth here. An SSD or a RAID can show 100 and
still have room, since it answers several requests at once.

## 💽 If it is the disk

It is being asked for the film and for fifty other things at the same time.
[Why that hurts so much](one-disk-two-readers.md) is a story of its own.
Before installing anything, you can:

- **Give the downloads another disk.** In qBittorrent, *Options > Downloads >
  Keep incomplete torrents in*, then a folder on that one. The disk of the
  films gets each file once, whole, instead of crumbs for hours.
- **Move the big chores to the night.** Jellyfin's library scan reads the
  same disk. *Dashboard > Scheduled Tasks > Scan Media Library*.
- **Press the turtle**, the small speedometer at the bottom of qBittorrent. It
  switches to the alternative speed limits, which you set in *Options >
  Speed*. Avoid `0`: qBittorrent reads it as "unlimited". Press before the
  film, press again after. The second one is the one you forget.
- **Buy a second disk.** Most forum threads end there. It works, and it costs
  a disk.

Do not stop the torrents themselves: [it costs them more than it
seems](throttle-qbittorrent.md#-why-not-just-pause).

## 🐢 Or let someone else press the turtle

That is what Waitarr does. It presses when a film starts, then again three
minutes after the last one ends, without forgetting the second time.

[Setting it up](throttle-qbittorrent.md) is simple: one container, one
configuration!

## 🌐 If it is the line

At home, all is well. It is the friend you opened your library to who watches
the little wheel spin: their film and your torrents leave by the same door,
and it is narrow.

Start with a permanent upload limit in qBittorrent, a little under what your
line can send. If you would rather have the limit follow the viewers,
[speedrr](https://github.com/itschasa/speedrr) and
[qbt-flow](https://github.com/smit-p/qbt-flow) mind the door: the more
viewers, the fewer torrents get through.

Waitarr lends a hand in passing, since it slows uploads too.
