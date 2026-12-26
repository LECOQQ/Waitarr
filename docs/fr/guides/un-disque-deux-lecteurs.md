---
title: "Pourquoi un disque USB s'effondre quand films et torrents le partagent"
description: "Mesuré sur un NAS Raspberry Pi : le même disque USB passe de 21 Mo/s à 1 ou 2 quand les torrents le lisent. Pourquoi, comment reconnaître le vôtre, ce qui aide."
lang: fr
translation: guides/one-disk-two-readers/
---

# Un disque, deux lecteurs

Un disque dur lit comme vous lisez un roman : très bien, jusqu'à ce qu'on
vous demande d'en lire un second en même temps, une ligne ici, une ligne là.

Avec le film seul, sa tête bouge à peine et les pages viennent dans l'ordre.
Ajoutez les torrents : des dizaines d'inconnus réclament chacun un
paragraphe d'un livre différent. La tête passe la soirée à marcher entre les
rayons. Elle ne s'arrête jamais et, par conséquent, ne lit presque rien.

![Deux dessins du même disque. En haut, le film seul : la tête suit une piste continue, 21 Mo/s. En bas, le film et les torrents : la tête saute entre des morceaux dispersés, 1 à 2 Mo/s pour tout le monde.](../../assets/one-head.fr.svg)

## 🏠 Et de mon côté ?

Le disque est un WD_BLACK P10, un 2,5 pouces USB vendu pour les consoles de
jeu. Il pend au bout d'un Raspberry Pi 4 et garde les films. Les copies sont
passées par le réseau, comme les lectures de Jellyfin :

| Le disque | donne |
|---|---|
| copie d'un gros fichier, torrents arrêtés | 21 Mo/s |
| la même, torrents en partage tranquille | 14,5 Mo/s |
| la même, torrents qui l'occupent à 100 % | 0,4 Mo/s |

Dans ces mauvaises minutes, le disque donnait 1 à 2 Mo/s en tout : 6 à 8
lectures par seconde, 100 à 150 ms chacune. Un film ordinaire, à 5 Mbit/s,
demande 0,6 Mo/s. Avec 0,4, j'étais loin du compte.

Les mauvaises minutes vont et viennent, surtout le soir, ce qui n'aide pas à
trouver le coupable. Le graphe du réseau non plus : les torrents envoyaient
quelques mégabits par seconde, trois fois rien. Mais pour chaque octet sorti de
la maison, le disque en avait lu environ sept.

## 🔍 Le vôtre en fait-il partie ?

Deux choses rendent un disque plus mauvais au partage. Aucune n'est écrite
sur la boîte.

**Un pont USB sans file d'attente.** Un bon pont transmet plusieurs demandes,
que le disque sert dans le meilleur ordre. Le mien n'en passe qu'une à la
fois : le disque ne voit jamais qui attend, comme un bureau de poste à guichet
unique, porte fermée.

```bash
lsusb -t
```

`Driver=uas` a la file d'attente. `Driver=usb-storage` a le guichet.

**Des pistes en tuiles (SMR).** Pour en loger davantage, les pistes se
chevauchent comme les tuiles d'un toit. Lire ne pose pas de souci. Réécrire
une tuile oblige à soulever ses voisines, or un téléchargement écrit des
tuiles sur tout le toit.

```bash
sudo smartctl -d sat -i /dev/sda | grep TRIM
```

Mettez votre disque à la place de `/dev/sda` ; `smartctl` vient avec
`smartmontools`. Le TRIM est une affaire de SSD. Un disque à plateaux qui
l'annonce est presque à coup sûr en tuiles. Celui qui ne dit rien est peut-être
seulement discret.

## 🛠️ Ce qui aide

- **Moins d'écrivains.** Gardez les téléchargements en cours sur un autre
  disque, même petit, même vieux : *Options > Téléchargements > Conserver les
  torrents incomplets sous*.
- **Moins de lecteurs.** Ralentissez les torrents pendant un film. Sur ce même
  disque, leurs lectures s'arrêtent une vingtaine de secondes après la
  tortue. C'est [le métier de Waitarr](brider-qbittorrent.md).
- **Moins de corvées.** L'analyse de la médiathèque peut attendre la nuit. Si
  elle démarre pendant un film, Waitarr l'arrête, puis la relance après.

## 🧱 Ce que ralentir ne peut pas faire

Une limite de vitesse ne rappelle pas ce qui est déjà arrivé. Mon qBittorrent
tourne sur une autre machine, qui écrit sur ce disque par le réseau. Un soir,
la tortue allumée, cette machine gardait encore environ 670 Mo en mémoire, à
écrire sur le disque. Le disque les prenait à moins de 2 Mo/s : six minutes
d'écriture, pendant lesquelles le film recevait 0,28 Mo/s.

Même chose pour un téléchargement fini qu'on déplace vers son dossier, ou
pour une vérification. D'où la première ligne de la liste ci-dessus : la
meilleure façon de ne pas déranger le disque reste d'écrire ailleurs.

Rien de tout cela ne m'a fait acheter un autre NAS. La suite du raisonnement
est dans la [philosophie](https://github.com/LECOQQ/Waitarr/blob/main/PHILOSOPHY.md)
du projet, en anglais.
