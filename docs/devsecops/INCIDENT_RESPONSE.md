# Réponse incident
## Priorités
P0 : secret exposé, paiement/ledger incohérent, perte de données ou accès
public non autorisé. P1 : webhook bloqué, base indisponible, régression de
release. P2 : dégradation non financière. P3 : documentation ou ergonomie.
## Procédure

1. Stopper la publication ou le worker concerné sans supprimer les données.
2. Préserver logs, métriques, commit, image digest et identifiant d’incident ;
   masquer secrets et données personnelles.
3. Pour un incident financier, ne pas modifier SQL directement : utiliser les
   mécanismes idempotents de l’application et l’audit owner-approved.
4. Évaluer rollback applicatif et compatibilité de migration avant action.
5. Vérifier santé, ledger, inbox et absence de double fulfillment.
6. Rédiger cause, impact, chronologie, correction, tests et action préventive.

Les décisions Stripe, OpenAI, Azure et production appartiennent au propriétaire.
