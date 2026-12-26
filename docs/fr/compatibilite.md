---
title: "Versions de Jellyfin et de qBittorrent testées avec Waitarr"
description: "Les versions de Jellyfin, de qBittorrent et de Python avec lesquelles Waitarr a été éprouvé, comment chacune l'a été, et ce qui se passe avec une plus récente."
lang: fr
translation: COMPATIBILITY/
translates: COMPATIBILITY.md f6fc81e2b205
---

# Compatibilité

Waitarr lit la version de chaque service au démarrage et dit clairement quand
elle sort de ce tableau. Il continue de tourner : une version non testée n'est
pas supposée cassée, seulement non vérifiée.

## ✅ Tableau

| Service | Minimum | Testé exactement | Comment |
| --- | --- | --- | --- |
| Jellyfin | 12.2.0 | 12.2.0 | En lecture seule, contre un vrai serveur (en production, en mode observation) |
| Jellyfin | 12.2.0 | 12.2.0 | Tâches planifiées arrêtées et relancées à la main, contre un conteneur jetable (30/10/2026) |
| Jellyfin | 12.2.0 | 12.4.0, 12.3.0 | `make test-live`, une lecture déclarée, et l'analyse de la médiathèque arrêtée et relancée, contre les conteneurs jetables ci-dessous, amd64 |
| qBittorrent | 5.1.0 | 5.1.0 (API Web 2.11.4) | En lecture seule, contre deux vraies instances (en production, en mode observation) |
| qBittorrent | 5.1.0 | 5.3.1 (API Web 2.16.2) | En lecture et en écriture, `make test-docker` (image par défaut), conteneur `linuxserver/qbittorrent` jetable, amd64 |
| qBittorrent | 5.1.0 | 5.3.0 (API Web 2.16.2), 5.2.4 (API Web 2.15.1), 5.1.4 et 5.1.0 (API Web 2.11.4) | En lecture et en écriture, `make test-docker` avec les images ci-dessous, amd64 |
| Python | 3.12 | 3.12, 3.13, 3.14, 3.15 | CI (`make ci`) ; l'image, le test d'intégration et la publication utilisent 3.15 |
| Image | | amd64, arm64 | La CI construit amd64 sur les pull requests, les deux sur `main` et à chaque version ; exécution testée sur amd64 |

- **Testé** : éprouvé pour de vrai, à cette version exacte.
- **Même série** : un autre correctif d'une version testée, la 5.3.2 après la
  5.3.1. Waitarr le dit, sans avertissement.
- **Supposé** : toute autre série plus récente que le minimum. Waitarr écrit un
  avertissement au journal.
- **Hors tableau** : tout ce qui est plus ancien que le minimum. Waitarr écrit
  un avertissement en majuscules.

Ce qui a été observé sur Jellyfin 12.2.0 pour les tâches est dans l'[ADR
0013](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0013-suspend-jellyfin-tasks.md),
*Facts probed*. Sur la 12.3.0 et la 12.4.0, l'arrêt et la relance de l'analyse
de la médiathèque se sont passés de même, sauf que `Cancelling` a duré 3 à 4
secondes. `make test-live` lit `/ScheduledTasks` et les quatre clés par défaut
(`GET` seulement). L'arrêt et la relance sont éprouvés à la main et contre un
faux serveur, jamais contre une vraie médiathèque en CI.

Waitarr n'utilise que ces API : `/Sessions`, `/System/Info/Public`,
`/Library/VirtualFolders` et `/ScheduledTasks` de Jellyfin (en lecture),
`DELETE` et `POST` sur `/ScheduledTasks/Running/{Id}` (arrêter et lancer une
tâche, en mode actif seulement), puis `transfer/speedLimitsMode`,
`transfer/setSpeedLimitsMode` (API Web 2.8.14 et suivantes) et
`app/preferences` de qBittorrent.

## 🔁 Vérifier vous-même

```bash
waitarr check                       # versions, sessions, état actuel ; n'écrit jamais
make test-docker                    # l'écriture, contre un qBittorrent 5.3.1 jetable
WAITARR_QBIT_IMAGE=linuxserver/qbittorrent:<tag> make test-docker   # une autre version
```

L'image par défaut est fixée dans `tests/integration/qbit_container.py`. Les
autres versions ont tourné sur celles-ci :

- 5.3.0, le 26/12/2026 :
  `linuxserver/qbittorrent:5.3.0@sha256:a8083a3337a175e84374e3c8cf34ab76566c54502a2e8580e53b6deaa5b2f619`
- 5.2.4, le 26/12/2026 :
  `linuxserver/qbittorrent:5.2.4@sha256:1ea873647c43d566f251a7122aee330b184509c57ee3257ed19f62dac0f8f24b`
- 5.1.4, le 26/12/2026 :
  `linuxserver/qbittorrent:5.1.4@sha256:c9990949e968e99333f47f49da7d16e81ba6e1469c8c46807a65b984c9e8b6ff`
- 5.1.0, le 27/10/2026 :
  `linuxserver/qbittorrent:5.1.0@sha256:ca6325989299ff807ab94c9505c138b6cadfe8a77c4ef14c5690094cbbe40d7d`

Et Jellyfin sur celles-ci, le 26/12/2026 :

- 12.4.0 :
  `jellyfin/jellyfin:12.4@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`
- 12.3.0 :
  `jellyfin/jellyfin:12.3@sha256:2038fe038ab3876a80f6e7b7e0aef6607b032c7dc0c9b3ad3296d0b2eba3bbb5`

Pour la vérification au démarrage, c'est `src/waitarr/compatibility.py` qui
fait foi. N'y ajoutez une version qu'après l'avoir
éprouvée pour de vrai.
