---
title: "Jellyfin saccade quand les torrents tournent : disque ou réseau ?"
description: "Une commande dit si vos torrents accaparent le disque ou remplissent la ligne. Puis le remède de chaque cas, en commençant par ceux qui ne demandent rien à installer."
lang: fr
translation: guides/jellyfin-stutters/
---

# Jellyfin saccade quand les torrents tournent

L'image se fige. Sur le canapé, quelqu'un se tourne vers vous. Vous arrêtez
qBittorrent et le film repart : le procès aura été court.

Les torrents sont coupables, soit. Mais ils ont deux façons de l'être : ils
occupent le disque, ou ils remplissent la ligne. Le remède de l'un ne fait
pas grand-chose à l'autre, alors interrogez d'abord le disque.

## 🩺 Interroger le disque

Sur la machine qui garde les films, pendant que l'image saccade :

```bash
iostat -x 2
```

`iostat` vient avec le paquet `sysstat`. Sautez le premier tableau : il fait
la moyenne depuis le démarrage de la machine. Dans les suivants, cherchez la
ligne du disque où sont les films, puis sa dernière colonne, nommée `%util`
et représentant la part de temps où il avait quelque chose à faire.

| `%util` | Le film | Le coupable |
|---|---|---|
| ≈ 100 | saccade partout | [le disque](#-si-cest-le-disque) |
| bas | saccade à distance | [la ligne](#-si-cest-la-ligne) |
| bas | saccade partout | ni l'un ni l'autre |

Dans le dernier cas, regardez du côté de Jellyfin : son tableau de bord dit
s'il transcode.

Un disque dur seul dit la vérité. Un SSD ou un RAID peut afficher 100 et
avoir encore de la marge, car il répond à plusieurs demandes à la fois.

## 💽 Si c'est le disque

On lui demande le film et cinquante autres choses en même temps.
[Pourquoi ça lui fait si mal](un-disque-deux-lecteurs.md) est une histoire à
part entière. Avant d'installer quoi que ce soit, vous pouvez :

- **Donner un autre disque aux téléchargements.** Dans qBittorrent, *Options >
  Téléchargements > Conserver les torrents incomplets sous*, puis un dossier
  de cet autre disque. Celui des films reçoit chaque fichier une fois, entier,
  au lieu de miettes pendant des heures.
- **Repousser les corvées à la nuit.** L'analyse de la médiathèque de
  Jellyfin lit le même disque. Elle se règle dans *Tableau de bord > Tâches
  planifiées*.
- **Appuyer sur la tortue**, le petit compteur de vitesse en bas de
  qBittorrent. Elle passe aux limites de vitesse alternatives, à choisir dans
  *Options > Vitesse*. Pas de `0` : qBittorrent y lit « illimité ». On appuie
  avant le film, on appuie après. C'est ce second geste qu'on oublie.
- **Acheter un second disque.** La plupart des fils de forum finissent là.
  Ça marche et ça coûte un disque.

N'arrêtez pas les torrents eux-mêmes : [ça leur coûte plus qu'il n'y
paraît](brider-qbittorrent.md#-ce-que-coûte-une-pause).

## 🐢 Ou laisser quelqu'un d'autre appuyer

C'est ce que fait Waitarr. Il appuie quand un film commence, puis de nouveau
trois minutes après la fin du dernier, sans oublier la seconde fois.

[L'installer](brider-qbittorrent.md) est simple : un seul conteneur, une seule
configuration !

## 🌐 Si c'est la ligne

Chez vous, tout va bien. C'est l'ami à qui vous avez ouvert votre médiathèque
qui regarde tourner le petit rond : son film et vos torrents sortent par la
même porte, et elle est étroite.

Commencez par une limite d'envoi permanente dans qBittorrent, un peu sous ce
que votre ligne sait envoyer. Pour une limite qui suit les spectateurs,
[speedrr](https://github.com/itschasa/speedrr) et
[qbt-flow](https://github.com/smit-p/qbt-flow) règlent le passage : plus il y
a de spectateurs, moins les torrents passent.

Waitarr donne un coup de main au passage, puisqu'il ralentit aussi l'envoi.
