<!-- translates: README.md 1950dd1933c6 -->
<p align="center">
  <img src="docs/assets/waitarr-logo.png" alt="Logo Waitarr : une tortue dessinée dans un fauteuil de cinéma, avec du pop-corn, devant un bouton lecture" width="200">
</p>

<h1 align="center">Waitarr</h1>

<p align="center">
  <a href="https://github.com/LECOQQ/Waitarr/actions/workflows/ci.yml"><img src="https://github.com/LECOQQ/Waitarr/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-blue.svg" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/image-amd64%20%7C%20arm64-2496ED?logo=docker&logoColor=white" alt="amd64 and arm64">
</p>

<p align="center"><a href="README.md">English</a> · <strong>Français</strong></p>

🍿 **Jellyfin et les torrents sur un Raspberry Pi, sans saccades.**

Quand un film démarre dans Jellyfin, Waitarr bride qBittorrent. Après le
générique, il lui rend son débit. Mon NAS est un Raspberry Pi avec des disques
USB d'occasion ; Waitarr fait en sorte que personne ne s'en aperçoive.

📖 Les guides sont sur [le site du projet](https://lecoqq.github.io/Waitarr/fr/) :
[disque ou réseau ?](https://lecoqq.github.io/Waitarr/fr/guides/jellyfin-saccade/),
[pourquoi un disque USB ne sert pas deux lecteurs](https://lecoqq.github.io/Waitarr/fr/guides/un-disque-deux-lecteurs/).

<p align="center">
  <img src="docs/assets/waitarr-how-it-works.svg" alt="Un film démarre dans Jellyfin ; Waitarr, sur un Raspberry Pi, ralentit qBittorrent sans couper le partage, puis rétablit le débit exactement comme avant trois minutes après l'arrêt du film." width="800">
</p>

L'essentiel est documenté en anglais ; ce fichier couvre l'installation et
les limites.

## 🙋 Est-ce pour vous ?

- Votre serveur multimédia est un Raspberry Pi ou un petit NAS.
- Jellyfin et qBittorrent partagent le même disque.
- Vos films saccadent pendant que vos torrents sont partagés.

## ✅ Avant de commencer

Dans qBittorrent, *Options > Speed > Rate Limits Settings* : cochez *Apply
rate limit to µTP protocol*, sinon les pairs µTP ignorent la limitation
(Waitarr le signale au démarrage).

## 🚀 Installation avec Compose

Copiez ceci dans un `docker-compose.yml` et renseignez les deux URL :

```yaml
services:
  waitarr:
    image: ghcr.io/lecoqq/waitarr:0.4.1 # x-release-please-version
    restart: unless-stopped
    environment:
      TZ: Europe/Paris
      WAITARR_JELLYFIN_URL: http://jellyfin:8096
      WAITARR_JELLYFIN_API_KEY: ${WAITARR_JELLYFIN_API_KEY}
      WAITARR_QBIT_INSTANCES: main # plusieurs : main,seedbox
      WAITARR_MAIN_URL: http://qbittorrent:8080
      WAITARR_MAIN_PASSWORD: ${WAITARR_MAIN_PASSWORD}
      WAITARR_THROTTLE_DOWNLOAD: 1KiB # par seconde ; sans ces deux lignes, les
      WAITARR_THROTTLE_UPLOAD: 1KiB # limites alternatives de qBittorrent
    volumes:
      - waitarr-data:/data
    ports:
      - "127.0.0.1:8778:8778" # endpoint de santé
    stop_grace_period: 30s

volumes:
  waitarr-data:
```

Placez les deux secrets dans un `.env` à côté (`chmod 600 .env`) :

```bash
WAITARR_JELLYFIN_API_KEY=   # Jellyfin : Dashboard > API Keys
WAITARR_MAIN_PASSWORD=      # mot de passe de l'interface web de qBittorrent
```

```bash
docker compose up -d
docker compose exec waitarr waitarr check
docker compose logs -f waitarr
```

Lancez une lecture : la tortue s'active. Vous voulez d'abord voir sans
risque ? Ajoutez `WAITARR_MODE: observe` : Waitarr se contente alors
d'écrire dans ses journaux ce qu'il ferait.

Chaque qBittorrent supplémentaire est un nom dans `WAITARR_QBIT_INSTANCES`,
avec ses propres `WAITARR_<NOM>_URL` et `WAITARR_<NOM>_PASSWORD`. Un exemple
plus complet : [docker-compose.yml](docker-compose.yml) et
[.env.example](.env.example). Toute la configuration (en anglais) :
[docs/CONFIGURATION.md](docs/CONFIGURATION.md).

Image : amd64 et arm64.

## 🚧 Limites

- Tous les torrents d'une instance sont ralentis ; ne ralentir que le disque
  en cours de lecture est prévu.
- Jellyfin et qBittorrent uniquement, pour l'instant. Versions testées :
  [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md).
- Une tâche que Waitarr a arrêtée et qu'une personne a relancée continue de
  tourner jusqu'à la fin du ralentissement ; Jellyfin ne distingue pas un
  démarrage planifié d'un démarrage manuel, donc une tâche lancée pendant une
  lecture est arrêtée.
- Le planificateur de débit de qBittorrent actionne le même interrupteur :
  Waitarr le traite comme une décision humaine et le signale au démarrage.
- Les écritures que les limites ne régissent pas, comme un téléchargement
  terminé déplacé vers son dossier final, atteignent quand même le disque.
  Gardez les téléchargements en cours sur un disque que Jellyfin ne lit pas :
  [ADR 0016](docs/adr/0016-downloads-off-the-media-disk.md).

## ❓ FAQ

**Une lecture sur mon réseau local compte-t-elle ?** Oui. Le disque se moque
de l'endroit où se trouve le spectateur.

**Puis-je laisser la musique de côté ?** Oui. La musique lit peu le disque ;
pour garder les torrents à pleine vitesse pendant qu'elle joue, ajoutez à
l'`environment` du Compose :

```yaml
      WAITARR_IGNORE_LIBRARIES: Music       # le nom de votre bibliothèque dans Jellyfin
      WAITARR_IGNORE_CLIENTS: Finamp        # ou par client, séparés par des virgules
```

Utilisateurs, appareils, clients, types de médias et bibliothèques peuvent
tous être exclus ou ciblés ; voir
[la référence de configuration](docs/CONFIGURATION.md#-policy).

**Et si Waitarr s'arrête pendant la limitation ?** Relancez-le : il rend le
débit. `waitarr restore --yes` le fait sans démarrer le service. Un seul
processus par fichier d'état : un second est refusé.

## 📄 Licence

MIT. Construit sur le `qbit_core` de [qbit-ops](https://github.com/LECOQQ/qbit-ops).
