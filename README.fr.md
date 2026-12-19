# Appliance Care pour Home Assistant

<img src="custom_components/appliance_care/brand/icon.png" width="96" height="96" alt="Icône d’Appliance Care">

[English](README.md) · [Sauvegardes et imports](#sauvegardes-et-imports) · [Traductions](CONTRIBUTING.md)

[![Compatibilité Home Assistant](https://github.com/Rayman223/ha-maintenance-tracker/actions/workflows/compatibility.yml/badge.svg?branch=main)](https://github.com/Rayman223/ha-maintenance-tracker/actions/workflows/compatibility.yml)

Suivez les entretiens de la maison selon le nombre de cycles, le temps de fonctionnement ou une date. Vous pouvez combiner ces trois critères. Le premier seuil atteint déclenche l’entretien.

> **Préversion 0.2.0-beta.2** · Sauvegardez Home Assistant avant la mise à jour. La migration vers le stockage v3 nécessite une restauration de la sauvegarde en cas de retour à une version antérieure.

## Installation

Home Assistant **2025.12.0** ou supérieur est requis. La carte est incluse. Le [contrôle de compatibilité](CONTRIBUTING.md#home-assistant-compatibility) vérifie la migration depuis la version mensuelle précédente et le fonctionnement de la carte dans Chromium. La version minimale est également testée sous Python 3.13 avec `requirements-minimum.txt`.

1. Dans HACS, ouvrez le menu puis **Dépôts personnalisés**. Ajoutez `https://github.com/Rayman223/ha-maintenance-tracker` dans la catégorie **Intégration**.
2. Téléchargez **Appliance Care** et redémarrez Home Assistant. Pour tester une branche avant sa publication, copiez le dossier `custom_components/appliance_care` de la branche dans `config/custom_components/` puis redémarrez.
3. Dans **Paramètres → Appareils et services → Ajouter une intégration**, sélectionnez **Appliance Care**. Créez un premier appareil. Pour les tâches sans capteur, choisissez le comptage manuel.
4. Actualisez le navigateur. Modifiez le tableau de bord puis choisissez **Ajouter une carte → Appliance Care**. Le mode **Gestionnaire** donne accès à toutes les tâches.

## Créer un entretien sans YAML

Ouvrez **Ajouter un entretien** avec un compte administrateur. Choisissez un appareil, créez-en un ou sélectionnez **Général** pour une tâche indépendante. Le formulaire peut proposer un capteur à partir d’un appareil Home Assistant. Vérifiez le seuil dans l’unité du capteur ou les états qui signalent un fonctionnement.

La première fois, choisissez **Général · Configurer**. Si vous avez déjà des appareils en comptage manuel, sélectionnez celui qui contient vos entretiens indépendants ou choisissez **Créer un groupe distinct**. Le groupe choisi conserve son historique et reste le même si vous le renommez ou changez de langue.

![Formulaire avec aperçu des deux seuils](docs/images/add.png)

Choisissez plusieurs **Entretiens suggérés** ou saisissez un nom. Pour nettoyer le bac à lessive tous les 20 cycles ou tous les 60 jours, remplissez ces deux champs et laissez les heures vides. Indiquez la date du dernier entretien, consultez l’aperçu puis enregistrez. Adaptez les suggestions à la notice du fabricant.

Dans **Mes modèles**, créez, modifiez, supprimez ou échangez des modèles JSON. Utilisez **Autres actions** pour partir d’un entretien existant. Les suggestions sont modifiables avant création. Choisissez des noms uniques et vérifiez les instructions avant tout partage.

## Suivi au quotidien

- Le gestionnaire affiche la prochaine échéance, signale les estimations et détaille chaque seuil avec une barre de progression.
- Cliquez sur un état ou une priorité pour filtrer la liste. Cliquez à nouveau pour retirer le filtre. Vous pouvez aussi rechercher un nom, une instruction ou une catégorie.
- **Sélectionner des entretiens** permet de confirmer plusieurs interventions ou de reporter les rappels actifs. Le bilan détaille chaque résultat.
- **Effectué** permet de confirmer la date, de saisir une note, une pièce et un coût. Les compteurs de l’appareil restent inchangés. Pour une intervention antidatée, les relevés utilisés sont ceux du jour de saisie. Une intervention antérieure au dernier entretien enregistré complète uniquement le journal, les coûts et le nombre d’interventions.
- **Archives** masque un appareil ou un entretien et suspend ses rappels. Le suivi des compteurs continue et le journal reste disponible. Réactivez les éléments dans ce même menu.
- **Autres actions** permet de modifier, dupliquer ou supprimer une tâche. La suppression efface également son historique. Exportez d’abord une sauvegarde si vous souhaitez le conserver.
- **Vacances** suspend les rappels jusqu’au début du jour choisi. Effacez la date pour reprendre. Le bouton dédié étend ce seul réglage à tous les appareils.
- **Fiche appareil** regroupe les compteurs et les échéances. Les administrateurs voient les cinq dernières interventions et leurs coûts.
- **Notifications** permet de choisir les préalertes, l’heure locale, les notifications persistantes et les téléphones. Le report propose demain à 9 h, des durées personnalisables avec `snooze_hours: [1, 24, 72]` et une date locale prioritaire. Le service `snooze` accepte le paramètre facultatif `until`.
- Le résumé quotidien ou hebdomadaire regroupe les entretiens par destinataire à l’heure choisie (9 h par défaut). Le mode immédiat reste le réglage initial.
- **Calendrier** distingue les dates prévues des estimations. Les prévisions d’usage nécessitent au moins sept jours de suivi. Sur les trente derniers jours observés, les sept plus récents comptent double pour réagir à un changement de rythme. Deux cycles par jour durant la dernière semaine après 23 jours sans utilisation donnent 0,76 cycle par jour au lieu de 0,47. À rythme constant, la moyenne reste identique. Une entité calendrier est également disponible par appareil.
- Les administrateurs peuvent modifier ou annuler une intervention depuis le journal. L’annulation du seul relevé ancien est bloquée si la référence initiale manque.
- Les statistiques du gestionnaire global comparent le mois ou l’année en cours à la période précédente jusqu’au jour équivalent. Les dates affichées indiquent la période couverte. Les jours déjà purgés ne peuvent pas être reconstruits.
- **Historique** permet de rechercher une intervention. **Statistiques** regroupe les cycles, les heures, les interventions et les dépenses sur 7, 30 ou 365 jours. Seuls les montants dans la devise actuelle de Home Assistant sont additionnés.

Une alerte persistante indique les sources indisponibles après 60 minutes de suivi continu. Réglez le délai dans Notifications, ou indiquez 0 pour désactiver ce contrôle. Un relevé stable reste valide.

## Sauvegardes et imports

La configuration et les sauvegardes JSON restent en version 1. Le stockage interne passe en version 3 et sépare le journal des compteurs. Les données des versions 1 et 2 sont validées avant remplacement atomique. Conservez une sauvegarde avant mise à jour. Une ancienne version ne peut pas relire directement le nouveau stockage.

**Sauvegarde JSON** exporte tous les appareils chargés. **Importer** permet de prévisualiser puis de choisir les appareils à restaurer. Les noms déjà présents sont ignorés. **Exporter en CSV** fournit le journal pour un tableur.

Les identifiants des tâches sont conservés lorsqu’ils sont disponibles. En cas de conflit, vérifiez le nouvel identifiant dans **Autres actions**. Les cycles en cours et les anciens boutons de notification sont ignorés.

Vous pouvez aussi importer le registre JSON de Maintenance Tracker de thanhn062. La liste `trackers`, à la racine ou sous `data`, doit contenir `title`, `lifespan_days` et `last_done` pour chaque tâche. La carte reprend aussi la catégorie, l’icône et les notes. Ces tâches calendaires rejoignent le groupe **Général** sans compteur d’usage. Si le groupe existe déjà, même sous un autre nom, ou si un appareil porte ce nom, l’aperçu signale un doublon et l’import est ignoré.

Les sauvegardes automatiques sont désactivées par défaut. Choisissez un intervalle de 1, 7 ou 30 jours et gardez de 1 à 30 copies locales dans le stockage privé de Home Assistant. Le premier passage a lieu sous 15 minutes. Seuls les appareils chargés sont inclus. Téléchargez une copie puis utilisez **Importer** pour la restaurer. Conservez une copie externe en cas de panne du disque.

Gardez les exports privés. Ne chargez jamais une sauvegarde complète de Home Assistant ou le fichier `core.config_entries` dans la carte.

## Diagnostic

Dans **Paramètres → Appareils et services → Appliance Care**, ouvrez le menu de l’entrée et téléchargez les diagnostics. Le rapport de l’intégration contient les versions, le mode de détection, la disponibilité de la source, les minuteries et des nombres agrégés. Il omet les noms, identifiants, notes, relevés, coûts, destinataires et jetons. Vérifiez le fichier complet avant partage.

## Affichage

Regroupez les tâches par appareil, catégorie, pièce ou urgence. Les filtres restent dans ce navigateur pour chaque compte et carte. Donnez des valeurs `preference_id` différentes à deux cartes identiques. **Réinitialiser les filtres** efface aussi la recherche.

| Gestionnaire | Vue compacte et badges |
| --- | --- |
| ![Liste et recherche](docs/images/manager.png) | ![Vue compacte claire](docs/images/compact.png) ![Vue sombre](docs/images/dark.png) ![Vue badge](docs/images/badge.png) |

Les modes **Compact** et **Badge** affichent jusqu’à huit tâches. Le délai par défaut est de trois jours avant l’échéance. Les tâches en retard restent visibles sauf si vous fixez une durée maximale. Les tâches sans date estimable apparaissent dès la préalerte. Le gestionnaire reste accessible sans ces restrictions.

Pour une automatisation ou un tag NFC, utilisez l’identifiant affiché dans **Autres actions** avec `appliance_care.mark_serviced`. Les [exemples et la liste des actions](README.md#services) détaillent le ciblage et les permissions.

Les traductions française et anglaise sont fournies. Le [guide de contribution](CONTRIBUTING.md) explique comment ajouter une langue sans modifier le code.

## Compteur intégré

Choisissez **Compteur de cycles** et le capteur du total des cycles. Le premier relevé valide sert de référence. La carte affiche le total machine (`counter_reading`). Le capteur de l’intégration cumule les hausses et chaque tâche suit ses propres cycles depuis l’entretien (`cycles_since_service`). Les corrections manuelles sont désactivées. La durée ne peut pas être déduite. Si le total baisse (`counter_reset`), le suivi se suspend. Pour resynchroniser, enregistrez le mode manuel dans les options puis sélectionnez à nouveau le compteur. La progression est conservée.
