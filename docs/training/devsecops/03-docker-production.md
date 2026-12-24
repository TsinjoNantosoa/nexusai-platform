# Docker production engineering
**Rôle/problème.** Produire une image petite, reproductible et non privilégiée.
Le backend et le frontend utilisent des builds multi-stage, des digests, un
utilisateur non-root et des healthchecks.
**Exercice.** Construire les deux images localement, vérifier `id -u`, l’absence
de pip runtime et la lecture seule du Compose staging. Tester le proxy Nginx
avec une réponse SSE synthétique.
**Sécurité/choix.** `read_only` impose des tmpfs explicites ; un digest réduit
la dérive mais doit être renouvelé. Ne jamais publier un tag mutable comme preuve.
Fichiers : `backend/Dockerfile`, `frontend/Dockerfile`, `compose.staging.yaml`.

**Dépannage/interview.** Diagnostiquer un UID incompatible, un cache Nginx non
inscriptible et une migration démarrée deux fois. Documentation :
https://docs.docker.com/build/.
