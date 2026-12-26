---
title: "Brider automatiquement qBittorrent pendant une lecture Jellyfin"
description: "Un conteneur active les limites alternatives de qBittorrent quand un film démarre dans Jellyfin, puis remet les vôtres. Le fichier Compose, les vérifications, les réglages."
lang: fr
translation: guides/throttle-qbittorrent/
---

# Brider qBittorrent pendant une lecture Jellyfin

En bas de la fenêtre de qBittorrent, il y a un petit compteur de vitesse. Un
clic et tous les torrents ralentissent. Ici, on l'appelle la tortue. Il ne lui
manque que quelqu'un pour cliquer quand le film commence.

## 🧭 Avant de commencer

- Dans qBittorrent, *Options > Vitesse > Paramètres des limites de vitesse*,
  cochez *Appliquer les limites de vitesse au protocole µTP*. Beaucoup de
  pairs parlent µTP ; sans cette case, la tortue ne les concerne pas.
- Dans Jellyfin, *Tableau de bord > Clés API*, créez une clé.
- Gardez sous la main le mot de passe de l'interface web de qBittorrent. Si
  votre utilisateur n'est pas `admin`, vous ajouterez plus bas une ligne
  `WAITARR_MAIN_USERNAME`.

Waitarr est testé avec Jellyfin 12.2 à 12.4 et qBittorrent 5.1 à 5.3
([le détail](../compatibilite.md)). Sur une série plus récente, il affiche
`[WARN]`, puis fait son travail.

## 🚀 Installer

Un `docker-compose.yml` :

```yaml
services:
  waitarr:
    image: ghcr.io/lecoqq/waitarr:0.4.3 # x-release-please-version
    restart: unless-stopped
    environment:
      TZ: Europe/Paris
      WAITARR_JELLYFIN_URL: http://jellyfin:8096
      WAITARR_JELLYFIN_API_KEY: ${WAITARR_JELLYFIN_API_KEY}
      WAITARR_QBIT_INSTANCES: main # plusieurs : main,seedbox
      WAITARR_MAIN_URL: http://qbittorrent:8080
      WAITARR_MAIN_PASSWORD: ${WAITARR_MAIN_PASSWORD}
      WAITARR_THROTTLE_DOWNLOAD: 1KiB # par seconde ; jamais 0 (illimité)
      WAITARR_THROTTLE_UPLOAD: 1KiB
    volumes:
      - waitarr-data:/data
    stop_grace_period: 30s # le temps de rendre le débit

volumes:
  waitarr-data:
```

Les noms `jellyfin` et `qbittorrent` marchent si les trois conteneurs
partagent un réseau Docker. Sinon, écrivez des adresses :
`http://192.168.1.10:8096`.

Les deux secrets vont dans un `.env` à côté, lisible par vous seul
(`chmod 600 .env`) :

```bash
# Jellyfin : Tableau de bord > Clés API > +
WAITARR_JELLYFIN_API_KEY=
# Le mot de passe de la page web de qBittorrent
WAITARR_MAIN_PASSWORD=
```

Démarrez-le, puis demandez-lui ce qu'il voit :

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

## 🍿 Lancer un film

```bash
docker compose logs -f waitarr
```

```text
main: throttle (alternative limits on: 1 KiB/s down / 1 KiB/s up) -- alice playing "Big Buck Bunny" (Living room on Jellyfin Android TV).
```

Waitarr regarde Jellyfin toutes les quinze secondes. Une fois la tortue
allumée, les torrents envoient encore ce qu'ils avaient promis : sur mon NAS,
le disque est libre une vingtaine de secondes plus tard.

Après le générique, il attend trois minutes, au cas où il y aurait un autre
épisode :

```text
main: release, restoring the state found before (alternative mode off, limits 10 KiB/s down / 10 KiB/s up) -- no counted playback for 3m1s.
```

