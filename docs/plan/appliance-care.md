# Plan de réalisation d’Appliance Care

Le projet garde le suivi des cycles et du temps de fonctionnement. Les tâches calendaires, les modèles, les vues compactes et la reprise de données complètent ces compteurs. Le nouveau domaine `appliance_care` évite la collision avec l’intégration Maintenance Tracker de thanhn062.

Le français et l’anglais sont livrés. Les fichiers de localisation et les tests permettent d’ajouter une langue à la fois.

## Lots dans l’ordre des dépendances

Les branches sont cumulatives et ciblent `main`. Pour intégrer l’ensemble en une fois, utiliser la dernière PR avec un commit de fusion qui conserve les commits précédents. Pour examiner chaque lot, utiliser les liens de comparaison dans les PR. Éviter de fusionner les lots intermédiaires par squash, car ils partagent leur historique.

| Issue | PR | Objectif | Périmètre |
| --- | --- | --- | --- |
| [#16](https://github.com/Rayman223/ha-maintenance-tracker/issues/16) | [#34](https://github.com/Rayman223/ha-maintenance-tracker/pull/34) | Fiabiliser la détection des cycles | Exclure les pauses et arrêts du temps actif. Tester les sources indisponibles, les redémarrages et le seuil minimum sans double comptage. |
| [#17](https://github.com/Rayman223/ha-maintenance-tracker/issues/17) | [#35](https://github.com/Rayman223/ha-maintenance-tracker/pull/35) | Sauvegarder les tâches dès leur création | Conserver les dates et compteurs au redémarrage, nettoyer les notifications obsolètes et limiter les écritures. |
| [#18](https://github.com/Rayman223/ha-maintenance-tracker/issues/18) | [#36](https://github.com/Rayman223/ha-maintenance-tracker/pull/36) | Stabiliser la carte multiappareil | Cibler le bon compteur, retirer le message vide après création, restaurer le pied de carte et éviter les parcours inutiles du registre. |
| [#19](https://github.com/Rayman223/ha-maintenance-tracker/issues/19) | [#37](https://github.com/Rayman223/ha-maintenance-tracker/pull/37) | Adopter le domaine Appliance Care et guider la migration | Séparer les ressources, services et événements de l'intégration homonyme. Préserver les données existantes par conversion guidée. |
| [#31](https://github.com/Rayman223/ha-maintenance-tracker/issues/31) | [#38](https://github.com/Rayman223/ha-maintenance-tracker/pull/38) | Internationaliser et personnaliser la carte | Charger les dictionnaires anglais et français à la demande. Gérer les variantes, les clés manquantes, l’accessibilité et les icônes MDI. |
| [#24](https://github.com/Rayman223/ha-maintenance-tracker/issues/24) | [#39](https://github.com/Rayman223/ha-maintenance-tracker/pull/39) | Historiser les interventions et les dépenses | Conserver les relevés, notes, montants et consommables. Permettre la consultation paginée et filtrée. |
| [#27](https://github.com/Rayman223/ha-maintenance-tracker/issues/27) | [#40](https://github.com/Rayman223/ha-maintenance-tracker/pull/40) | Visualiser les statistiques d’utilisation | Agréger l’usage et les dépenses par jour et présenter des graphiques sur 7 jours, 30 jours et 12 mois. |
| [#26](https://github.com/Rayman223/ha-maintenance-tracker/issues/26) | [#41](https://github.com/Rayman223/ha-maintenance-tracker/pull/41) | Ajouter un calendrier et les prévisions | Publier les prochaines échéances dans Home Assistant et distinguer dates certaines et projections sur l'usage récent. |
| [#25](https://github.com/Rayman223/ha-maintenance-tracker/issues/25) | [#42](https://github.com/Rayman223/ha-maintenance-tracker/pull/42) | Programmer les alertes et les actions mobiles | Gérer préalertes, heure locale, destinataires, report et rattrapage des alertes manquées. Éviter les validations répétées. |
| [#32](https://github.com/Rayman223/ha-maintenance-tracker/issues/32) | [#43](https://github.com/Rayman223/ha-maintenance-tracker/pull/43) | Exposer les commandes de gestion et API WebSocket | Prendre en charge identifiants stables, automatisations, NFC, consultation et paramètres avec contrôle des droits. |
| [#28](https://github.com/Rayman223/ha-maintenance-tracker/issues/28) | [#44](https://github.com/Rayman223/ha-maintenance-tracker/pull/44) | Exporter et restaurer les entretiens | Prévisualiser et importer sélectivement le JSON sans écrasement, accepter le registre calendaire tiers et exporter le journal CSV. |
| [#20](https://github.com/Rayman223/ha-maintenance-tracker/issues/20) | [#45](https://github.com/Rayman223/ha-maintenance-tracker/pull/45) | Moderniser le tableau de bord des entretiens | Présenter les urgences, la recherche et les filtres par appareil, catégorie et état en thèmes clair et sombre. |
| [#21](https://github.com/Rayman223/ha-maintenance-tracker/issues/21) | [#46](https://github.com/Rayman223/ha-maintenance-tracker/pull/46) | Créer appareils et entretiens depuis la carte | Proposer une saisie guidée sans YAML, le groupe Général, une date initiale, des limites combinées et un aperçu. |
| [#23](https://github.com/Rayman223/ha-maintenance-tracker/issues/23) | [#47](https://github.com/Rayman223/ha-maintenance-tracker/pull/47) | Suggérer des appareils et des modèles | Proposer les capteurs existants et des modèles personnalisables par catégorie avec ajout multiple. |
| [#22](https://github.com/Rayman223/ha-maintenance-tracker/issues/22) | [#48](https://github.com/Rayman223/ha-maintenance-tracker/pull/48) | Gérer les entretiens au quotidien | Modifier, dupliquer, supprimer et confirmer une intervention datée avec note. Conserver les instructions et prévenir les doubles envois. |
| [#29](https://github.com/Rayman223/ha-maintenance-tracker/issues/29) | [#49](https://github.com/Rayman223/ha-maintenance-tracker/pull/49) | Ajouter les modes compact et badge | Fournir trois présentations configurables, cadrans, options de contenu et validation dans chaque mode. |
| [#30](https://github.com/Rayman223/ha-maintenance-tracker/issues/30) | [#50](https://github.com/Rayman223/ha-maintenance-tracker/pull/50) | Filtrer les maintenances par proximité et urgence | Rendre configurables les fenêtres de visibilité et les quatre degrés de priorité. Garder les tâches accessibles dans le gestionnaire. |
| [#33](https://github.com/Rayman223/ha-maintenance-tracker/issues/33) | [#51](https://github.com/Rayman223/ha-maintenance-tracker/pull/51) | Préparer la distribution Appliance Care dans HACS | Documenter installation et migration, illustrer les cartes, vérifier la distribution et préparer la release puis le référencement après fusion manuelle. |

## Validation et diffusion

- [x] Tester les compteurs, les pauses, les redémarrages et la persistance.
- [x] Tester les droits, les exports, la reprise des identifiants et le refus des données invalides.
- [x] Vérifier la parité des traductions et les changements de langue.
- [x] Exercer la création multiple, les modifications et le journal sur une instance locale de Home Assistant avec Chromium. Capturer les vues pour la documentation.
- [ ] Confirmer la version à publier et fusionner manuellement.
- [ ] Tester sur une installation HACS et un téléphone avec Companion App.
- [ ] Après validation de `main`, publier la release et soumettre le dépôt au catalogue selon la [procédure HACS](../HACS.md).
