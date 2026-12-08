# Runbook de déploiement staging
## Préconditions propriétaire
1. Vérifier la branche, le commit, les checks CI et les digests approuvés.
2. Fournir les secrets via le mécanisme de déploiement, sans les inscrire dans
   Git, les arguments shell ou une image.
3. Vérifier DNS/TLS, CORS, trusted hosts, cookies Secure et l’accès SSH de
   secours.
4. Confirmer que l’environnement utilise des données synthétiques et que Stripe
   et l’IA externe restent désactivés par défaut.
## Séquence contrôlée

```powershell
docker compose --file compose.staging.yaml config -q
docker compose --file compose.staging.yaml --profile migration run --rm migrate
docker compose --file compose.staging.yaml up -d backend frontend
```

La migration est une action distincte et doit être approuvée avant le démarrage
applicatif. Vérifier ensuite `/health/live`, `/health/ready`, la boutique, `/api`
et le flux SSE via le reverse proxy. Ne pas exposer PostgreSQL.

## Arrêt et retour arrière

Utiliser `tools/rollback_release.ps1` en dry-run puis avec approbation explicite
et digests immuables. Ne jamais rétrograder la base automatiquement ; suivre
`ROLLBACK_STRATEGY.md` pour une migration compatible ou une restauration isolée.
