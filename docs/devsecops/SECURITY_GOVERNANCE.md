# Gouvernance sécurité
## Contrôles livrés
- CodeQL Python et JavaScript/TypeScript dans `.github/workflows/security.yml`.
- Dependabot pour backend, frontend et GitHub Actions.
- Dependency review sur Pull Request, avec échec à partir de `high`.
- Gitleaks et recherche de motifs de secrets suivis.
- Trivy en scan de configuration ; les images finales doivent également être
  scannées avant publication.
- `.gitignore`, `.dockerignore`, secrets Kubernetes référencés mais jamais
  générés par les manifests.
## Décision fondée sur le risque

| Contrôle | Blocage attendu | Responsable de l’exception |
|---|---|---|
| Secret détecté | blocage immédiat | propriétaire + rotation |
| CVE critique exploitable | blocage publication | propriétaire sécurité |
| CVE haute non exploitable | exception documentée, durée limitée | propriétaire |
| finding CodeQL confirmé | correction avant merge | mainteneur |
| outil non disponible localement | preuve marquée non exécutée | propriétaire CI |

Aucune suppression de finding n’est ajoutée pour obtenir un pipeline vert.

## Activation GitHub manuelle

Le propriétaire doit vérifier la visibilité du dépôt, activer secret scanning et
push protection si la formule le permet, activer Dependabot alerts/security
updates, protéger `main`, exiger les checks CI/security et créer l’environnement
`ghcr-publication` avec approbation. Les capacités exactes dépendent du plan et
de la visibilité ; elles ne sont pas supposées dans le code.
