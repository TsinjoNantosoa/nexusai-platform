# Azure architecture
**Rôle/problème.** Héberger un staging avec réseau privé, identité et coût
contrôlé. NexusAI propose une VM Linux + NSG + disque séparé avant PostgreSQL
managé.
**Fichiers/preuves.** `docs/devsecops/CLOUD_ARCHITECTURE.md`,
`CLOUD_COST_ESTIMATION.md` et `infra/terraform/azure/staging/`.
**Exercice.** Dessiner les flux public/private, limiter SSH à un CIDR fictif,
estimer VM/disque/backup, puis vérifier qu’aucun provider n’est provisionné.

**Sécurité/choix.** OIDC est préférable aux secrets CI ; un managed service
réduit l’exploitation mais augmente le coût. Ne jamais confondre crédit étudiant
et autorisation commerciale. Documentation : https://learn.microsoft.com/azure/architecture/.
