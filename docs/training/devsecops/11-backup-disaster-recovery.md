# Backup et disaster recovery
**Rôle/problème.** Récupérer sans écraser la base propriétaire. NexusAI produit
des dumps custom hors dépôt, calcule SHA256, vérifie le catalogue et restaure
seulement dans une cible `nexusai-recovery-*`.
**Commandes/exercice.** Exécuter sur une base synthétique les scripts de backup,
de vérification puis de restore isolé avec owner approval. Mesurer durée, taille,
catalogue, RPO/RTO et cohérence applicative.
**Sécurité/choix.** Pas de `DROP`, `TRUNCATE`, `--clean` ni downgrade automatique.
Le backup logique est portable mais plus lent qu’un snapshot ; le choix dépend
du RTO. Fichiers : `tools/*postgres*`, `DISASTER_RECOVERY.md`.

**Question.** Pourquoi un rollback d’image peut-il être dangereux après migration ?
Parce que l’ancien code peut ne pas comprendre le nouveau schéma. Documentation :
https://www.postgresql.org/docs/current/backup.html.
