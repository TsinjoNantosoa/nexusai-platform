# GitHub Advanced Security — GH-500
**Rôle/problème.** Détecter vulnérabilités, secrets et dépendances risquées
avant merge. NexusAI prépare CodeQL, Dependabot, dependency review, Gitleaks
et Trivy config.
**Fichiers et preuves.** `.github/workflows/security.yml`, `.github/codeql/`,
`.github/dependabot.yml` et `infra/security/gitleaks.toml`.
**Exercice.** Introduire un secret synthétique dans un fichier temporaire,
observer le finding, le supprimer et vérifier qu’aucune valeur réelle n’est
imprimée. Trier un finding par exploitabilité plutôt que désactiver le scan.

**Sécurité/choix.** CodeQL n’est pas un DAST ; dependency review ne remplace
pas Trivy image. Vérifier les capacités du plan GitHub avant d’exiger une
fonction commerciale. Documentation : https://docs.github.com/code-security.
