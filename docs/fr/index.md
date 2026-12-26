---
title: "Brider qBittorrent pendant une lecture Jellyfin, pour des films sans saccades"
description: "Waitarr ralentit vos torrents dès qu'un film démarre dans Jellyfin, puis leur rend leur débit après le générique. Pour un Raspberry Pi, un disque USB, un petit NAS."
lang: fr
template: home.html
translation: .
---

# Le film commence. Les&nbsp;torrents attendront.

Waitarr surveille Jellyfin. Quand quelqu'un appuie sur lecture, il met
qBittorrent au pas, pour que le disque n'ait plus que le film à servir. Trois
minutes après le générique, les torrents retrouvent leur débit, exactement
comme avant.

![Une soirée en deux lignes. Dans Jellyfin, un film joue du début au générique. Dans qBittorrent, le débit est haut avant le film, tombe à un filet quand il démarre, puis remonte trois minutes après sa fin. Les torrents restent connectés tout du long.](../assets/evening.fr.svg)

Mon NAS est un Raspberry Pi avec des disques USB d'occasion. Personne ne
l'a conçu pour servir de cinéma. Waitarr fait en sorte que ça ne se voie pas.

## Qu'est-ce qui vous amène ?

| Vous avez | Lisez |
|---|---|
| un film qui saccade | [Disque ou réseau ?](guides/jellyfin-saccade.md) |
| un film ce soir | [Brider qBittorrent](guides/brider-qbittorrent.md) |
| un disque USB fatigué | [Un disque, deux lecteurs](guides/un-disque-deux-lecteurs.md) |
| des goûts particuliers | [Configuration](configuration.md) |

## Règlement de la salle

**On ne met personne dehors.** Un torrent ralenti garde ses pairs et sa
place dans l'essaim. Un torrent en pause perd les deux.

**Votre main l'emporte.** Changez vous-même les limites de vitesse et Waitarr
s'efface jusqu'à la fin du film.

**Dans le doute, rien ne bouge.** Si Jellyfin ou qBittorrent ne répond plus,
Waitarr laisse tout en l'état.

## Installer

Un seul conteneur, pour amd64 et arm64. Il demande deux adresses et deux
secrets ; [le guide](guides/brider-qbittorrent.md) donne le fichier Compose.

```bash
docker compose up -d
docker compose exec waitarr waitarr check
```

Vous préférez voir avant de faire confiance ? Avec `WAITARR_MODE: observe`,
il écrit dans son journal ce qu'il aurait fait. Dans ce mode, il ne peut
toucher à rien, même par erreur.

## Aller plus loin

- [Configuration](configuration.md) : chaque réglage, sa valeur par défaut, sa variable s'il en a une.
- [Compatibilité](compatibilite.md) : les versions de Jellyfin et de qBittorrent testées.
- [Philosophie](https://github.com/LECOQQ/Waitarr/blob/main/PHILOSOPHY.md) : pourquoi il existe, ce qu'il refuse de faire (en anglais).
- [Le code et les issues](https://github.com/LECOQQ/Waitarr) sur GitHub.
