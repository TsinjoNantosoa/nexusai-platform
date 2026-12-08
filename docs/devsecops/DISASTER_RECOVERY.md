# Disaster recovery
## Objectifs provisoires
- RPO staging proposé : 24 heures, à confirmer selon fréquence de backup.
- RTO staging proposé : 4 heures, à mesurer avec un exercice isolé.
- Production : NON DÉFINI tant que PostgreSQL managé, stockage et monitoring ne
  sont pas sélectionnés.
## Sauvegarde

`tools/backup_postgres.ps1` produit un dump custom à l’extérieur du dépôt et
retourne taille et SHA256 sans afficher de secret. `verify_backup.ps1` vérifie
le catalogue avec `pg_restore` sans restaurer.

## Restauration

`restore_postgres_isolated.ps1` exige `-OwnerApproved`, un conteneur existant
préfixé `nexusai-recovery-`, n’utilise ni `--clean`, ni `DROP`, ni `TRUNCATE` et
ne touche jamais le service de développement. La durée et le nombre d’entrées
doivent être mesurés sur une sauvegarde synthétique ; aucune preuve de restore
production n’est revendiquée ici.
