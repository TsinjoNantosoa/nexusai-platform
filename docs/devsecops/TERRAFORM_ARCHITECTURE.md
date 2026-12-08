# Architecture Terraform Azure
Le code de staging se trouve dans `infra/terraform/azure/staging/` : versions,
provider, variables, resource group, réseau, NSG, IP/NIC, VM Linux, disque de
données et outputs non secrets.
## Garde-fous
- `terraform.tfvars` et `.terraform/` sont ignorés ; seul le fichier example
  contient des valeurs fictives.
- Aucun mot de passe ou secret n’est défini dans le code.
- Le CIDR SSH est obligatoire et les CIDR web sont vides par défaut.
- La VM désactive l’authentification par mot de passe et active secure boot/vTPM.
- Le state doit être distant, chiffré, verrouillé et séparé par environnement
  avant toute création réelle.
- OIDC GitHub/Azure est l’option de CI recommandée ; aucun secret de service
  principal n’est ajouté aux workflows.

## Validation autorisée

```powershell
terraform fmt -check -recursive infra/terraform
terraform init -backend=false
terraform validate
```

`terraform plan` distant et `terraform apply` restent interdits par Phase 5.
L’absence du binaire local ou du provider téléchargé est rapportée comme une
limitation, pas contournée par un faux résultat.
