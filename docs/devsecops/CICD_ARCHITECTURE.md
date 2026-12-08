# Architecture CI/CD
## Flux
1. `ci.yml` exécute les contrôles backend, frontend et sécurité du dépôt sur les
   branches principales et `feat/**`, avec concurrence annulable.
2. Le job backend utilise Python 3.12, pip 26.2, PostgreSQL disposable,
   Alembic, Ruff, Pytest, `pip-audit` et deux builds Docker.
3. Le job frontend conserve Bun 1.4.4, `bun install --frozen-lockfile`, audit,
   lint, typecheck, tests et build.
4. `security.yml` sépare CodeQL, dependency review, Gitleaks et Trivy config.
5. `publish-images.yml` est uniquement `workflow_dispatch`, exige une référence
   revue par le propriétaire et possède des permissions de publication séparées.
## Sécurité de workflow

- Les actions sont référencées par SHA immuable et leurs versions sont listées
  dans le rapport final.
- Les permissions par défaut sont en lecture dans CI ; la publication demande
  explicitement packages, attestations et OIDC.
- Aucun secret fournisseur n’est injecté dans les jobs de Pull Request.
- La référence `release_ref` est contrôlée par un environnement GitHub protégé ;
  les tags de publication sont des références de commit, pas `latest`.
- Les commandes ne réinjectent pas directement des données utilisateur dans un
  shell privilégié.

## Limites

`actionlint`, les jobs GitHub et les règles de protection de branche n’ont pas de
preuve locale complète tant que la branche n’est pas poussée par le propriétaire.
La publication GHCR, les attestations et la visibilité des packages restent
manuelles.
