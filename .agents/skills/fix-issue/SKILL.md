---
name: fix-issue
description: >-
  Résoudre une issue GitHub de Rayman223/ha-maintenance-tracker dans un worktree dédié.
  Utiliser pour « fix issue #X », « résous l’issue #X » ou une URL d’issue de ce dépôt.
  Le workflow couvre le diagnostic, la correction, les vérifications Home Assistant,
  le commit, le push et l’ouverture de la PR. La fusion reste manuelle.
---

# Corriger une issue GitHub de Maintenance Tracker

Invoquer avec `$fix-issue 12` depuis le dépôt. Répondre en français et rédiger
le code, les commentaires et les docstrings en anglais. Suivre les consignes
RTK de l’environnement.

## 1. Lire l’issue et préparer le worktree

- Lire l’issue avec `gh issue view <num> --repo Rayman223/ha-maintenance-tracker`
  ou le connecteur GitHub disponible. Relever les critères d’acceptation, la
  version de Home Assistant, la configuration et les logs utiles au diagnostic.
  Examiner les discussions et les PR liées pour identifier un travail en cours.
- Vérifier `git status --short --branch` et `git worktree list`. Travailler dans
  un worktree dédié à l’issue et préserver la branche et les modifications du
  checkout principal.
- Actualiser la base avec `git fetch origin main`. Pour une nouvelle branche,
  choisir `fix/<num>-<slug>` pour un correctif, `feat/<num>-<slug>` pour une
  fonctionnalité ou `chore/<num>-<slug>` pour la maintenance, puis exécuter
  `git worktree add -b <branche> <chemin-worktree> origin/main`. Vérifier que
  la branche attendue est active dans le worktree et que son `HEAD` correspond
  à `origin/main` avant de commencer la correction.
- Si l’issue a déjà une branche, examiner ses commits et reprendre son worktree
  dédié s’il est disponible. Si la branche locale n’est extraite nulle part,
  utiliser `git worktree add <chemin-worktree> <branche>`. Exécuter les étapes
  suivantes dans le worktree de l’issue.
- Définir un plan proportionné et la vérification qui montrera que l’issue est
  résolue. Mettre à jour un plan existant si l’issue en référence un. Créer un
  fichier sous `docs/plan/` si l’utilisateur le demande.

## 2. Implémenter

- `custom_components/maintenance_tracker/coordinator.py` centralise les
  mutations, la persistance et le rafraîchissement de l’état. Faire déléguer
  les entités à `MaintenanceCoordinator` et utiliser `coordinator.data` pour
  lire leurs états.
- Pour un champ persistant, adapter `from_dict` et `as_dict` dans `models.py`
  et donner une valeur par défaut aux données existantes. Si le format devient
  incompatible, versionner le stockage avec `STORAGE_VERSION` et migrer les
  données avant de les utiliser. Préserver l’historique des compteurs.
- Pour les libellés Home Assistant, éditer `strings.json`, régénérer
  `translations/en.json` avec `python scripts/build_translations.py` et mettre
  à jour `translations/fr.json` à la main. Pour une nouvelle entité, renseigner
  sa `translation_key` et conserver `{task}` dans les noms d’entités de tâche.
- Pour un service d’entité, mettre à jour l’enregistrement sur la plateforme,
  `services.yaml`, les traductions et le garde `MaintenanceEntity` afin qu’une
  cible incompatible reçoive une erreur Home Assistant explicite.
- La carte Lovelace est servie directement depuis
  `custom_components/maintenance_tracker/frontend/maintenance-tracker-card.js`.
  Modifier le fichier JavaScript natif. Actualiser le README lorsque le
  comportement documenté des entités, des services ou de la carte change.
- Vérifier la compatibilité des API utilisées avec la version minimale de
  Home Assistant déclarée dans `hacs.json`. Consulter le code source de cette
  version pour les signatures incertaines. Si l’issue prévoit de relever ce
  minimum, mettre à jour `hacs.json` et le README ensemble.

## 3. Vérifier

Réutiliser les fixtures de `tests/conftest.py`. Placer les tests de régression
dans `tests/test_coordinator.py` pour les compteurs ou la détection de cycle,
`tests/test_models.py` pour les données persistées et `tests/test_config_flow.py`
pour la configuration. Pour la détection, couvrir la transition affectée et
les cas voisins pertinents, comme un signal bref, une pause ou `unavailable`.

Rejouer les contrôles de `.github/workflows/tests.yml` depuis la racine. La CI
utilise Python 3.14 avec `requirements-dev.txt` et Node.js 22.

```bash
ruff check .
ruff format --check .
python scripts/build_translations.py --check
pytest
node --check custom_components/maintenance_tracker/frontend/maintenance-tracker-card.js
```

Pour une correction visuelle ou un comportement propre à Home Assistant,
effectuer la recette manuelle si une instance de test est disponible.
Consigner les résultats et les contrôles bloqués avec leur cause. Hassfest et
HACS sont exécutés par `.github/workflows/validate.yml`.

## 4. Committer, pousser et ouvrir la PR

- Indexer explicitement les fichiers de l’issue, relire `git diff --cached`
  et committer avec `fix(#<num>): <description>`, `feat(#<num>): <description>`
  ou `chore(#<num>): <description>`. Réserver les incréments de version du
  manifeste et de la carte à la préparation de la fusion HACS.
- Après le commit, pousser automatiquement la branche avec
  `git push -u origin <branche>`. Réutiliser la PR ouverte pour cette branche
  ou en créer une vers `main` avec `gh pr create --base main --head <branche>`.
  Utiliser un titre qui reprend le format du commit et passer la description
  dans un fichier temporaire avec `--body-file`. Inclure `Closes #<num>`, un
  résumé, les résultats des contrôles et la recette manuelle restante.
- Laisser la fusion à l’utilisateur. Le workflow
  `.claude/skills/ready-to-merge/SKILL.md` décrit la préparation de la fusion
  et de la release HACS.
- Indiquer la branche, le commit, les résultats des vérifications et l’URL de
  la PR. Si la publication est bloquée, indiquer l’étape concernée et sa cause.
