# GitHub Actions — GH-200
**Rôle/problème.** Automatiser des contrôles reproductibles sans donner des
secrets de publication aux Pull Requests. NexusAI utilise `.github/workflows/ci.yml`
et sépare `security.yml` de `publish-images.yml`.
**Fichiers et preuves.** Permissions minimales, SHA d’actions, concurrence,
timeouts, cache pip/Bun, JUnit et résumé sont dans les workflows. Les builds
ne publient rien.
**Commandes/exercice.** Lancer `docker compose config -q`, inspecter les jobs,
puis ouvrir une branche de test et vérifier que le job de publication reste
manuel. Comparer un cache invalide et un cache restauré.

**Sécurité/choix.** Un SHA est plus sûr qu’un tag mais demande une mise à jour
revu ; un workflow unique est plus simple mais moins isolé. Ne jamais utiliser
un secret dans un job de fork.

**Entretien/interview.** Diagnostiquer un cache corrompu, un service PostgreSQL
non healthy et un job annulé. Questions : pourquoi `permissions: read` ? comment
séparer build et publication ? Documentation :
https://docs.github.com/actions.