Jellyfin a ses propres corvées : l'analyse de la médiathèque, les images des
chapitres, les aperçus de la barre de lecture, les segments. Si l'une d'elles
tourne pendant un film, Waitarr l'arrête, puis la relance après, depuis le
début. `WAITARR_JELLYFIN_SUSPEND_TASKS: "false"` les laisse tranquilles.

## 🤔 Ce que coûte une pause

Mettre en pause, c'est avant tout quitter l'essaim, et donc y perdre sa place.
À la reprise, votre seedbox s'en trouve défavorisée, sur le débit d'envoi comme
sur le choix des pairs.

À 1 Kio/s, les torrents restent en ligne et le disque les entend à peine : lors d'un essai, sur un autre
disque, un partage bridé lisait environ 60 Kio par minute, contre 6,5 Mio par seconde en liberté.

Sur un tracker privé, les torrents devraient donc rester comptés en partage.
Je n'ai pas mesuré comment chaque tracker voit un torrent au pas : surveillez
le vôtre le premier soir.

## 🎚️ L'accorder à vos soirées

À ajouter sous `environment` :

| Votre soirée | La ligne |
|---|---|
| on hésite longtemps entre deux films | `WAITARR_RELEASE_AFTER: 10m` |
| on passe à table au milieu du film | `WAITARR_COUNT_PAUSED: "true"` |
| la musique joue toute la journée | `WAITARR_IGNORE_LIBRARIES: Music` |
| on veut voir avant de faire confiance | `WAITARR_MODE: observe` |
| une seedbox tourne aussi | `WAITARR_QBIT_INSTANCES: main,seedbox` |

`Music` est le nom de votre bibliothèque. La dernière ligne remplace celle que
le fichier contient déjà, et la seedbox a besoin de ses propres
`WAITARR_SEEDBOX_URL` et `WAITARR_SEEDBOX_PASSWORD`. Et si le repas dure plus de
trois minutes sans la deuxième ligne, les torrents reprennent avant vous.

Si quinze secondes sont de trop, l'extension Webhook de Jellyfin peut
réveiller Waitarr à l'instant où un film démarre ; ce réglage-là demande [une
ligne dans un fichier](../configuration.md#-http). Tous les autres sont dans
[Configuration](../configuration.md).

## 🧯 Quand ça ne ralentit pas

- **`waitarr check` affiche un `[FAIL]`.** La ligne nomme le service qui n'a
  pas répondu et dit pourquoi.
- **Certains pairs filent toujours à pleine vitesse.** La case µTP n'est pas
  cochée, ou ils sont sur votre réseau : cochez *Appliquer les limites
  de vitesse aux pairs locaux*, au même endroit.
- **La planification de qBittorrent est active.** Elle actionne le même
  interrupteur. Waitarr la prend pour votre main, donc il s'efface. Gardez
  l'une ou l'autre.
- **La tortue est allumée, le film saccade encore.** Autre chose lit ou
  écrit : un téléchargement fini en route vers son dossier, une vérification.
  [Ce que ralentir ne peut pas faire](un-disque-deux-lecteurs.md#-ce-que-ralentir-ne-peut-pas-faire).
- **Waitarr est mort au milieu d'un film.** Docker le relance. Il se souvient
  de ce qu'il doit, le débit revient après le générique.

## 🧩 Ceux qui font ça aussi

La plupart des outils du coin partagent la bande passante, parce que leurs
spectateurs sont loin. Waitarr protège le disque, parce que les miens sont sur
le canapé. Choisissez d'après ce qui manque en premier :

| Il vous manque | Prenez |
|---|---|
| du débit d'envoi | [speedrr](https://github.com/itschasa/speedrr) ou [qbt-flow](https://github.com/smit-p/qbt-flow) |
| la même chose, dans Jellyfin | [Torrent Throttle](https://github.com/voc0der/jellyfin-plugin-torrent-throttle) |
| une file SABnzbd bien rangée | [throttlarr](https://github.com/newandreas/throttlarr) |
| un second disque | Waitarr |

speedrr et qbt-flow parlent aussi à Plex, Emby et Transmission.
