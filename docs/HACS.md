# Distribution dans HACS

Appliance Care est une intégration. Elle sert sa propre carte Lovelace. Une seule entrée dans le catalogue suffit. Le [guide d’installation](../README.fr.md) décrit l’ajout comme dépôt personnalisé.

## Avant la fusion

1. Vérifier la [migration](../MIGRATION.md) sur une copie de sauvegarde. Comparer les compteurs, les dates, les capteurs, le journal et les déclencheurs. Tester une installation vierge.
2. Choisir la version avec le mainteneur. Le changement de domaine est incompatible avec une mise à jour en place. Aligner la version dans le manifeste, la carte et `pyproject.toml`. Le test de distribution vérifie cet alignement, les fichiers de marque et les fichiers de langue.
3. Vérifier les contrôles de la PR cumulative et la fusion manuelle en conservant les commits. Le [plan](plan/appliance-care.md) indique les dépendances.

## Release GitHub

1. Vérifier sur le commit fusionné les workflows [Lint & Tests](https://github.com/Rayman223/ha-maintenance-tracker/actions/workflows/tests.yml) et [Validate](https://github.com/Rayman223/ha-maintenance-tracker/actions/workflows/validate.yml). HACS et Hassfest doivent réussir sans exclusion.
2. Créer une release stable complète sur ce commit avec le tag `vX.Y.Z` associé à la version `X.Y.Z` du manifeste. Mentionner le changement de domaine, l’export avant mise à jour et le lien vers la migration. Les sources GitHub contiennent `custom_components/appliance_care/`. Le mode `zip_release` est désactivé.
3. Installer cette release via HACS comme dépôt personnalisé. Redémarrer Home Assistant, ajouter un appareil puis ouvrir la carte sans ressource manuelle. Vérifier la langue, les modèles et les boutons de notification sur un téléphone, puis la persistance après redémarrage.

## Catalogue public

Suivre les [conditions officielles de référencement](https://www.hacs.xyz/docs/publish/include/). Le propriétaire ou un contributeur majeur peut soumettre le dépôt depuis un fork personnel de [hacs/default](https://github.com/hacs/default).

- Confirmer la visibilité publique, la licence MIT, les sujets, la description et les issues. Contrôler les icônes sous `brand/` et l’absence de conflit de domaine.
- Créer une branche à partir du dernier `master`. Ajouter uniquement `"Rayman223/ha-maintenance-tracker"` au fichier [integration](https://github.com/hacs/default/blob/master/integration), dans l’ordre alphabétique. Valider le JSON et relire le diff.
- Ouvrir une PR modifiable par les mainteneurs. Remplir le modèle officiel avec les liens réels vers les exécutions réussies et la release.
- Attendre l’acceptation et l’indexation avant d’annoncer la disponibilité dans le catalogue. Le dépôt personnalisé reste utilisable pendant la revue.
