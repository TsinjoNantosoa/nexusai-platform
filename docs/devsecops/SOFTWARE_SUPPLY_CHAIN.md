# Chaîne logicielle et publication d’images
## Build
- Backend : `backend/Dockerfile`, base Python digest-pinnée, dépendances
  verrouillées et pip supprimé dans l’image runtime.
- Frontend : `frontend/Dockerfile`, build Bun multi-stage puis Nginx
  `nginx-unprivileged`, digest-pinné et sans secret `VITE_*`.
- Les images n’embarquent pas `.env`, caches, tests navigateur ou artefacts Git.
- Les noms d’images de staging peuvent être remplacés par des digests via
  `NEXUSAI_BACKEND_IMAGE` et `NEXUSAI_FRONTEND_IMAGE`.
## Publication préparée

`.github/workflows/publish-images.yml` construit backend et frontend uniquement
sur déclenchement manuel, ajoute les labels OCI, pousse vers GHCR après contrôle
de l’environnement protégé et crée une attestation de provenance. Le workflow
n’est pas exécuté localement et aucune image n’est publiée par Phase 5.

Avant publication propriétaire : scanner chaque image finale avec Trivy, générer
un SBOM SPDX ou CycloneDX, conserver le digest, vérifier l’attestation et décider
si une signature Cosign est requise par la politique de registre.

## Limites actuelles

Les outils `trivy`, `syft`, `cosign` et l’accès GHCR ne sont pas une preuve de
publication tant qu’ils n’ont pas été exécutés avec succès dans un environnement
autorisé. L’audit pip/Bun ne remplace pas un scan de l’OS de l’image.
