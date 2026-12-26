---
title: "Tous les réglages de Waitarr : variables, fichier TOML, valeurs par défaut"
description: "La référence de la configuration de Waitarr : les variables Compose, le fichier TOML, les limites du bridage, les utilisateurs et bibliothèques ignorés, le webhook, l'état de santé."
lang: fr
translation: CONFIGURATION/
translates: CONFIGURATION.md 65e65887e87c
---

# Configuration

Waitarr lit les variables d'environnement, puis un fichier TOML, puis les
valeurs par défaut (voir [Priorité](#-priorité)). Le cas courant (un Jellyfin,
un ou plusieurs qBittorrent) se passe de fichier : voir [Avec Compose
seul](#-avec-compose-seul). Le fichier TOML sert aux cas avancés. Les secrets
viennent de l'environnement ou de fichiers, jamais du fichier TOML : Waitarr
refuse d'y lire un `password`, un `api_key`, un `apikey` ou un `token`.

Le fichier est cherché dans `--config`, sinon dans `$WAITARR_CONFIG`, sinon
dans `./waitarr.toml`. L'image fixe `WAITARR_CONFIG=/config/waitarr.toml`.
`waitarr check` le valide et lit chaque service une fois, sans rien écrire.

## 🔀 Priorité

Pour chaque clé qui a une variable : **la variable, puis le fichier, puis la
valeur par défaut**. Une variable vide compte comme absente : le
`WAITARR_MODE=${WAITARR_MODE:-}` du fichier Compose d'exemple laisse donc la
main à `waitarr.toml` tant que `.env` ne la remplit pas. Les secrets suivent
la même règle : si `WAITARR_<NAME>_PASSWORD` est vide, c'est son `_FILE` qui
compte.

## 🐳 Avec Compose seul

| Variable | Rôle |
| --- | --- |
| `WAITARR_JELLYFIN_URL` | Adresse de Jellyfin. Définit la source nommée `jellyfin` (sa clé est `WAITARR_JELLYFIN_API_KEY`). |
| `WAITARR_QBIT_INSTANCES` | Noms des instances de qBittorrent, séparés par des virgules ou des espaces (`main,seedbox`). La liste remplace les `[[targets]]` du fichier ; une entrée du même nom dans le fichier fournit les clés que les variables ne donnent pas. |
| `WAITARR_<NAME>_URL` | Adresse de l'interface web de cette instance ; elle l'emporte aussi sur l'`url` d'une entrée `[[targets]]` de ce nom. |
| `WAITARR_<NAME>_USERNAME` | Utilisateur de l'interface web (`admin` par défaut pour une instance définie par des variables). |
| `WAITARR_<NAME>_PASSWORD` | Mot de passe de l'interface web (ou `_FILE`). |
| `WAITARR_<NAME>_THROTTLE_DOWNLOAD` / `_UPLOAD` | Limites propres à l'instance, les deux ou aucune. |

Quand `WAITARR_JELLYFIN_URL` et `WAITARR_QBIT_INSTANCES` sont toutes deux
données, le fichier peut manquer. S'il existe, une variable l'emporte sur la
clé correspondante.

## 🗂️ Réglages généraux

| Clé | Par défaut | Variable | Rôle |
| --- | --- | --- | --- |
| `mode` | `"active"` | `WAITARR_MODE` | `active` bride pendant une lecture ; `observe` écrit dans le journal ce qu'il ferait, sans rien toucher. |
| `poll_interval` | `"15s"` | `WAITARR_POLL_INTERVAL` | Intervalle entre deux lectures des sources et des cibles. Au moins `1s`. |
| `state_file` | `"waitarr-state.json"` | `WAITARR_STATE_FILE` | Ce que Waitarr a changé, pour pouvoir le rendre après un redémarrage. Relatif au dossier de travail (`/data` dans l'image). |
| `restore_on_exit` | `true` | | Tout rendre à l'arrêt (SIGTERM ou Ctrl-C). |
| `log_level` | `"INFO"` | `WAITARR_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING` ou `ERROR`. |

Durées : `"15s"`, `"3m"`, `"1h30m"`, ou un nombre de secondes.
Débits : `"1KiB"`, `"512KiB"`, `"2MiB"` (par seconde), ou un nombre d'octets
par seconde.

## 🎯 `[policy]`

| Clé | Par défaut | Variable | Rôle |
| --- | --- | --- | --- |
| `strategy` | `"global"` | | La seule stratégie : brider toutes les cibles tant qu'une lecture compte. |
| `release_after` | `"3m"` | `WAITARR_RELEASE_AFTER` | Délai entre la dernière lecture qui compte et le retour du débit. À allonger (`"10m"`) si choisir le film suivant prend souvent plus de temps : Jellyfin ne dit pas que quelqu'un parcourt la médiathèque ([ADR 0014](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0014-no-anticipation-from-sessions.md)). |
| `users` | `[]` | `WAITARR_USERS` | Seuls ces utilisateurs de Jellyfin comptent. Vide : tout le monde. |
| `ignore_users` | `[]` | `WAITARR_IGNORE_USERS` | Ces utilisateurs ne comptent jamais. |
| `ignore_devices` | `[]` | `WAITARR_IGNORE_DEVICES` | Les sessions de ces appareils ne comptent jamais. |
| `ignore_clients` | `[]` | `WAITARR_IGNORE_CLIENTS` | Les sessions de ces applications (par exemple `"Finamp"`, `"Jellyfin Web"`) ne comptent jamais. |
| `media_types` | `[]` | `WAITARR_MEDIA_TYPES` | Seuls ces types de médias comptent (`"Movie"`, `"Episode"`, `"Audio"`…). Vide : tous. |
| `libraries` | `[]` | `WAITARR_LIBRARIES` | Seuls les médias de ces bibliothèques de Jellyfin comptent, par leur nom. Vide : toutes. |
| `ignore_libraries` | `[]` | `WAITARR_IGNORE_LIBRARIES` | Les médias de ces bibliothèques ne comptent jamais (par exemple `"Music"`). |
| `count_paused` | `false` | `WAITARR_COUNT_PAUSED` | Avec `true`, une session en pause maintient le bridage. |
| `start_window` | `"3m"` | `WAITARR_START_WINDOW` | Pendant combien de temps une nouvelle session compte alors qu'elle est annoncée en pause et n'a encore rien lu (les applications s'annoncent souvent en pause pendant qu'elles chargent), et pendant combien de temps un flux en préparation compte avant sa lecture. Ensuite, ou dès que la session a lu quelque chose, `count_paused` décide, et un flux encore en préparation cesse de compter. La fenêtre couvre 3 minutes et `release_after` prolonge le bridage au-delà, ce qui couvre des démarrages allant jusqu'à environ 4 minutes. `"0s"` désactive les deux : une session annoncée en pause suit `count_paused`, un flux en préparation ne compte jamais. Waitarr garde cela en mémoire, session par session : un redémarrage rend sa fenêtre à chacune. |

Une variable de liste se sépare par des virgules
(`WAITARR_IGNORE_CLIENTS=Finamp,Jellyfin Media Player`) et remplace la liste du
fichier ; vide, elle laisse le fichier décider. Une valeur qui ne nomme rien
(`,`) et une chaîne vide dans une liste du fichier (`users = [""]`) sont
refusées.

Un média appartient à toutes les bibliothèques dont un dossier contient son
fichier (des bibliothèques de Jellyfin peuvent partager un dossier). Il est
ignoré si **l'une** de ses bibliothèques est dans `ignore_libraries`, et
retenu par `libraries` si **l'une** d'elles y figure ; `ignore_libraries`
l'emporte sur `libraries`. Les dossiers viennent de `/Library/VirtualFolders`,
lu quand quelque chose joue et au plus toutes les 10 minutes, jamais média par
média. Un fichier hors de toute bibliothèque, ou dont les dossiers n'ont pas
encore pu être lus, n'a pas de bibliothèque.

Une session que le serveur transcode ou remuxe déjà, avant que l'application
n'annonce un média, compte comme un flux en préparation (affiché ainsi dans le
journal, `check` et `/healthz`) tant que la session est vivante : sa dernière
activité date de moins d'une minute, car le travail du serveur peut survivre à
cette activité. Une date absente ou illisible ne compte pas comme vivante, et
l'horloge du serveur Jellyfin doit être juste : avec plus d'une minute de
retard, un vrai flux en préparation serait ignoré. Ce flux ne nomme aucun
média, il est donc retenu sauf si une liste d'autorisation porte sur le média
(`libraries`, `media_types`) ; l'utilisateur et les listes d'exclusion
s'appliquent comme d'habitude. Il se termine avec ce travail du serveur, ou au
bout de `start_window` depuis sa première apparition s'il ne devient jamais
une lecture, puis le délai habituel s'écoule.

Les noms se comparent sans tenir compte des majuscules. Une session sans nom
d'utilisateur (ou sans bibliothèque) est exclue par une liste d'autorisation
et gardée par une liste d'exclusion. Ce choix est expliqué dans l'[ADR
0007](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0007-playback-filter.md).

## 🐢 `[throttle]`

Les limites alternatives appliquées pendant le bridage, par seconde. Les deux
ou aucune. Jamais `0`, que qBittorrent lit comme « illimité ». Modifiables
cible par cible avec `throttle = { download = "...", upload = "..." }`, et
pour toutes avec `WAITARR_THROTTLE_DOWNLOAD` et `WAITARR_THROTTLE_UPLOAD`.

Sans `[throttle]`, ce sont les limites alternatives de chaque instance qui
servent ; Waitarr avertit au démarrage si elles sont illimitées.

## 🌐 `[http]`

| Clé | Par défaut | Rôle |
| --- | --- | --- |
| `listen` | `"0.0.0.0:8778"` | Adresse de `GET /healthz` (`WAITARR_HTTP_LISTEN`). `""` dans le fichier la désactive ; une variable vide est ignorée. |
| `webhook` | `false` | Accepter `POST /hooks/jellyfin` pour lancer un passage sans attendre. |

`/healthz` répond `200` quand le dernier passage est récent et a joint tous les
services, `503` sinon, avec un corps JSON : le mode, les sessions, la
disponibilité et la version de chaque service, la possession, la phase et
l'état de chaque cible, les tâches dont Waitarr a la charge (`tasks`, chacune avec sa
possession et sa phase), les sources dont les tâches ne peuvent pas être lues
(`task_errors`) et celles dont les dossiers de bibliothèques ne peuvent pas
l'être (`libraries_unreadable`, une liste de noms : elle marque le corps sans
toucher au code de réponse).

