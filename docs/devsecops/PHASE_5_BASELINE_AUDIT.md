# Phase 5 — Audit de baseline DevSecOps
Date de l’audit local : 8 décembre 2026. Branche autorisée :
`feat/devsecops-infrastructure`. Baseline attendue : `ef8f375`.
## Périmètre et gouvernance
- Le dépôt est un monolithe modulaire FastAPI/PostgreSQL avec une SPA React/Vite
  indépendante et Bun-first.
- La spécification `frontend/docs/CAHIER_DES_CHARGES.md` reste inchangée.
- Stripe est désactivé par défaut et l’IA externe reste désactivée dans les
  environnements de validation locale.
- Aucun push, merge, déploiement public, appel OpenAI/Stripe, provisionnement
  Azure, `terraform apply` ou suppression de volume n’est autorisé par Phase 5.
- Les données de développement et les bases de test restent séparées ; les
  exercices de restauration utilisent uniquement un nom de cible de récupération
  dédié.

## Environnements

| Environnement | Usage | Données | Fournisseurs |
|---|---|---|---|
| Développement Compose | travail local | volume dev dédié | mock par défaut, Stripe désactivé |
| Tests | Pytest/intégration | service `postgres-test` disposable | aucun appel externe |
| Staging préparé | configuration reproductible | volume staging séparé | mock par défaut, secrets externes |
| Production future | conception uniquement | PostgreSQL managé recommandé | activation propriétaire et contrôlée |

## Constat initial

- CI existante conservée et renforcée avec timeouts, concurrence, cache Bun/pip,
  migrations, rapports JUnit, audits de dépendances et vérifications d’images.
- Les images backend utilisent déjà un digest, un utilisateur non-root et retirent
  pip au runtime. Une image frontend de production Nginx non privilégiée est
  maintenant préparée.
- Le Compose de staging sépare les réseaux applicatif et base, ne publie pas
  PostgreSQL et rend la migration explicite.
- Les workflows CodeQL, Dependabot, secret scanning, IaC scanning et publication
  GHCR sont préparés, mais leur exécution distante reste à vérifier par le
  propriétaire après publication de la branche.
- Terraform, Ansible, Prometheus, scripts de récupération et laboratoire Helm
  sont des artefacts locaux ; aucun hôte ni cloud n’a été modifié.

## Limites de preuve

Les résultats de tests et les outils indisponibles sont consignés dans
`PHASE_5_PROGRESS.md` puis dans `PHASE_5_FINAL_ACCEPTANCE.md`. Une configuration
locale valide ne constitue ni une preuve de CI GitHub, ni une preuve de TLS,
d’Azure, de haute disponibilité ou de production.
