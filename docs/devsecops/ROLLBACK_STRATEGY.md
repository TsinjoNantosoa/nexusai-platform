# Stratégie de rollback
## Rollback applicatif
Chaque release doit référencer les digests backend/frontend, son commit et la
compatibilité de schéma. `tools/rollback_release.ps1` est en dry-run par défaut,
refuse les tags mutables et ne touche qu’aux services backend/frontend après
approbation.
## Base de données

Un rollback d’image ne signifie pas un downgrade Alembic. Si la migration est
backward-compatible, revenir à l’image précédente puis corriger forward. Sinon,
arrêter le trafic, sauvegarder et restaurer dans une cible isolée avant toute
décision propriétaire. Aucune commande de downgrade n’est fournie dans le
runbook automatique.

## Critères de retour

Healthchecks verts, erreurs 5xx revenues au niveau attendu, aucune anomalie de
ledger/inbox, logs sans secret et validation du scénario utilisateur. Sans ces
preuves, décision NO-GO et incident maintenu ouvert.
