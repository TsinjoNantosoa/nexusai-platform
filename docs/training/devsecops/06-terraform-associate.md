# Terraform Associate
**Rôle/problème.** Déclarer le réseau et le compute de manière reproductible.
Le code Azure est séparé par environnement et ne contient ni state ni secret.
**Commandes.** `terraform fmt -check -recursive`, `terraform init -backend=false`,
`terraform validate`; `plan` distant et `apply` sont interdits ici.
**Exercice/interview.** Ajouter une validation de CIDR, inspecter le lock file,
expliquer pourquoi le state doit être chiffré/verrouillé et comment OIDC évite une
clé longue durée. Fichiers : `infra/terraform/azure/staging/*.tf`.

**Dépannage.** Un provider absent est une limitation de validation, pas une
raison pour supprimer le lock ou utiliser des valeurs réelles. Documentation :
https://developer.hashicorp.com/terraform/docs.
