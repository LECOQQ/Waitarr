---
title: "Why a USB hard drive collapses when films and torrents share it"
description: "Measured on a Raspberry Pi NAS: the same USB disk drops from 21 MB/s to 1 or 2 when torrents seed from it. Why it happens, how to check yours, what helps."
translation: fr/guides/un-disque-deux-lecteurs/
---

# One disk, two readers

A hard drive reads the way you read a novel: very well, until someone asks
you to read a second one at the same time, a line here, a line there.

With only the film, its head barely moves and the pages come in order. Add
the torrents, and dozens of strangers each want a paragraph from a different
book. The head spends the evening walking between the shelves. It is never
idle, and so it reads almost nothing.

![Two drawings of the same disk. Above, the film alone: the head follows one continuous track, 21 MB/s. Below, the film and the torrents: the head jumps between scattered pieces, 1 to 2 MB/s for everyone.](../assets/one-head.svg)

## 🏠 And at my place?

The disk is a WD_BLACK P10, a 2.5-inch USB drive sold for game consoles. It
hangs off a Raspberry Pi 4 and holds the films. The copies went over the
network, the way Jellyfin reads:

| The disk | gives |
|---|---|
| copying one big file, torrents stopped | 21 MB/s |
| the same, torrents seeding quietly | 14.5 MB/s |
| the same, torrents keeping it busy 100 % of the time | 0.4 MB/s |

In those bad minutes, the disk gave 1 to 2 MB/s in all: 6 to 8 reads a second,
100 to 150 ms each. An ordinary film, at 5 Mbit/s, needs 0.6 MB/s. With 0.4, I
was nowhere near.

The bad minutes come and go, mostly in the evening, which does not help to
find the culprit. Nor does the network graph: the torrents were sending a few
megabits a second, next to nothing. But for each byte that left the house,
the disk had read about seven.

## 🔍 Is yours one of these?

Two things make a disk worse at sharing. Neither is on the box.

**A USB bridge without a queue.** A good one passes several requests on, and
the disk serves them in the shortest order. Mine passes one at a time: the
disk never sees who is waiting, like a post office with a single counter and
the door shut.

```bash
lsusb -t
```

`Driver=uas` has the queue. `Driver=usb-storage` has the counter.

**Shingled tracks (SMR).** To fit more on the platter, the tracks overlap
like roof tiles. Reading is fine. Rewriting one tile means lifting its
neighbours, and a download writes tiles all over the roof.

```bash
sudo smartctl -d sat -i /dev/sda | grep TRIM
```

Put your own disk in place of `/dev/sda`; `smartctl` comes with
`smartmontools`. TRIM is an SSD's business. A spinning disk that announces it
is almost certainly shingled. One that says nothing may simply be discreet.

## 🛠️ What helps

- **Fewer writers.** Keep the downloads in progress on another disk, even a
  small old one: *Options > Downloads > Keep incomplete torrents in*.
- **Fewer readers.** Slow the torrents while a film plays. On this same disk,
  their reads stop about twenty seconds after the turtle comes on. That is
  [Waitarr's job](throttle-qbittorrent.md).
- **Fewer chores.** Jellyfin's library scan can wait for the night. If it
  starts during a film, Waitarr stops it and starts it again afterwards.

## 🧱 What slowing down cannot do

A speed limit does not call back what has already arrived. My qBittorrent runs
on another machine and writes to this disk over the network. One evening, with
the turtle on, that machine still held about 670 MB in memory that had to
reach the disk. The disk took them at less than 2 MB/s: six minutes of
writing, during which the film got 0.28 MB/s.

The same goes for a finished download being moved to its final folder, or for
a recheck. Hence the first line of the list above: the best way not to
disturb the disk is still to write somewhere else.

None of this made me buy another NAS. The rest of that argument is in the
[philosophy](https://github.com/LECOQQ/Waitarr/blob/main/PHILOSOPHY.md).
