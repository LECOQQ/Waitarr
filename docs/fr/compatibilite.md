---
title: "Versions de Jellyfin et de qBittorrent testées avec Waitarr"
description: "Les versions de Jellyfin, de qBittorrent et de Python avec lesquelles Waitarr a été éprouvé, comment chacune l'a été, et ce qui se passe avec une plus récente."
lang: fr
translation: COMPATIBILITY/
translates: COMPATIBILITY.md 2073597fbc14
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
| qBittorrent | 5.1.0 | 5.1.0 (API Web 2.11.4) | En lecture seule, contre deux vraies instances (en production, en mode observation) |
| qBittorrent | 5.1.0 | 5.1.4 (API Web 2.11.4) | En lecture et en écriture, `make test-docker` (image par défaut), conteneur `linuxserver/qbittorrent` jetable, amd64 |
| qBittorrent | 5.1.0 | 5.1.0 (API Web 2.11.4) | En lecture et en écriture, `make test-docker` avec l'image 5.1.0 ci-dessous, amd64 |
| Python | 3.12 | 3.12, 3.13, 3.14, 3.15 | CI (`make ci`) ; l'image, le test d'intégration et la publication utilisent 3.15 |
| Image | | amd64, arm64 | La CI construit amd64 sur les pull requests, les deux sur `main` et à chaque version ; exécution testée sur amd64 |

- **Testé** : éprouvé pour de vrai, à cette version exacte.
- **Supposé** : tout ce qui est plus récent que le minimum. Waitarr écrit un
  avertissement au journal.
- **Hors tableau** : tout ce qui est plus ancien que le minimum. Waitarr écrit
  un avertissement en majuscules.

Ce qui a été observé sur Jellyfin 12.2.0 pour les tâches est dans l'[ADR
0013](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0013-suspend-jellyfin-tasks.md),
*Facts probed*. `make test-live` lit `/ScheduledTasks` et les quatre clés par
défaut (`GET` seulement). L'arrêt et la relance sont éprouvés à la main et
contre un faux serveur, jamais contre une vraie médiathèque en CI.

Waitarr n'utilise que ces API : `/Sessions`, `/System/Info/Public`,
`/Library/VirtualFolders` et `/ScheduledTasks` de Jellyfin (en lecture),
`DELETE` et `POST` sur `/ScheduledTasks/Running/{Id}` (arrêter et lancer une
tâche, en mode actif seulement), puis `transfer/speedLimitsMode`,
`transfer/setSpeedLimitsMode` (API Web 2.8.14 et suivantes) et
`app/preferences` de qBittorrent.

## 🔁 Vérifier vous-même

```bash
waitarr check                       # versions, sessions, état actuel ; n'écrit jamais
make test-docker                    # l'écriture, contre un qBittorrent 5.1.4 jetable
WAITARR_QBIT_IMAGE=linuxserver/qbittorrent:<tag> make test-docker   # une autre version
```

L'essai en 5.1.0 a utilisé
`linuxserver/qbittorrent:5.1.0@sha256:ca6325989299ff807ab94c9505c138b6cadfe8a77c4ef14c5690094cbbe40d7d`
(27/10/2026) ; l'image par défaut est fixée dans
`tests/integration/qbit_container.py`.

La vérification du démarrage fait foi : elle est dans
`src/waitarr/compatibility.py`. N'y ajoutez une version qu'après l'avoir
éprouvée pour de vrai.
