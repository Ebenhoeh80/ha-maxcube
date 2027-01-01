[English](README.md) · [Deutsch](README.de.md) · [Español](README.es.md)

# eQ-3 MAX! Cube — Intégration Home Assistant

[![Sponsor on GitHub](https://img.shields.io/badge/%E2%9D%A4%20Sponsor%20on%20GitHub-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white)](https://github.com/sponsors/Ebenhoeh80)
[![Donate via PayPal](https://img.shields.io/badge/%E2%9D%A4%20Donate-PayPal-00457C.svg?style=for-the-badge&logo=paypal&logoColor=white)](https://www.paypal.com/pool/9p84qTHCFr?sr=wccr)
[![Buy Me a Coffee](https://img.shields.io/badge/%E2%98%95%20Buy%20me%20a%20coffee-FFDD00.svg?style=for-the-badge&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/daneben)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/default)

[![GitHub Release](https://img.shields.io/github/v/release/Ebenhoeh80/ha-maxcube)](https://github.com/Ebenhoeh80/ha-maxcube/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.3+-41BDF5.svg?logo=home-assistant&logoColor=white)](https://www.home-assistant.io)

Une intégration Home Assistant moderne, configurable depuis l'interface, pour le
système de chauffage **eQ-3 / ELV MAX!**. Elle communique **en local** avec la
passerelle LAN **MAX! Cube** d'origine via TCP — le Cube reste dans son état
d'origine (pas de flashage, pas de CUL/CUN, pas de cloud).

Elle remplace, via un config flow, l'intégration `maxcube` obsolète, configurable
uniquement en YAML, fournie avec Home Assistant Core.

> **Statut :** Intégration publique maintenue par la communauté pour Home Assistant 2025.3+. Elle utilise la passerelle LAN locale du Cube et n'a aucune composante cloud. Les appareils pris en charge et les limites explicites figurent sous [Appareils pris en charge](#-appareils-pris-en-charge).

> **Périmètre :** Conservez le port TCP `62910` et le port UDP de découverte `23272` dans un réseau domestique ou VLAN de confiance. L'intégration prend en charge la lecture et des écritures limitées ; l'appairage, les mises à jour du micrologiciel et plusieurs réglages des thermostats muraux ne sont pas pris en charge.

---

## ✨ Fonctionnalités

- **Configuration par l'interface (config flow)** — le Cube est **détecté
  automatiquement** sur votre réseau (son adresse IP est préremplie) ; pas de YAML.
- Entités **Climate** pour les thermostats de radiateur et les thermostats muraux :
  - température cible (pas de 0,5 °C),
  - modes HVAC Auto / Chauffage / Arrêt (Arrêt = mode manuel à 4,5 °C ; Chauffage rétablit la dernière consigne réelle),
  - préréglages Boost, Confort, Eco, Absence,
  - action de chauffage déduite de la position de la vanne,
  - consignes confort/eco et position de la vanne en attributs supplémentaires.
- **Programme de chauffage hebdomadaire** (lecture et écriture) : le programme de chaque thermostat
  est affiché dans l'attribut `schedule` de l'entité climate (pour chaque jour, les consignes avec
  l'heure jusqu'à laquelle chaque température s'applique, avec des demi-degrés exacts), ainsi que
  `scheduled_temperature`, la température que le programme impose à cet instant. Le service
  `maxcube_local.get_schedule` le renvoie comme réponse.
- **Capteurs** : température mesurée par thermostat et ouverture de la vanne (%) pour chaque
  thermostat de radiateur.
- **Capteurs binaires** : contacts de fenêtre et de porte (ouvert/fermé lorsque le Cube le signale,
  sinon `unknown`) et alertes de pile faible par appareil.
- **Diagnostic du Cube** : le **taux d'utilisation radio** (%) et le nombre d'**emplacements mémoire
  libres**, relus à chaque interrogation. Le Cube ne peut utiliser qu'une part limitée du temps radio ;
  à 100 %, il n'envoie aucune commande radio pendant environ une heure. Surveillez donc ce taux
  lorsque vous modifiez beaucoup de réglages.
- **Retrouve le Cube après un changement d'IP** (DHCP) : le Cube est recherché par son numéro de série
  et la nouvelle adresse est enregistrée automatiquement.
- **Service `maxcube_local.reconnect`** : ferme la connexion au Cube et relit toutes les données.
- Le **Cube** apparaît comme appareil central (hub) avec sa version de firmware ; tous les appareils
  y sont regroupés et affectés à leur pièce MAX!.
- **Options** : intervalle d'interrogation réglable (30–600 s).

---

## 🗓️ Programme de chauffage hebdomadaire

Chaque thermostat de radiateur affiche son programme dans l'attribut `schedule` de l'entité climate
et comme réponse de `maxcube_local.get_schedule`. Pour le **modifier**, utilisez
`maxcube_local.set_schedule` sur un ou plusieurs thermostats de radiateur (les thermostats muraux
ne peuvent pas être programmés ici) :

```yaml
action: maxcube_local.set_schedule
target:
  entity_id: climate.kinderzimmer_thermostat_kinderzimmer
data:
  days: [monday, tuesday, wednesday, thursday, friday]
  periods:
    - {until: "05:00", temperature: 17}
    - {until: "08:00", temperature: 21}
    - {until: "17:00", temperature: 18.5}
    - {until: "23:00", temperature: 21}
    - {until: "24:00", temperature: 17}
```

Chaque plage indique la température qui s'applique **jusqu'à** l'heure indiquée ; la dernière plage doit
se terminer à `24:00`. Au maximum sept plages par jour, des heures par pas de 5 minutes, et des
températures en demi-degrés de 4,5 (« arrêt ») à 30,5 (« marche »). Le même programme est écrit pour
chaque jour indiqué ; pour d'autres plages sur d'autres jours, utilisez `by_day` (voir ci-dessous).
Ajoutez `dry_run: true` pour seulement vérifier la requête : rien n'est envoyé au Cube.

- Après l'écriture, l'intégration relit le programme depuis le Cube et indique pour chaque jour si le Cube
  affiche maintenant exactement ce que vous avez demandé : `confirmed`, ou `sent_not_confirmed` lorsque le
  Cube a accepté le message mais affiche encore l'ancien programme. Le Cube ne met à jour sa copie qu'après
  que le thermostat a pris la modification, ce qui prend environ deux minutes ; consultez donc l'attribut
  `schedule` un peu plus tard. Si l'ancien programme est toujours affiché après cinq minutes, un
  avertissement est consigné dans le journal. Un jour refusé par le Cube génère une erreur.
- Chaque jour correspond à un message radio. Le service refuse d'écrire lorsque le Cube a déjà utilisé
  90 % de son temps radio (voir le capteur *Taux d'utilisation radio*).
- Le programme n'a d'effet que lorsqu'un thermostat est en mode **Auto**.
- Le programme hebdomadaire est enregistré par thermostat. Le logiciel MAX! le définit par pièce ; pour
  garder une pièce cohérente, sélectionnez comme cibles tous les thermostats de radiateur de la pièce.

### Périodes différentes selon le jour

`by_day` attribue à chaque jour ses propres plages, au lieu de `days` et `periods` (ne les utilisez pas
ensemble) :

```yaml
action: maxcube_local.set_schedule
target:
  entity_id: climate.kinderzimmer_thermostat_kinderzimmer
data:
  by_day:
    monday: [{until: "24:00", temperature: 17}]
    saturday: [{until: "08:00", temperature: 19}, {until: "24:00", temperature: 21}]
```

### Copier un programme vers d'autres thermostats

`maxcube_local.copy_schedule` copie le programme d'un thermostat de radiateur (`source`) vers d'autres
thermostats de radiateur (`targets`), pour les sept jours ou seulement pour les jours indiqués dans `days` :

```yaml
action: maxcube_local.copy_schedule
data:
  source: climate.kinderzimmer_thermostat_kinderzimmer
  targets: [climate.schlafzimmer_thermostat, climate.gaestezimmer_thermostat]
  days: [saturday, sunday]   # facultatif, par défaut : les sept jours
```

Seuls les jours qui diffèrent du programme d'une cible sont écrits. Avant le premier télégramme radio,
l'intégration estime le temps radio (environ 2,8 % par télégramme, ajouté au taux d'utilisation actuel).
Si le Cube atteignait 90 %, la requête est refusée et rien n'est envoyé. La réponse indique le résultat
par thermostat et par jour (`unchanged`, `confirmed`, `sent_not_confirmed` ou `failed`). La source et les
cibles doivent être des thermostats de radiateur du même Cube.

### Carte du programme hebdomadaire

L'intégration fournit une carte Lovelace pour consulter et modifier le programme : elle apparaît dans le
sélecteur de cartes sous le nom **MAX! Cube weekly programme** (aucune ressource à ajouter à la main ; après
une mise à jour, appuyez sur `Ctrl+Shift+R` pour que le navigateur charge le nouveau fichier).

```yaml
type: custom:maxcube-schedule-card
entity: climate.kinderzimmer_thermostat_kinderzimmer   # facultatif, sinon le premier thermostat est affiché
size: medium                                           # small | medium | large
```

Faites glisser les zones pour modifier les heures, saisissez en dessous la température ou l'heure de fin,
copiez un jour vers d'autres jours et sélectionnez les thermostats dans lesquels écrire. Seuls les thermostats
de radiateur sont listés (les thermostats muraux ne peuvent pas être programmés). Rien n'est envoyé sans
modification, et seuls les jours modifiés sont écrits. **Chaque jour écrit sur chaque thermostat est un message
radio et utilise environ 2,8 % du temps radio du Cube** ; la carte demande donc une confirmation avant d'écrire
sur plus d'un thermostat ou plus de trois jours. Utilisez l'option dry-run pour vérifier un programme sans
l'envoyer. La carte a été proposée par @helpmeifyoucan.

---

## 🌡️ Affichage du thermostat mural

L'affichage d'un thermostat mural montre soit sa consigne (par défaut), soit la température mesurée de la
pièce. Pour chaque thermostat mural, deux boutons permettent de basculer : **Afficher la température de la
pièce** et **Afficher la consigne**. Chaque pression envoie un télégramme radio. Si le Cube est déjà à 90 % de
son temps radio, la pression est refusée. Le Cube ne peut pas signaler le réglage actuel ; l'intégration
n'affiche donc aucun état pour lui. Les thermostats de radiateur n'ont pas ce réglage.

---

## 📦 Prérequis

- Une **passerelle LAN eQ-3 MAX! Cube**, joignable sur votre réseau (port par défaut `62910`).
- Home Assistant **2025.3** ou plus récent.

---

## 🚀 Démarrage rapide (HACS)

1. Dans HACS, recherchez **eQ-3 MAX! Cube** et installez-le.
2. Redémarrez Home Assistant.
3. **Paramètres → Appareils et services → Ajouter une intégration → eQ-3 MAX! Cube**, puis saisissez
   l'adresse IP du Cube (elle est préremplie lorsque le Cube est trouvé automatiquement).

**Contrôle de réussite :** l'entrée d'intégration apparaît et des entités climate ou capteur sont créées pour les appareils du Cube appariés.

Si vous ne le trouvez pas encore dans HACS, ajoutez-le comme dépôt personnalisé : HACS → menu à trois
points → **Dépôts personnalisés**, ajoutez `https://github.com/Ebenhoeh80/ha-maxcube` avec la catégorie
**Integration**, puis installez-le comme indiqué ci-dessus.

(Ou copiez `custom_components/maxcube_local` dans votre dossier `config/custom_components`.)

---

## 🔁 Migration depuis l'intégration héritée

L'intégration `maxcube` intégrée ne se configure qu'en YAML et n'a pas d'entrée de configuration : Home
Assistant ne peut donc rien migrer automatiquement. Comme les deux intégrations génèrent les identifiants
d'entités à partir des **mêmes noms d'appareils du Cube**, votre historique, vos tableaux de bord et vos
automatisations sont conservés si vous effectuez un passage propre :

1. Supprimez le bloc `maxcube:` de `configuration.yaml` → **redémarrez** Home Assistant.
2. Ajoutez cette intégration et saisissez l'IP du Cube.

Les nouvelles entités reprennent les mêmes identifiants `climate.<name>`, et l'historique du recorder
se poursuit. Ajustez dans *Paramètres → Entités* celles qui ne correspondent pas exactement.

---

## ⚠️ Remarques importantes

- **Une seule connexion à la fois.** Le Cube n'accepte qu'un seul client. Fermez l'application MAX! sur
  smartphone — et supprimez l'ancien bloc YAML `maxcube:` — avant d'ajouter cette intégration, sinon la
  configuration échoue avec *Impossible de se connecter*.
- **Indépendante de l'intégration core.** Supprimez d'abord tout bloc `maxcube:` hérité de
  `configuration.yaml` — sinon l'ancienne intégration garde la connexion unique du Cube occupée.
- Le cloud MAX! a été arrêté par eQ-3 en 2023 ; cette intégration ne l'a jamais utilisé.

---

## ⚙️ Configuration

| Paramètre | Où | Signification |
| :--- | :--- | :--- |
| Adresse IP | configuration, ou **Reconfigurer** | Adresse du Cube. Préremplie lorsque le Cube répond à la diffusion de découverte. |
| Port | configuration, ou **Reconfigurer** | Par défaut `62910`. |
| Intervalle d'interrogation | **Configurer** (options), 30–600 s | Fréquence de lecture du Cube. Par défaut 60 s. La lecture est peu coûteuse ; le temps radio est surtout consommé par les écritures de réglages. |

**Le Cube a reçu une nouvelle adresse ?** L'intégration le recherche par son numéro de série et enregistre
elle-même la nouvelle adresse. Si cela ne fonctionne pas, utilisez **⋮ → Reconfigurer** sur l'entrée de
l'intégration et saisissez la nouvelle IP ; les appareils, les noms et l'historique restent.

---

## 🖥️ Appareils pris en charge

| Appareil | Pris en charge |
| :--- | :--- |
| Passerelle LAN MAX! Cube | oui (appareil central, firmware, taux d'utilisation radio, emplacements mémoire libres) |
| Thermostat de radiateur / thermostat+ | oui (climate, température, position de la vanne, pile, programme hebdomadaire en lecture et écriture) |
| Thermostat mural | oui (climate, température, pile ; le programme est affiché, non écrit) |
| Contact de fenêtre / porte | oui (ouvert/fermé lorsqu'il est signalé, pile) |
| Bouton Eco | pas encore |

## 🔧 Fonctions prises en charge

Lecture : température cible et mesurée, mode, préréglages, position de la vanne, état de la fenêtre (`unknown`
lorsque le Cube n'envoie aucun bit d'état), pile, programme hebdomadaire, taux d'utilisation radio, emplacements
mémoire libres. Écriture : température cible, mode HVAC, préréglage, programme hebdomadaire (thermostats de
radiateur). Non prises en charge : appairage d'appareils, modification des températures confort/eco/fenêtre,
mode vacances.

## 🔄 Mise à jour des données

L'intégration interroge le Cube (en local, sans cloud) toutes les 60 s par défaut. Chaque interrogation ouvre
une connexion brève puis la referme, afin que d'autres programmes puissent utiliser le Cube entre-temps. Les
modifications effectuées dans Home Assistant sont envoyées immédiatement et relues lors de l'interrogation
suivante.

**Règle d'utilisation :** attendez au moins 60 secondes entre les commandes adressées à des pièces différentes.
Les commandes radio sont désormais observables : les capteurs de diagnostic et le rapport de diagnostic
téléchargé affichent le résultat `S:`, le taux d'utilisation radio, les emplacements libres et les télégrammes
encore en attente localement. Le Cube ne signale pas la longueur d'une file d'attente. Consultez la
[spécification du protocole](docs/MAX-CUBE-PROTOCOL-SPECIFICATION.md) pour la référence complète des messages,
des champs et des niveaux de confiance, et le [runbook](docs/RUNBOOK.md) pour comparer les codes de pièce
`C:` et `M:` et connaître les questions encore ouvertes.

## 💡 Exemples d'utilisation

- **Chauffer plus tôt la chambre des enfants les jours d'école :** appelez `maxcube_local.set_schedule`
  (voir plus haut) depuis une automatisation ou un script.
- **Signaler une pièce froide :** une automatisation sur `climate.<pièce>` avec une condition de modèle qui
  compare `current_temperature` à `temperature`.
- **Économiser le chauffage en cas d'absence :** réglez le préréglage *Absence* avec `climate.set_preset_mode`
  lorsque tout le monde est parti.

## 🩺 Dépannage

| Problème | Que vérifier |
| :--- | :--- |
| *Impossible de se connecter* lors de la configuration | Fermez l'application MAX! et supprimez l'ancien bloc YAML `maxcube:` : le Cube n'accepte qu'un client. Vérifiez l'IP et le port. |
| Les entités deviennent indisponibles | Le Cube est injoignable. Consultez le capteur **Connectivité** ; donnez au Cube une adresse fixe ou comptez sur la redécouverte automatique. |
| Un thermostat n'affiche aucune température | Les thermostats de radiateur ne signalent la température mesurée qu'en mode Auto/Manuel, et seulement après le premier contact radio. |
| Modification du programme non visible | Le Cube l'affiche après environ deux minutes ; consultez à nouveau l'attribut `schedule`. |
| Écriture refusée (taux d'utilisation radio) | Le Cube a utilisé 90 % de son temps radio. Attendez ; à 100 %, il n'envoie rien pendant environ une heure. |

### Le Cube n'envoie pas de liste d'appareils

Certains Cubes envoient leur liste de pièces et d'appareils vide, ou seulement sous la forme d'un fragment `M:`
incomplet. L'intégration utilise alors la dernière liste enregistrée ; elle est conservée avec l'entrée et
supprimée avec elle. Les noms des pièces et des appareils, ainsi que les appareils appairés depuis, sont repris
dès que le Cube envoie de nouveau une liste complète et lisible. Si l'indication de réparation *MAX! Cube n'envoie
pas de liste d'appareils* persiste, redémarrez le Cube (coupez son alimentation pendant 10 secondes) ou vérifiez
le Cube dans le logiciel MAX!.

Tant que la liste d'appareils est jugée peu fiable, l'intégration ne supprime **aucun** appareil de Home Assistant
automatiquement. Cela empêche qu'un `M:` partiellement lu supprime des thermostats encore appairés. Si un appareil
n'est réellement plus présent sur le Cube, vous pouvez le supprimer vous-même : **Paramètres → Appareils et services
→ sélectionner l'appareil → ⋮ → Supprimer**. Le nettoyage automatique reprend après trois interrogations `M:`
complètes consécutives avec la même liste d'appareils ; les appareils que le Cube ne signale plus alors sont supprimés.

La cause du cas signalé dans la discussion #53 n'est **toujours pas établie** ; l'indication de réparation reste en place.

## 🗑️ Suppression

**Paramètres → Appareils et services → eQ-3 MAX! Cube → ⋮ → Supprimer.** Le Cube et ses appareils disparaissent de
Home Assistant ; rien ne change sur le Cube lui-même. Supprimez ensuite l'intégration dans HACS si vous le souhaitez.

## Sécurité et confidentialité

- Le protocole MAX! n'est pas authentifié ; utilisez le Cube uniquement sur un réseau domestique ou VLAN de confiance et limitez l'accès à ses ports TCP/UDP.
- Cette intégration n'utilise aucun compte cloud ni identifiant et communique uniquement avec le Cube en local.
- Les diagnostics masquent les identifiants et adresses réseau ; vérifiez leur contenu avant partage.
- Signalez les vulnérabilités en privé via [GitHub Security Advisories](https://github.com/Ebenhoeh80/ha-maxcube/security/advisories/new), pas dans une issue publique.

## ⚠️ Limitations connues

- Le Cube n'accepte qu'un seul client à la fois.
- Les thermostats muraux ne peuvent pas être programmés ici, et l'appairage ou la suppression d'appareils nécessite
  le logiciel MAX!.
- Home Assistant ne stocke pas le programme d'un thermostat ; il est lu depuis le Cube.
- Un appareil appairé au Cube apparaît lors de la prochaine interrogation. Un appareil retiré du Cube disparaît de
  Home Assistant après trois listes d'appareils `M:` complètes consécutives avec le même ensemble d'appareils ; tant que
  cette liste est peu fiable, il reste présent et peut être supprimé manuellement.

---

## 🙏 Remerciements

Cette intégration repose sur la bibliothèque
[`maxcube-api`](https://github.com/uebelack/python-maxcube-api).

Sa plateforme climate est **dérivée de l'intégration `maxcube` de Home Assistant Core**, publiée sous licence
Apache 2.0. La mention d'attribution requise et une copie de cette licence figurent dans le fichier
[`NOTICE`](NOTICE).

Le projet communautaire [MassiPi/maxcube](https://github.com/MassiPi/maxcube) a été consulté **uniquement comme
référence** — il n'a pas de licence, et aucun code n'en est repris ici.

---

## 🗺️ Feuille de route et idées

Prévu et à l'étude — **mettez un 👍 sur ce qui compte pour vous**, et proposez vos propres idées :

- ✅ Programme hebdomadaire : consultation (1.2.0) et définition (1.3.0) du programme de chauffage
- ✅ Avis de réparation : Cube injoignable pendant six heures, temps radio presque épuisé (1.5.0)
- 💡 Capteurs de diagnostic (consignes confort/eco/min/max)

➡️ Toutes les idées et les votes : **[Discussions → Ideas](https://github.com/Ebenhoeh80/ha-maxcube/discussions/categories/ideas)**

---

## ❤️ Soutenir ce projet

<div align="center">

**Je développe et maintiens cette intégration pendant mon temps libre et je prends en charge les frais courants — mon temps, l'électricité, ainsi que les outils de développement et le matériel informatique que j'utilise — sur mes propres deniers.**

Si elle vous fait gagner du temps ou vous évite des ennuis, un petit pourboire volontaire aide à faire vivre le projet. Chaque contribution, même modeste, est vivement appréciée. Merci ! 🙏

Le sponsoring est volontaire et n'achète ni support, ni fonctionnalités, ni délais de réponse.

  <a href="https://github.com/sponsors/Ebenhoeh80">
  <img src="https://img.shields.io/badge/%E2%9D%A4%20Sponsor%20on%20GitHub-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="GitHub Sponsors" height="42">
</a>
  <a href="https://www.paypal.com/pool/9p84qTHCFr?sr=wccr">
  <img src="https://img.shields.io/badge/%E2%9D%A4%20Donate%20via%20PayPal-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="Donate via PayPal" height="42">
</a>
  <a href="https://buymeacoffee.com/daneben">
  <img src="https://img.shields.io/badge/%E2%98%95%20Buy%20me%20a%20coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee" height="42">
</a>

</div>

---

## 📄 Licence

MIT © 2026 Daniel Ebenhöh — voir [LICENSE](LICENSE).

Des parties de la plateforme climate sont dérivées de l'intégration `maxcube` de Home Assistant Core, publiée sous
licence Apache-2.0 ; voir [`NOTICE`](NOTICE) pour la mention d'attribution et le texte de la licence Apache 2.0.
