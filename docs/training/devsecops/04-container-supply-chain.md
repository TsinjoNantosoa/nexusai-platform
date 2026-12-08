# Sécurité de chaîne container
**Rôle/problème.** Relier source, dépendances, image, SBOM et provenance. Le
workflow GHCR prévoit metadata OCI, tags de commit, attestations et un contrôle
Trivy ; aucun push n’est exécuté automatiquement.
**Exercice.** Scanner une image locale avec Trivy, générer un SBOM SPDX/CycloneDX
dans un répertoire temporaire, comparer les digests et vérifier une attestation
sur un registre de test autorisé.
**Sécurité/choix.** Un audit pip ne voit pas l’OS ; un SBOM décrit mais ne corrige
pas ; une signature ne prouve pas l’absence de vulnérabilité. Fichiers :
`.github/workflows/publish-images.yml`, `docs/devsecops/SOFTWARE_SUPPLY_CHAIN.md`.

**Question.** Quelle différence entre digest, signature et provenance ? Réponse :
identité du contenu, authenticité de l’auteur et histoire de build.