`phase` dit où en est Waitarr avec une cible ou une tâche ; les deux affichent
`idle` quand il ne tient rien. Une cible affiche `engaging`, `releasing` ou
`resuming` (une écriture qui n'est peut-être pas arrivée), `engaged` (tenue),
et `yielded-blank` ou `yielded-holding` (le bridage d'un humain, sans rien à
rendre, ou avec les limites de Waitarr encore à rendre). Une tâche affiche
`stopping` ou `starting` (une écriture qui n'est peut-être pas arrivée),
`held`, et `yielded` (la décision d'un humain, laissée telle quelle). En mode
observation, `would-engage` (cible) et `would-hold` (tâche) disent ce que
l'écriture aurait fait. Les cas sont dans l'[ADR
0003](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0003-ownership-state-machine.md)
pour les cibles et l'[ADR
0013](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0013-suspend-jellyfin-tasks.md)
pour les tâches.

Qui regarde quoi (utilisateur, titre, appareil, application) et les versions
de Waitarr et des services ne figurent dans le corps que pour une requête qui
porte `WAITARR_WEBHOOK_TOKEN`, dans l'en-tête `X-Waitarr-Token` ;
`waitarr status` l'envoie quand cette variable est donnée. Tout autre
demandeur reçoit la source et l'état de pause de chaque session, aucune
version, et les messages d'erreur sans l'adresse des services. Sans jeton
défini, le détail n'est jamais servi.

Pour le webhook, installez l'extension *Webhook* de Jellyfin et ajoutez une
destination *Generic* vers `http://<waitarr>:8778/hooks/jellyfin`, sur
*Playback Start* et *Playback Stop*. Si `WAITARR_WEBHOOK_TOKEN` est défini,
envoyez-le dans l'en-tête `X-Waitarr-Token` ou par `?token=`. Le corps est
ignoré : le webhook ne fait que réveiller la boucle ([ADR
0010](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0010-polling-first-webhook-as-nudge.md)).

Une fois le webhook activé, Waitarr vérifie au démarrage que l'extension est
active et, une fois par exécution, avertit dans le journal quand une lecture
trouvée par l'interrogation n'a pas eu de webhook dans les 30 s ; un jeton
refusé est signalé au plus une fois par minute. Ce ne sont que des lignes de
journal.

## 🔔 `[notify]`

| Clé | Par défaut | Rôle |
| --- | --- | --- |
| `failure_threshold` | `2` | Échecs consécutifs d'un service avant une notification : lectures échouées et, pour une cible, écritures refusées. Lectures et écritures se comptent à part, chaque compteur n'étant remis à zéro que par sa propre réussite. |
| `healthchecks_interval` | `"60s"` | Temps minimal entre deux signaux de bonne santé. |

Destinations, par l'environnement seulement (chacune accepte aussi `_FILE`) :

| Variable | Effet |
| --- | --- |
| `WAITARR_NOTIFY_WEBHOOK_URL` | POST de `{"source", "event", "title", "message"}` en JSON, à la panne et au rétablissement. |
| `WAITARR_NOTIFY_NTFY_URL` | Publication sur l'adresse d'un sujet ntfy (`https://ntfy.sh/<topic>`). |
| `WAITARR_NOTIFY_NTFY_TOKEN` | Jeton d'accès d'un sujet ntfy protégé. |
| `WAITARR_HEALTHCHECKS_URL` | Adresse de ping Healthchecks : succès après un passage sain, `/fail` quand la santé se dégrade. |

## 🎬 `[[sources]]`

| Clé | Rôle |
| --- | --- |
| `name` | Lettres minuscules, chiffres, `-`, `_` ; 32 caractères au plus, une lettre ou un chiffre en tête ; unique parmi les sources et les cibles. Ni `healthchecks`, ni un nom dont les variables sont déjà un réglage (`notify-webhook`, `notify-ntfy`). |
| `type` | `"jellyfin"`. |
| `url` | Adresse, par exemple `http://jellyfin:8096`. |
| `timeout` | Délai maximal d'une requête (`"10s"` par défaut). |
| `api_key_file` | Chemin d'un fichier qui contient la clé d'API. |
| `suspend_tasks` | Arrêter les tâches planifiées lourdes de Jellyfin pendant le bridage (`true` par défaut ; `WAITARR_<NAME>_SUSPEND_TASKS`). |
| `tasks` | Les tâches à suspendre, par leur `Key` (liste par défaut plus bas ; `WAITARR_<NAME>_TASKS`, séparées par des virgules). |

Clé d'API : `WAITARR_<NAME>_API_KEY`, ou un fichier nommé par
`WAITARR_<NAME>_API_KEY_FILE` ou `api_key_file`. Créez-la dans Jellyfin,
*Tableau de bord > Clés API* : une clé du tableau de bord voit toutes les
sessions.

### Tâches planifiées

Pendant le bridage (même demande, même `release_after`, même filtre de
lectures), Waitarr arrête chaque tâche de la liste qu'il trouve en cours, y
compris celle que le calendrier ou une personne vient de lancer : Jellyfin ne
les distingue pas. À la fin du bridage, il relance chaque tâche qu'il a
arrêtée, si rien ne l'a lancée entre-temps. Une tâche repart de zéro.

Les `tasks` par défaut, par leur `Key` (le tableau de bord affiche des noms
traduits) : `RefreshLibrary` (l'analyse de la médiathèque),
`TaskExtractMediaSegments`, `RefreshChapterImages` et
`RefreshTrickplayImages`. Waitarr ne touche jamais aux autres. Une clé que
Jellyfin ne connaît pas (une extension absente) donne un avertissement au
démarrage et dans `waitarr check`, jamais une erreur.

Avec `suspend_tasks = false`, rien n'est arrêté ; les tâches de la liste vues
en cours pendant le bridage sont tout de même notées au journal. La clé d'API
doit appartenir à un administrateur : toutes les routes des tâches répondent
403 au jeton d'un simple utilisateur.

Quand Waitarr laisse la main ([ADR
0013](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0013-suspend-jellyfin-tasks.md)) :
une tâche que Waitarr a arrêtée et retrouve en cours a été lancée par une
personne, elle continue. Si une clé quitte `tasks`, ou si `suspend_tasks`
passe à `false`, alors que Waitarr a la charge de la tâche, elle est quand même
relancée à la fin du bridage. Si une source est retirée du fichier alors que
Waitarr a la charge de tâches chez elle, il refuse de démarrer : lancez
`waitarr restore --yes` avec le fichier précédent.

Arrêter Waitarr pendant une lecture relance les tâches dont il a la charge
(`restore_on_exit`), comme il rend ses limites à qBittorrent. En mode
observation, rien n'est écrit ; le journal dit `[observe] would stop task ...`.
Si les tâches de Jellyfin ne peuvent pas être lues, aucune ne change et le
bridage continue ; la raison apparaît sous `task_errors` dans `GET /healthz`,
sans rien changer d'autre à sa réponse. Le fichier d'état est au schéma 2 (`tasks` par
source) ; un Waitarr plus ancien le refuse ([ADR
0013](https://github.com/LECOQQ/Waitarr/blob/main/docs/adr/0013-suspend-jellyfin-tasks.md)).

## 🧲 `[[targets]]`

| Clé | Rôle |
| --- | --- |
| `name` | Comme pour les sources. |
| `type` | `"qbittorrent"`. |
| `url` | Adresse de l'interface web, par exemple `http://qbittorrent:8080`. |
| `username` | Utilisateur de l'interface web (ou `WAITARR_<NAME>_USERNAME`). |
| `password_file` | Chemin d'un fichier qui contient le mot de passe. |
| `throttle` | Limites propres à la cible, à la place de `[throttle]`. |
| `timeout` | Délai maximal d'une requête (`"10s"` par défaut). |

Mot de passe : `WAITARR_<NAME>_PASSWORD`, ou un fichier nommé par
`WAITARR_<NAME>_PASSWORD_FILE` ou `password_file`.

`<NAME>` est le `name` de l'entrée en majuscules, où `-` devient `_` : une
cible nommée `seedbox-2` lit `WAITARR_SEEDBOX_2_PASSWORD`.

## 🩺 Vérifications au démarrage

Au démarrage, Waitarr écrit un bloc dans son journal : sa version et son mode,
l'intervalle d'interrogation et le délai de retour, l'adresse de santé, les
filtres de lecture actifs, puis chaque source et chaque cible avec son adresse
(sans identifiants), sa version, le verdict de compatibilité et les tâches de
Jellyfin qu'il suit. Il n'écrit jamais un secret. `GET /healthz` répond avant
ces vérifications : un service muet retarde le bloc, pas l'adresse de santé.

Au démarrage, toutes les heures et dans `waitarr check`, Waitarr lit les
préférences de chaque qBittorrent et signale ce qui laisse du trafic échapper
au bridage. Il ne change jamais ces réglages lui-même.

| Gravité | Réglage | Remède dans qBittorrent |
| --- | --- | --- |
| avertissement | µTP actif (`bittorrent_protocol` à TCP et µTP, ou µTP) et *Appliquer les limites de vitesse au protocole µTP* décoché : les pairs µTP ignorent le bridage | *Options > Vitesse > Paramètres des limites de vitesse* > *Appliquer les limites de vitesse au protocole µTP* |
| remarque | *Appliquer les limites de vitesse aux pairs locaux* décoché : un pair du réseau local lit encore le disque à pleine vitesse | même endroit, *Appliquer les limites de vitesse aux pairs locaux* |
| avertissement | La planification de la vitesse est active : elle actionne le même interrupteur | *Options > Vitesse > Limites de vitesse alternatives* > *Planifier l'utilisation de limites de vitesse alternatives* |

Ces constats figurent sous `warnings` dans `GET /healthz` ; ils ne changent
pas son code de réponse. Le journal les annonce quand ils apparaissent, puis
quand ils ne s'appliquent plus, pas à chaque vérification horaire.

## 🧾 Codes de sortie

| Code | Sens |
| --- | --- |
| `0` | Réussite ; pour `status`, en bonne santé. |
| `1` | Un service a échoué, le fichier d'état n'est pas fiable, ou (pour `run`) quelque chose n'a pas pu être rendu à l'arrêt. `waitarr check` finit aussi ici, avec une ligne `[FAIL]`, quand un service n'annonce pas de version ou en annonce une illisible. |
| `2` | Configuration invalide ; chaque problème est listé. |
